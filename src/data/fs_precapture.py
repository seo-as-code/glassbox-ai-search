"""Pre-capture check of the Financial Services pilot (phase A of the pilot authorisation). **Fails closed.**

    python -m data.fs_precapture            # exits 0 only if every condition holds

Conditions (each is reported, none is skipped; one failure makes the whole check fail):

1. the Git tag ``financial-services-v0.4.0-pre-capture`` exists, is an annotated tag and points to a commit that is an
   ancestor of ``HEAD``;
2. every pre-registered input recorded in the manifest (gates A, B, D, the guidelines, the agreement protocol) has the
   same SHA-256 in the manifest, in the working tree and in the tagged commit, and the specification and the design
   records are byte-identical to the tagged commit;
3. the dataset version is 0.4.0 and the manifest status is ``draft``;
4. every gate record is approved (name, date, tag, hash);
5. the pilot contains exactly WEB_001, WEB_005 and WEB_008 and the stage is ``pilot``;
6. (``require_empty``) no document, chunk, annotation, capture attempt, candidate or review entry exists yet.

A pilot is never extended by this check: the seven other subjects have no slot attempted (``expansion not authorised``).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from data.fs_seed import GATE_DOCUMENTS, PILOT_ENTITY_IDS, PILOT_TAG

SPECIFICATION = "docs/financial_services/FINANCIAL_SERVICES_GROUND_TRUTH_SPECIFICATION_v0.4.0.md"
DESIGN_FILES = (
    "data/financial_services/v0.4.0/dataset.json",
    "data/financial_services/v0.4.0/entities/entities.jsonl",
    "data/financial_services/v0.4.0/information_needs/information_needs.jsonl",
    "data/financial_services/v0.4.0/queries/queries.jsonl",
)
CORPUS_LAYERS = (
    "documents/documents.jsonl",
    "chunks/chunks.jsonl",
    "evidence_annotations/evidence_annotations.jsonl",
    "capture_attempts/capture_attempts.jsonl",
    "candidates/candidates.jsonl",
    "review_log/review_log.jsonl",
    "source_conflicts/source_conflicts.jsonl",
)


@dataclass
class Condition:
    name: str
    ok: bool
    detail: str


def _git(repo: Path, *args: str) -> tuple[int, bytes]:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True)
    return proc.returncode, proc.stdout


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def precapture_check(repo_root: Path, *, tag: str = PILOT_TAG, require_empty: bool = True) -> list[Condition]:
    out: list[Condition] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        out.append(Condition(name, ok, detail))

    code, tag_type = _git(repo_root, "cat-file", "-t", f"refs/tags/{tag}")
    add("tag exists and is annotated", code == 0 and tag_type.strip() == b"tag", tag_type.decode().strip() or "missing")
    code, commit = _git(repo_root, "rev-parse", f"{tag}^{{commit}}")
    commit_id = commit.decode().strip()
    add("tag resolves to a commit", code == 0 and len(commit_id) == 40, commit_id)
    code, _ = _git(repo_root, "merge-base", "--is-ancestor", commit_id or "none", "HEAD")
    add("tagged commit is an ancestor of HEAD", code == 0)

    dataset_dir = repo_root / "data" / "financial_services" / "v0.4.0"
    manifest_path = dataset_dir / "dataset.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    add("dataset version is 0.4.0 and status is draft", manifest.get("version") == "0.4.0" and manifest.get("status") == "draft", f"{manifest.get('version')} / {manifest.get('status')}")

    for gate, relative in GATE_DOCUMENTS.items():
        record = manifest.get("pre_registration", {}).get(gate, {})
        working = _sha((repo_root / relative).read_bytes())
        code, blob = _git(repo_root, "show", f"{tag}:{relative}")
        tagged = _sha(blob) if code == 0 else "missing at tag"
        add(
            f"gate {gate}: manifest = working tree = tagged text",
            record.get("sha256") == working == tagged,
            f"manifest {str(record.get('sha256'))[:12]}, working {working[:12]}, tag {tagged[:12]}",
        )
        add(
            f"gate {gate}: approved (name, date, tag)",
            bool(record.get("approved_by") and record.get("approved_on") and record.get("git_tag") == tag),
            f"{record.get('approved_by')} {record.get('approved_on')} {record.get('git_tag')}",
        )
    for relative in (SPECIFICATION, *DESIGN_FILES):
        code, blob = _git(repo_root, "show", f"{tag}:{relative}")
        working = (repo_root / relative).read_bytes()
        add(f"{relative}: identical to the tagged commit", code == 0 and _sha(blob) == _sha(working), f"{_sha(working)[:12]}")

    pilot = manifest.get("pilot_entity_ids")
    add("pilot entities are exactly WEB_001, WEB_005, WEB_008", pilot == PILOT_ENTITY_IDS and manifest.get("construction_stage") == "pilot", f"{pilot} / {manifest.get('construction_stage')}")
    if require_empty:
        for layer in CORPUS_LAYERS:
            path = dataset_dir / layer
            empty = (not path.exists()) or path.stat().st_size == 0
            add(f"no captured data yet: {layer}", empty, "empty" if empty else f"{path.stat().st_size} bytes")
    return out


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    repo_root = Path(__file__).resolve().parents[2]
    conditions = precapture_check(repo_root, require_empty="--allow-data" not in args)
    for c in conditions:
        print(("PASS " if c.ok else "FAIL ") + c.name + (f"  [{c.detail}]" if c.detail else ""))
    ok = all(c.ok for c in conditions)
    print("PRE-CAPTURE CHECK: " + ("PASS" if ok else "FAIL CLOSED"))
    return 0 if ok else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
