"""Build the Financial Services pilot records from the private archive (phase B and C of the pilot).

Inputs (in the private raw-source archive, ``data.fs_capture.ARCHIVE_ROOT``):

* ``text/<key>.json``   the archived blocks of a captured page (``data.fs_capture``);
* ``build/<key>.json``  one *build specification* per slot attempt, written by the person/agent capturing: the slot, the owner,
                        the source facts, the capture attempt and the candidate log, and -- for a captured page -- the
                        **passages** of the dataset representation.

A passage is a list of ``parts``; each part selects **whole archived blocks** by the beginning of its first and last block
(``[from_prefix, to_prefix]``). The representation text is therefore copied verbatim from the archive: nothing is typed, nothing is
paraphrased, nothing is completed from memory (18.7). A heading that governs a passage is simply an earlier part (11.3 rule 2). The
dataset ``Document.content`` is the passages joined by a blank line, and each passage is exactly one condition-complete chunk (the
build never splits or merges a passage: chunking is decided by the person who selects, before annotation, and frozen after).

Outputs: ``documents``, ``chunks``, ``capture_attempts`` and ``candidates`` of the dataset directory, regenerated in full and
deterministically from the specifications (ordered by ``seq``). ``evidence_annotations`` are written by ``data.fs_annotate``.
The build refuses to run once annotations exist: chunks are frozen before annotation begins (19.1).
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from data.fs_capture import ARCHIVE_ROOT, load_blocks
from data.models import CandidateRecord, CaptureAttempt, Chunk, Document, Entity

_SOURCE_BY_CLASS = {"OFFICIAL": "official_website", "REGULATORY_PUBLIC": "other_public_source", "EXTERNAL": "editorial"}


class BuildError(ValueError):
    pass


def resolve_part(blocks: list[str], part: list[str], cursor: int) -> tuple[int, int]:
    """Indices ``(lo, hi)`` of the first run of blocks, at or after ``cursor``, that starts with ``part[0]`` and ends with a block
    starting with ``part[1]`` (equal prefixes may be one block). Raises when nothing matches: no silent fallback."""
    start_prefix, end_prefix = (part + part)[:2] if len(part) == 1 else part
    lo = next((i for i in range(cursor, len(blocks)) if blocks[i].startswith(start_prefix)), None)
    if lo is None:
        raise BuildError(f"no archived block starts with {start_prefix!r} (after block {cursor})")
    hi = next((i for i in range(lo, len(blocks)) if blocks[i].startswith(end_prefix)), None)
    if hi is None:
        raise BuildError(f"no archived block starts with {end_prefix!r} after block {lo}")
    return lo, hi


def build_passages(blocks: list[str], passages: list[dict]) -> list[tuple[str, list[tuple[int, int]], dict]]:
    """``(text, block ranges, flags)`` per passage; every text is a verbatim join of archived blocks."""
    out = []
    for passage in passages:
        ranges: list[tuple[int, int]] = []
        texts: list[str] = []
        cursor = 0
        for part in passage["parts"]:
            lo, hi = resolve_part(blocks, part, cursor if passage.get("ordered", True) else 0)
            ranges.append((lo, hi))
            texts.append("\n".join(blocks[lo : hi + 1]))
            cursor = hi + 1 if passage.get("ordered", True) else 0
        out.append(("\n".join(texts), ranges, dict(passage.get("flags", {}))))
    return out


def load_specs(archive: Path) -> list[dict]:
    """Build specifications, ordered by ``seq``. Files starting with ``_`` are not specifications (``_publishers.json``)."""
    specs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((archive / "build").glob("*.json")) if not p.name.startswith("_")]
    seqs = [s["seq"] for s in specs]
    if len(set(seqs)) != len(seqs):
        raise BuildError("duplicate seq in the build specifications")
    return sorted(specs, key=lambda s: s["seq"])


def build(archive: Path = ARCHIVE_ROOT) -> dict[str, list]:
    """Records of all the specifications, as model instances (validated)."""
    documents: list[Document] = []
    chunks: list[Chunk] = []
    attempts: list[CaptureAttempt] = []
    candidates: list[CandidateRecord] = []
    n_chunk = 0
    counters = {"CAND": 0, "EXT_C": 0}
    for spec in load_specs(archive):
        document_id: str | None = None
        attempt = spec.get("attempt")
        if spec.get("passages"):
            meta, blocks = load_blocks(spec["key"])
            built = build_passages(blocks, spec["passages"])
            if meta.get("outcome") != "ok":
                raise BuildError(f"{spec['key']}: the archived capture outcome is {meta.get('outcome')!r}")
            content = "\n\n".join(text for text, _, _ in built)
            document_id = f"DOC_{len(documents) + 1:03d}"
            locator = "; ".join(f"blocks {lo}-{hi}" for _, ranges, _ in built for lo, hi in ranges)
            documents.append(
                Document(
                    id=document_id,
                    entity_id=spec["entity_id"],
                    source=spec.get("source") or _SOURCE_BY_CLASS[spec["source_class"]],
                    title=spec["title"],
                    content=content,
                    url=spec["url"],
                    final_url=spec.get("final_url") if spec.get("final_url") != spec["url"] else None,
                    metadata={"source_locator": f"{locator} of the archived visible text (sha256 {meta['content_sha256'][:16]})", "slot": spec["slot"], "capture_key": spec["key"]},
                    source_class=spec["source_class"],
                    source_authority=spec["source_authority"],
                    retrieved_at=date.fromisoformat(meta["captured_on"]),
                    content_sha256=meta["content_sha256"],
                    published_at=spec.get("published_at"),
                    valid_from=spec.get("valid_from"),
                    valid_until=spec.get("valid_until"),
                    document_status=spec.get("document_status", "current"),
                    document_type=spec["document_type"],
                    data_as_of=spec.get("data_as_of"),
                    source_version=spec.get("source_version"),
                    access_method=meta.get("access_method", "agent_assisted_fetch"),
                    extraction_method=meta.get("extraction_method"),
                    language="es",
                    representation_kind=spec.get("representation_kind", "excerpt"),
                    verification_status="verified_against_raw" if meta.get("browser_verified") or meta.get("raw_file") else "unverified",
                )
            )
            offset = 0
            for position, (text, _, flags) in enumerate(built, start=1):
                n_chunk += 1
                chunks.append(
                    Chunk(
                        id=f"CHUNK_{n_chunk:03d}",
                        document_id=document_id,
                        entity_id=spec["entity_id"],
                        text=text,
                        char_start=offset,
                        char_end=offset + len(text),
                        metadata={"position": position, **flags},
                    )
                )
                offset += len(text) + 2  # the blank line between passages
        if attempt is not None:
          attempts.append(
            CaptureAttempt(
                id=f"CAP_{len(attempts) + 1:03d}",
                entity_id=spec["entity_id"],
                slot=spec["slot"],
                attempted_at=date.fromisoformat(attempt["date"]),
                url_attempted=attempt.get("url", spec.get("url")),
                outcome=attempt["outcome"],
                document_id=document_id if attempt["outcome"] in {"ok", "states_not_offered"} else None,
                access_method=attempt.get("access_method"),
                notes=attempt.get("notes"),
            )
          )
        for cand in spec.get("candidates", []):
            external = cand["scope"] in {"external_publisher", "external_page"}
            prefix = "EXT_C" if external else "CAND"
            counters[prefix] += 1
            sep = "" if external else "_"
            seen = cand.get("date_seen") or (attempt["date"] if attempt else spec["date"])
            candidates.append(
                CandidateRecord(id=f"{prefix}{sep}{counters[prefix]:03d}", date_seen=date.fromisoformat(seen), **{k: v for k, v in cand.items() if k != "date_seen"})
            )
    entities: list[Entity] = []
    publishers = archive / "build" / "_publishers.json"
    if publishers.exists():
        entities = [Entity.model_validate(e) for e in json.loads(publishers.read_text(encoding="utf-8"))["entities"]]
    return {"documents": documents, "chunks": chunks, "capture_attempts": attempts, "candidates": candidates, "external_entities": entities}


def write_records(dataset_dir: Path, records: dict[str, list]) -> list[Path]:
    """Write the four layers (JSONL, LF). Refuses when annotations exist: chunks are frozen before annotation (19.1)."""
    annotations = dataset_dir / "evidence_annotations" / "evidence_annotations.jsonl"
    if annotations.exists() and annotations.stat().st_size > 0:
        raise BuildError("evidence annotations exist: the chunks are frozen before annotation and are not rebuilt (19.1)")
    layout = {
        "documents": "documents/documents.jsonl",
        "chunks": "chunks/chunks.jsonl",
        "capture_attempts": "capture_attempts/capture_attempts.jsonl",
        "candidates": "candidates/candidates.jsonl",
    }
    written = []
    if records.get("external_entities"):
        from data.fs_seed import entity_records

        entities = [Entity.model_validate(r) for r in entity_records()] + list(records["external_entities"])
        path = dataset_dir / "entities" / "entities.jsonl"
        path.write_text("".join(e.model_dump_json() + chr(10) for e in entities), encoding="utf-8", newline=chr(10))
        written.append(path)
    for layer, relative in layout.items():
        path = dataset_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(r.model_dump_json(exclude_none=False) + "\n" for r in records[layer]), encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    args = list(sys.argv[1:] if argv is None else argv)
    dataset_dir = Path(args[0]) if args else Path(__file__).resolve().parents[2] / "data" / "financial_services" / "v0.4.0"
    records = build()
    for path in write_records(dataset_dir, records):
        print(f"{path.relative_to(dataset_dir)}: {sum(1 for _ in path.open(encoding='utf-8'))} record(s)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
