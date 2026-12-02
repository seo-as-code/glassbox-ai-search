"""Capture and representation tooling for the Financial Services pilot (specification 18; phase B and C of the pilot).

This module fetches **one public page at a time** (no crawling), keeps the raw material in a **private archive outside the
repository** (18.1) and builds the dataset representation **mechanically from the raw material**: a chunk is made of whole
text blocks of the extracted page, copied verbatim, so nothing is written from memory and a representation can be checked
against the archive (18.7). It never reads a retrieval result and never scores anything.

Workflow (each step is a command of ``python -m data.fs_capture``):

* ``links URL [FILTER]``                 list the links of a page (candidate discovery from the official navigation, 18.3);
* ``capture URL KEY``                    fetch, archive the raw bytes (SHA-256), extract the text blocks, print them;
* ``ingest KEY URL FILE [--method M]``   archive rendered text produced elsewhere (a page that needs JavaScript);
* ``blocks KEY A-B``                     print blocks in full;
* ``build``                              assemble ``documents``, ``chunks``, ``capture_attempts``, ``candidates`` from the
                                         build specifications in the archive (deterministic ids, validated).

``robots.txt`` is read before every fetch and a disallowed URL is **not** fetched (the capture attempt is recorded as
``blocked`` with the reason). Requests are spaced (one every two seconds per host) and identify the project.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

USER_AGENT = "ai-search-diagnostic-lab/0.4 (academic research; one page at a time; respects robots.txt)"
MIN_INTERVAL_SECONDS = 2.0
ARCHIVE_ROOT = Path(
    os.environ.get("FS_RAW_ARCHIVE", str(Path.home() / "ai-lab-raw-archive" / "financial_services_es_retail_banking_0.4.0"))
)

_last_request: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def today() -> date:
    return date.fromisoformat(os.environ["FS_CAPTURE_DATE"]) if "FS_CAPTURE_DATE" in os.environ else date.today()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(" ", " ")).strip()


# ---------------------------------------------------------------------------
# archive layout (private, outside the repository)
# ---------------------------------------------------------------------------


def archive_path(*parts: str) -> Path:
    path = ARCHIVE_ROOT.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def log_event(event: dict) -> None:
    event = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **event}
    with archive_path("fetch_log.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------


@dataclass
class Fetched:
    url: str
    final_url: str | None
    status: int | None
    content_type: str | None
    body: bytes
    error: str | None = None
    robots_blocked: bool = False


def robots_allows(url: str) -> bool:
    parsed = urlparse(url)
    host = f"{parsed.scheme}://{parsed.netloc}"
    if host not in _robots:
        parser = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(f"{host}/robots.txt", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (public http(s) only)
                parser.parse(resp.read().decode("utf-8", errors="replace").splitlines())
            _robots[host] = parser
        except Exception:  # no robots.txt reachable: nothing forbids it, and the fact is logged
            _robots[host] = None
            log_event({"robots": host, "result": "unreachable_or_absent"})
    parser = _robots[host]
    return True if parser is None else parser.can_fetch(USER_AGENT, url)


def fetch(url: str, *, timeout: int = 40) -> Fetched:
    if urlparse(url).scheme not in {"http", "https"}:
        raise ValueError("only http(s) URLs are fetched")
    if not robots_allows(url):
        log_event({"url": url, "result": "robots_disallowed"})
        return Fetched(url, None, None, None, b"", error="robots.txt disallows this URL", robots_blocked=True)
    host = urlparse(url).netloc
    wait = MIN_INTERVAL_SECONDS - (time.monotonic() - _last_request.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last_request[host] = time.monotonic()
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*;q=0.5", "Accept-Language": "es-ES,es;q=0.9", "Accept-Encoding": "identity"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            body = resp.read()
            result = Fetched(url, resp.geturl(), resp.status, resp.headers.get("Content-Type"), body)
    except urllib.error.HTTPError as exc:
        result = Fetched(url, exc.geturl(), exc.code, exc.headers.get("Content-Type") if exc.headers else None, exc.read() or b"", error=f"HTTP {exc.code}")
    except Exception as exc:  # timeouts, DNS, TLS
        result = Fetched(url, None, None, None, b"", error=f"{type(exc).__name__}: {exc}")
    log_event({"url": url, "final_url": result.final_url, "status": result.status, "bytes": len(result.body), "error": result.error})
    return result


# ---------------------------------------------------------------------------
# text extraction: whole blocks, verbatim
# ---------------------------------------------------------------------------

_SKIP = {"script", "style", "noscript", "svg", "template", "head", "iframe"}
_BLOCK = {"p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "main", "aside", "table", "thead", "tbody", "dl", "dt", "dd", "blockquote", "br", "hr", "header", "footer", "nav", "form", "details", "summary", "figure", "figcaption", "button"}


class _Blocks(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._buf: list[str] = []
        self._skip = 0
        self._row: list[str] | None = None
        self.title = ""
        self._in_title = False
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._href_text: list[str] = []

    def _flush(self) -> None:
        text = norm_ws("".join(self._buf))
        self._buf = []
        if text:
            if self._row is not None:
                self._row.append(text)
            else:
                self.blocks.append(text)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag in _SKIP:
            self._skip += 1
            return
        if self._skip:
            return
        if tag == "tr":
            self._flush()
            self._row = []
        elif tag in {"td", "th"}:
            self._flush()
        elif tag in _BLOCK:
            self._flush()
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._href_text = []

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in _SKIP:
            self._skip = max(0, self._skip - 1)
            return
        if self._skip:
            return
        if tag == "a" and self._href is not None:
            self.links.append((self._href, norm_ws("".join(self._href_text))))
            self._href = None
        if tag == "tr":
            self._flush()
            row, self._row = self._row or [], None
            if row:
                self.blocks.append(" | ".join(row))
        elif tag in {"td", "th"} or tag in _BLOCK:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._skip:
            return
        self._buf.append(data)
        if self._href is not None:
            self._href_text.append(data)


def decode_html(body: bytes, content_type: str | None) -> str:
    charset = None
    if content_type:
        m = re.search(r"charset=([\w-]+)", content_type, re.I)
        charset = m.group(1) if m else None
    if charset is None:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
        charset = m.group(1).decode("ascii") if m else "utf-8"
    try:
        return body.decode(charset)
    except (LookupError, UnicodeDecodeError):
        return body.decode("utf-8", errors="replace")


def html_to_blocks(html: str) -> tuple[list[str], str, list[tuple[str, str]]]:
    parser = _Blocks()
    parser.feed(html)
    parser.close()
    blocks: list[str] = []
    for block in parser.blocks:
        if len(block) >= 2 and (not blocks or blocks[-1] != block):
            blocks.append(block)
    return blocks, norm_ws(parser.title), parser.links


def pdf_to_blocks(path: Path) -> tuple[list[str], str]:
    """Blocks of a text-extractable PDF through ``pdftotext`` (no OCR, D-10). Returns the blocks and the tool version."""
    version = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    tool = norm_ws((version.stderr or version.stdout).splitlines()[0]) if (version.stderr or version.stdout) else "pdftotext"
    out = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True)
    if out.returncode != 0:
        raise RuntimeError("pdf_unextractable")
    text = out.stdout.decode("utf-8", errors="replace")
    blocks = [norm_ws(b) for b in re.split(r"\n\s*\n", text.replace("\f", "\n\n")) if norm_ws(b)]
    return blocks, tool


def pdf_to_line_blocks(path: Path) -> tuple[list[str], str]:
    """Blocks of a text-extractable PDF in ``pdftotext -layout`` mode, one block per non-empty line. Layout mode keeps the
    columns of a fee table on the same line, which the default reading-order mode scrambles. The tool and its option are
    recorded as the ``extraction_method``; table material is selected only where a row stays on one line (11.3 rule 5)."""
    version = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True)
    tool = norm_ws((version.stderr or version.stdout).splitlines()[0]) if (version.stderr or version.stdout) else "pdftotext"
    out = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True)
    if out.returncode != 0:
        raise RuntimeError("pdf_unextractable")
    lines = [norm_ws(line) for line in out.stdout.decode("utf-8", errors="replace").replace("", chr(10)).split(chr(10))]
    blocks = [line for line in lines if len(line) >= 2]
    return blocks, f"{tool} -layout"


def reextract_pdf_layout(key: str) -> dict:
    """Re-extract an archived PDF in layout mode (no new request): updates the blocks and the extraction method."""
    meta, _ = load_blocks(key)
    blocks, tool = pdf_to_line_blocks(archive_path("raw", meta["raw_file"]))
    meta.update(extraction_method=tool, blocks=len(blocks), words=sum(len(b.split()) for b in blocks))
    save_blocks(key, blocks, meta)
    archive_path("meta", f"{key}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return meta


def save_blocks(key: str, blocks: list[str], meta: dict) -> None:
    archive_path("text", f"{key}.json").write_text(json.dumps({"meta": meta, "blocks": blocks}, ensure_ascii=False, indent=1), encoding="utf-8")


def load_blocks(key: str) -> tuple[dict, list[str]]:
    data = json.loads(archive_path("text", f"{key}.json").read_text(encoding="utf-8"))
    return data["meta"], data["blocks"]


def capture(url: str, key: str, *, show: int = 260) -> dict:
    """Fetch ``url``, archive the raw bytes under ``key`` and extract the blocks. Returns the capture metadata."""
    result = fetch(url)
    meta: dict = {"key": key, "url": url, "final_url": result.final_url, "status": result.status, "content_type": result.content_type, "error": result.error, "captured_on": today().isoformat()}
    if result.error or not result.body:
        meta["outcome"] = "blocked" if result.robots_blocked or result.status in {401, 403, 429} else ("not_found" if result.status in {404, 410} else "timeout")
        archive_path("meta", f"{key}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        return meta
    is_pdf = result.body[:5] == b"%PDF-" or "pdf" in (result.content_type or "").lower()
    raw_path = archive_path("raw", f"{key}.{'pdf' if is_pdf else 'html'}")
    raw_path.write_bytes(result.body)
    meta.update(raw_file=raw_path.name, content_sha256=sha256_bytes(result.body), bytes=len(result.body))
    if is_pdf:
        try:
            blocks, tool = pdf_to_blocks(raw_path)
        except RuntimeError:
            meta["outcome"] = "pdf_unextractable"
            blocks, tool = [], "pdftotext"
        meta.update(access_method="pdf_extraction", extraction_method=tool)
        title = ""
    else:
        blocks, title, links = html_to_blocks(decode_html(result.body, result.content_type))
        meta.update(access_method="agent_assisted_fetch", title=title, link_count=len(links))
    meta.setdefault("outcome", "ok" if blocks else "js_unrenderable")
    meta["blocks"] = len(blocks)
    meta["words"] = sum(len(b.split()) for b in blocks)
    save_blocks(key, blocks, meta)
    archive_path("meta", f"{key}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return meta


def ingest(
    key: str,
    url: str,
    text_file: Path,
    *,
    method: str = "agent_assisted_fetch",
    final_url: str | None = None,
    title: str | None = None,
    expected_sha256: str | None = None,
) -> dict:
    """Archive the visible text of a page rendered in a browser (the page refused a scripted client or needs JavaScript).

    The text is canonical: one block per line, whitespace collapsed, empty lines dropped (the browser computed the same form
    and its SHA-256 is passed as ``expected_sha256``; a mismatch refuses the ingest, so the archive holds exactly the text
    that was read in the browser). The SHA-256 of that text is ``content_sha256`` (16)."""
    body = text_file.read_bytes()
    digest = sha256_bytes(body)
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError(f"{key}: archived text hash {digest[:12]} != browser hash {expected_sha256[:12]} (transcription differs)")
    raw_path = archive_path("raw", f"{key}.txt")
    raw_path.write_bytes(body)
    blocks = [b for b in body.decode("utf-8").split(chr(10)) if b]
    if any(b != norm_ws(b) for b in blocks):
        raise ValueError(f"{key}: text is not in canonical block form")
    meta = {"key": key, "url": url, "final_url": final_url, "title": title, "status": 200, "captured_on": today().isoformat(), "raw_file": raw_path.name,
            "content_sha256": digest, "bytes": len(body), "access_method": method, "outcome": "ok" if blocks else "js_unrenderable",
            "blocks": len(blocks), "words": sum(len(b.split()) for b in blocks), "rendered_text": True, "browser_verified": expected_sha256 is not None}
    save_blocks(key, blocks, meta)
    archive_path("meta", f"{key}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    return meta


def list_links(url: str, needle: str | None = None) -> list[tuple[str, str]]:
    result = fetch(url)
    if result.error or not result.body:
        raise RuntimeError(result.error or "empty body")
    _, _, links = html_to_blocks(decode_html(result.body, result.content_type))
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for href, text in links:
        absolute = urljoin(result.final_url or url, href)
        if absolute in seen or not absolute.startswith("http"):
            continue
        seen.add(absolute)
        if needle is None or needle.lower() in (absolute + " " + text).lower():
            out.append((absolute, text))
    return out


# ---------------------------------------------------------------------------
# build: specifications -> dataset records
# ---------------------------------------------------------------------------


def parse_range(spec: str | list) -> tuple[int, int]:
    if isinstance(spec, list):
        return spec[0], spec[1]
    a, _, b = str(spec).partition("-")
    return int(a), int(b or a)


def passage(blocks: list[str], span: tuple[int, int]) -> str:
    lo, hi = span
    if not (0 <= lo <= hi < len(blocks)):
        raise ValueError(f"block range {span} outside 0..{len(blocks) - 1}")
    return "\n".join(blocks[lo : hi + 1])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    args = list(sys.argv[1:] if argv is None else argv)
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    if not args:
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "links" and len(args) >= 2:
        for href, text in list_links(args[1], args[2] if len(args) > 2 else None):
            print(f"{href}  | {text[:80]}")
        return 0
    if cmd == "capture" and len(args) >= 3:
        meta = capture(args[1], args[2])
        print(json.dumps({k: v for k, v in meta.items() if k != "key"}, ensure_ascii=False))
        if meta.get("outcome") == "ok" or meta.get("blocks"):
            _, blocks = load_blocks(args[2])
            for i, b in enumerate(blocks):
                print(f"[{i}] {b[:240]}")
        return 0 if meta.get("outcome") == "ok" else 1
    if cmd == "ingest" and len(args) >= 4:
        def opt(name: str) -> str | None:
            return args[args.index(name) + 1] if name in args else None

        meta = ingest(args[1], args[2], Path(args[3]), method=opt("--method") or "agent_assisted_fetch", final_url=opt("--final"), title=opt("--title"), expected_sha256=opt("--sha"))
        print(json.dumps({k: meta[k] for k in ("key", "blocks", "words", "content_sha256", "browser_verified")}))
        return 0
    if cmd == "blocks" and len(args) == 3:
        _, blocks = load_blocks(args[1])
        lo, hi = parse_range(args[2])
        for i in range(lo, min(hi, len(blocks) - 1) + 1):
            print(f"[{i}] {blocks[i]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
