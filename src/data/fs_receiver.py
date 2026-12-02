"""Local receiver for pages captured through a real browser (Financial Services pilot, phase B).

Several bank sites refuse scripted HTTP clients (HTTP 403) but serve an anonymous visitor in a browser. For those, the page is
opened in the browser pane exactly as a visitor would see it, and the visible text and the rendered HTML are sent to this
receiver, which is bound to ``127.0.0.1`` only and writes **only** into the private raw-source archive (outside the repository,
18.1). The archived HTML is the captured source content: its SHA-256 is ``Document.content_sha256`` (16).

    python -m data.fs_receiver            # listens on 127.0.0.1:8765

It adds no judgment: it stores bytes, splits the visible text into lines (the blocks the build selects whole), and records the
capture metadata. Nothing here reads a retrieval result.
"""
from __future__ import annotations

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

from data.fs_capture import archive_path, norm_ws, save_blocks, sha256_bytes, today

PORT = 8765
_KEY = re.compile(r"^[A-Za-z0-9_.-]{3,80}$")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:  # quiet
        return

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            key = data["key"]
            if not _KEY.match(key):
                raise ValueError("bad key")
            html = data.get("html", "")
            text = data["text"]
            raw = html.encode("utf-8") if html else text.encode("utf-8")
            raw_name = f"{key}.html" if html else f"{key}.txt"
            archive_path("raw", raw_name).write_bytes(raw)
            lines = [norm_ws(line) for line in text.split("\n")]
            blocks: list[str] = []
            for line in lines:
                if len(line) >= 2 and (not blocks or blocks[-1] != line):
                    blocks.append(line)
            meta = {
                "key": key,
                "url": data["url"],
                "final_url": data.get("final_url"),
                "title": data.get("title"),
                "status": 200,
                "captured_on": today().isoformat(),
                "raw_file": raw_name,
                "content_sha256": sha256_bytes(raw),
                "bytes": len(raw),
                "access_method": data.get("access_method", "agent_assisted_fetch"),
                "text_mode": data.get("mode", "visible"),
                "outcome": "ok" if blocks else "js_unrenderable",
                "blocks": len(blocks),
                "words": sum(len(b.split()) for b in blocks),
            }
            save_blocks(key, blocks, meta)
            archive_path("meta", f"{key}.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
            body = json.dumps({"ok": True, "blocks": len(blocks), "words": meta["words"], "sha": meta["content_sha256"][:12]}).encode()
            self.send_response(200)
        except Exception as exc:  # report to the caller, never crash the receiver
            body = json.dumps({"ok": False, "error": str(exc)}).encode()
            self.send_response(400)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> int:  # pragma: no cover
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"receiver on 127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
