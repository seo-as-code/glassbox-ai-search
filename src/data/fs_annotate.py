"""Write the first-pass EvidenceAnnotations of the Financial Services pilot (phase D).

The annotation rows are written by the annotator (here an LLM, Claude Code: ``annotation_basis = llm_drafted``) in the private
archive, ``annotations/*.json``, one JSON array of rows per file, in the order of the files and of the rows. A row is a compact
array::

    [chunk, need, dimension, type, scope, polarity, strength, relevance, evidence_text, condition_text, product_label, subject, rationale]

with the codes  type E/C/I/N (evidence / claim / inference / noise); scope pp/pr/br/fm/sc/lc (property / product / brand /
format / sector / locality); polarity x/a/t/c (exists / absent / typical / conditional); strength and relevance H/M/L (relevance
also N = none, only for noise). ``condition_text``, ``product_label`` and ``subject`` are ``null`` when they do not apply.

The tool **only validates and writes**. It never decides a judgment, never edits a chunk and never reads a retrieval result.
Every ``evidence_text`` and ``condition_text`` must be an exact substring of the chunk (H-6); a row that is not is an error, not
a silent fix. The derived values (``g``, ``D``, ``S``, ``absent_stated``) are computed from these rows by ``data.derivation`` and
are never stored. Chunks are frozen before annotation (19.1): the tool refuses to run if ``chunks.jsonl`` differs from the hash
recorded in the pilot log at the moment annotation started (``--chunks-sha256``).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from data.fs_capture import ARCHIVE_ROOT
from data.fs_rules import fs_issues
from data.loader import load_dataset
from data.models import EvidenceAnnotation
from data.validation import validate_dataset
from config.settings import Settings

TYPE = {"E": "evidence", "C": "claim", "I": "inference", "N": "noise"}
SCOPE = {"pp": "property", "pr": "product", "br": "brand", "fm": "format", "sc": "sector", "lc": "locality"}
POLARITY = {"x": "exists", "a": "absent", "t": "typical", "c": "conditional"}
LEVEL = {"H": "high", "M": "medium", "L": "low"}
RELEVANCE = {**LEVEL, "N": "none"}


class AnnotationError(ValueError):
    pass


def load_rows(archive: Path = ARCHIVE_ROOT) -> list[list]:
    rows: list[list] = []
    for path in sorted((archive / "annotations").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for row in data:
            if len(row) != 13:
                raise AnnotationError(f"{path.name}: a row must have 13 fields, found {len(row)}: {row[:3]}")
            rows.append(row)
    return rows


def build_annotations(rows: list[list], chunk_text: dict[str, str]) -> list[EvidenceAnnotation]:
    out: list[EvidenceAnnotation] = []
    for n, row in enumerate(rows, start=1):
        chunk, need, dim, typ, scope, pol, strength, rel, evidence, condition, label, subject, why = row
        if chunk not in chunk_text:
            raise AnnotationError(f"row {n}: unknown chunk {chunk}")
        text = chunk_text[chunk]
        if evidence not in text:
            raise AnnotationError(f"row {n} ({chunk}): evidence_text is not a substring of the chunk: {evidence[:70]!r}")
        if condition is not None and condition not in text:
            raise AnnotationError(f"row {n} ({chunk}): condition_text is not a substring of the chunk: {condition[:70]!r}")
        try:
            out.append(
                EvidenceAnnotation(
                    id=f"EVID_{n:03d}",
                    chunk_id=chunk,
                    information_need_id=need,
                    dimension=dim,
                    evidence_type=TYPE[typ],
                    evidence_scope=SCOPE[scope],
                    evidence_polarity=POLARITY[pol],
                    evidence_strength=LEVEL[strength],
                    relevance=RELEVANCE[rel],
                    annotation_basis="llm_drafted",
                    evidence_text=evidence,
                    condition_text=condition,
                    rationale=why,
                    subject_entity_id=subject,
                    product_label=label,
                )
            )
        except (KeyError, ValueError) as exc:
            raise AnnotationError(f"row {n} ({chunk}): {exc}") from exc
    return out


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    args = list(sys.argv[1:] if argv is None else argv)
    dataset_dir = Path(__file__).resolve().parents[2] / "data" / "financial_services" / "v0.4.0"
    expected = args[args.index("--chunks-sha256") + 1] if "--chunks-sha256" in args else None
    chunks_path = dataset_dir / "chunks" / "chunks.jsonl"
    actual = hashlib.sha256(chunks_path.read_bytes()).hexdigest()
    if expected is not None and actual != expected:
        print(f"REFUSED: chunks.jsonl is {actual[:12]}, not the frozen {expected[:12]} (chunks are frozen before annotation).")
        return 1
    ds = load_dataset(Settings(data_dir=dataset_dir))
    annotations = build_annotations(load_rows(), {c.id: c.text for c in ds.chunks})
    path = dataset_dir / "evidence_annotations" / "evidence_annotations.jsonl"
    path.write_text("".join(a.model_dump_json() + chr(10) for a in annotations), encoding="utf-8", newline=chr(10))
    ds = load_dataset(Settings(data_dir=dataset_dir))
    issues = validate_dataset(ds)
    print(f"{len(annotations)} annotation(s) written; structural issues: {len(issues)}")
    for issue in issues[:30]:
        print(" ", issue)
    return 0 if not issues else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
