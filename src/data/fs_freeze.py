"""Freeze readiness and freeze-candidate preparation for Financial Services (IP-1, steps 2.8, 2.11, 3).

    python -m data.fs_freeze readiness data/financial_services/v0.4.0
    python -m data.fs_freeze reports   data/financial_services/v0.4.0 docs/financial_services/reports
    python -m data.fs_freeze candidate data/financial_services/v0.4.0     # only when readiness is FREEZE READY

``readiness`` runs **every** check and lists each one with its state; the verdict is ``FREEZE READY`` only
if all of them pass, otherwise ``NOT READY``. A check that needs a recorded human act (an approval, a review,
a second annotation pass, an agreement report) is ``pending`` until the record exists: **the code never
satisfies a human requirement on anyone's behalf**, and it never relaxes a locked threshold or a gate.

``candidate`` turns a ``FREEZE READY`` draft into a ``freeze_candidate``: it sets the manifest status, writes
``MANIFEST.sha256`` (refusing to overwrite one) and verifies it byte for byte. It does **not** mark the dataset
``frozen``: that status is the owner's, set after the final report confirms every check (the Controlled Retrieval
evaluation accepts only ``frozen``, ``data.retrieval.corpus``). No retrieval, metric or Answer Engine observation
is involved at any point.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from config.settings import Settings
from data.fs_quality import CriterionResult, coverage_report, experimental_criteria, quality_report, render_coverage_markdown, render_quality_markdown
from data.fs_rules import fs_issues
from data.fs_seed import GATE_DOCUMENTS
from data.fs_thresholds import LOCKED_ACCEPTANCE_THRESHOLDS
from data.loader import Dataset, load_dataset
from data.manifest import DATASET_MANIFEST_NAME, HASH_MANIFEST_NAME, DatasetManifest, verify_hash_manifest, write_hash_manifest
from data.validation import validate_dataset

AGREEMENT_FILE = Path("agreement") / "agreement.json"


class AgreementReport(BaseModel):
    """The measured agreement of the double-annotation sample (27.2 Q-Annotation consistency). It is produced from
    the two annotation passes with ``data.fs_agreement`` and stored with the dataset; the second-pass labels are
    never overwritten by the first (19.6)."""

    model_config = ConfigDict(extra="forbid")

    judged_pairs: int = Field(ge=1, description="(chunk, need) pairs judged in total.")
    double_annotated_pairs: int = Field(ge=1)
    cohen_kappa: dict[Literal["evidence_type", "evidence_scope", "evidence_polarity"], float | None]
    weighted_kappa_grade: float | None
    weighted_kappa_weights: Literal["linear", "quadratic"]
    independence_note: str = Field(min_length=1, description="Drafter and second pass: same model family or not (19.8).")


@dataclass
class Check:
    id: str
    description: str
    status: str  # pass | fail | pending
    detail: str = ""

    def as_dict(self) -> dict:
        return {"id": self.id, "description": self.description, "status": self.status, "detail": self.detail}


@dataclass
class Readiness:
    dataset: str
    checks: list[Check] = field(default_factory=list)
    experimental: list[CriterionResult] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return all(c.status == "pass" for c in self.checks)

    @property
    def verdict(self) -> str:
        return "FREEZE READY" if self.ready else "NOT READY"

    def as_dict(self) -> dict:
        return {
            "dataset": self.dataset,
            "verdict": self.verdict,
            "checks": [c.as_dict() for c in self.checks],
            "experimental_criteria": [r.as_dict() for r in self.experimental],
        }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _review_checks(dataset: Dataset, manifest: DatasetManifest) -> list[Check]:
    """Review scope of D-23 (19.7): 100 % of ``conditional`` and ``evidence``-type annotations, a random 25 % of the
    rest, and a double annotation of >= 20 % of the reviewed set and >= 20 % of the judged pairs."""
    annotations = dataset.evidence_annotations
    reviewed = {r for e in dataset.review_log if e.kind == "annotation_review" and e.layer == "evidence_annotations" for r in e.record_ids}
    mandatory = [a for a in annotations if a.evidence_polarity == "conditional" or a.evidence_type == "evidence"]
    rest = [a for a in annotations if a not in mandatory]
    missing = sorted(a.id for a in mandatory if a.id not in reviewed)
    need_random = math.ceil(LOCKED_ACCEPTANCE_THRESHOLDS["review_share_other_random"] * len(rest))
    got_random = sum(1 for a in rest if a.id in reviewed)
    checks = [
        Check(
            "D-23/mandatory-review",
            "100 % of conditional annotations and of annotations of type evidence were reviewed by a person",
            "pass" if annotations and not missing else ("pending" if not annotations else "fail"),
            f"{len(mandatory) - len(missing)}/{len(mandatory)} reviewed" + (f"; missing {missing[:8]}" if missing else ""),
        ),
        Check(
            "D-23/random-review",
            "a random 25 % of the other annotations were reviewed",
            "pass" if annotations and got_random >= need_random else ("pending" if not annotations else "fail"),
            f"{got_random}/{need_random} required of {len(rest)}",
        ),
    ]
    double_chunks = {r for e in dataset.review_log if e.kind == "double_annotation" and e.layer == "chunks" for r in e.record_ids}
    chunk_ids = {c.id for c in dataset.chunks}
    pair_share = len(double_chunks & chunk_ids) / len(chunk_ids) if chunk_ids else 0.0
    reviewed_set = [a for a in annotations if a.id in reviewed]
    chunk_of = {a.id: a.chunk_id for a in annotations}
    double_reviewed = sum(1 for a in reviewed_set if chunk_of[a.id] in double_chunks)
    reviewed_share = double_reviewed / len(reviewed_set) if reviewed_set else 0.0
    floor = LOCKED_ACCEPTANCE_THRESHOLDS["double_annotation_share_of_judged_pairs"]
    checks.append(
        Check(
            "D-23/double-annotation",
            ">= 20 % of the reviewed set and >= 20 % of the judged (chunk, need) pairs were double-annotated (both hold)",
            "pass" if annotations and pair_share >= floor and reviewed_share >= LOCKED_ACCEPTANCE_THRESHOLDS["double_annotation_share_of_reviewed"] else ("pending" if not annotations else "fail"),
            f"{pair_share:.0%} of chunks (every chunk is judged against every need), {reviewed_share:.0%} of the reviewed annotations",
        )
    )
    disagreements = {r for e in dataset.review_log if e.kind == "double_annotation" and e.outcome == "disagreement_logged" for r in e.record_ids}
    adjudicated = {r for e in dataset.review_log if e.kind == "adjudication" for r in e.record_ids}
    open_ = sorted(disagreements - adjudicated)
    any_double = any(e.kind == "double_annotation" for e in dataset.review_log)
    checks.append(
        Check(
            "19.6/adjudication",
            "every logged disagreement was adjudicated and logged",
            "fail" if open_ else ("pass" if any_double else "pending"),
            f"unadjudicated: {open_[:8]}" if open_ else (f"{len(disagreements)} disagreement(s), all adjudicated" if any_double else "no double annotation recorded yet"),
        )
    )
    return checks


def _agreement_check(dataset_dir: Path) -> Check:
    path = dataset_dir / AGREEMENT_FILE
    if not path.exists():
        return Check("27.2/annotation-consistency", "Cohen's kappa >= 0.70 (type, scope, polarity) and weighted kappa >= 0.70 (grade)", "pending", f"no {AGREEMENT_FILE.as_posix()}: the second annotation pass has not been measured")
    report = AgreementReport.model_validate(json.loads(path.read_text(encoding="utf-8")))
    bound = LOCKED_ACCEPTANCE_THRESHOLDS["min_cohen_kappa"]
    values = {**{k: v for k, v in report.cohen_kappa.items()}, "grade": report.weighted_kappa_grade}
    failing = {k: v for k, v in values.items() if v is None or v < bound}
    return Check(
        "27.2/annotation-consistency",
        "Cohen's kappa >= 0.70 (type, scope, polarity) and weighted kappa >= 0.70 (grade)",
        "fail" if failing else "pass",
        f"kappas {values} ({report.weighted_kappa_weights} weights); below the locked bound or undefined: {failing}" if failing else f"kappas {values} ({report.weighted_kappa_weights} weights)",
    )


def _frozen_history_check(repo_root: Path) -> Check:
    problems: list[str] = []
    checked: list[str] = []
    for manifest_path in sorted((repo_root / "data").glob("*/*/" + DATASET_MANIFEST_NAME)):
        status = json.loads(manifest_path.read_text(encoding="utf-8")).get("status")
        if status == "frozen" and (manifest_path.parent / HASH_MANIFEST_NAME).exists():
            checked.append(manifest_path.parent.relative_to(repo_root).as_posix())
            problems += [f"{checked[-1]}: {p}" for p in verify_hash_manifest(manifest_path.parent)]
    return Check("2.11/frozen-history-untouched", "every frozen historical dataset is byte-identical to its hash manifest", "fail" if problems else "pass", "; ".join(problems) if problems else f"verified: {checked}")


def freeze_readiness(dataset_dir: Path, repo_root: Path) -> Readiness:
    """Run every freeze check on the dataset in ``dataset_dir`` (nothing is modified)."""
    dataset = load_dataset(Settings(data_dir=dataset_dir))
    manifest = dataset.manifest
    assert manifest is not None
    readiness = Readiness(dataset=manifest.ref)
    checks = readiness.checks
    if not manifest.is_financial_services_profile:
        checks.append(Check("profile", "the manifest is a Financial Services profile", "fail", "document_type_rules is empty"))
        return readiness
    structural = validate_dataset(dataset)
    full = fs_issues(dataset, manifest, completeness=True)
    seen = {(i.rule, i.message) for i in structural}
    completeness_only = [(r, m) for r, m in full if (r, m) not in seen]
    problems = [f"[{i.rule}] {i.message}" for i in structural] + [f"[{r}] {m}" for r, m in completeness_only]
    checks.append(
        Check(
            "validation",
            "full validation (structural and completeness tiers) reports no issue",
            "pass" if not problems else "fail",
            f"{len(problems)} issue(s)" + (f": {problems[:5]}" + (" ..." if len(problems) > 5 else "") if problems else ""),
        )
    )
    checks.append(
        Check("stage", "construction_stage is 'full' (a pilot is never frozen)", "pass" if manifest.construction_stage == "full" else "fail", f"construction_stage = {manifest.construction_stage!r}")
    )
    for gate, relative in GATE_DOCUMENTS.items():
        record = manifest.pre_registration.get(gate)  # type: ignore[call-overload]
        if record is None:
            checks.append(Check(f"gate/{gate}", f"gate {gate} has an approval record", "fail", "no record"))
            continue
        current = _sha256(repo_root / relative)
        if not record.approved:
            checks.append(Check(f"gate/{gate}", f"gate {gate} was approved by the owner (name, date, git tag, text hash)", "pending", "approved_by / approved_on / git_tag not recorded"))
        elif record.sha256 != current:
            checks.append(Check(f"gate/{gate}", f"gate {gate} approval refers to the current text", "fail", f"approved text {str(record.sha256)[:12]} != current {current[:12]}"))
        else:
            checks.append(Check(f"gate/{gate}", f"gate {gate} was approved by the owner", "pass", f"{record.approved_by}, {record.approved_on}, tag {record.git_tag}"))
    checks += _review_checks(dataset, manifest)
    checks.append(_agreement_check(dataset_dir))
    readiness.experimental = experimental_criteria(dataset, manifest)
    for result in readiness.experimental:
        if result.id in {"Q-Evidence quality", "Q-Temporal integrity"}:
            state = {"pass": "pass", "fail": "fail", "not_evaluable": "pending"}[result.status]
            checks.append(Check(f"27.2/{result.id}", f"{result.id} meets its locked threshold", state, result.detail))
    checks.append(_frozen_history_check(repo_root))
    return readiness


def render_readiness_markdown(readiness: Readiness) -> str:
    lines = [f"# Freeze readiness: {readiness.dataset}", "", f"**Verdict: {readiness.verdict}**", "", "| check | state | detail |", "|---|---|---|"]
    for c in readiness.checks:
        lines.append(f"| {c.id} | {c.status} | {c.detail.replace('|', '/')} |")
    lines += ["", "## Experimental criteria (27.2): reported, each judged separately", "", "| criterion | status | detail |", "|---|---|---|"]
    for r in readiness.experimental:
        lines.append(f"| {r.id} | {r.status}{' (interpreted)' if r.interpreted else ''} | {r.detail.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def write_reports(dataset_dir: Path, out_dir: Path, repo_root: Path) -> list[Path]:
    """Write the coverage, quality and readiness reports (JSON and Markdown) outside the dataset directory,
    so that producing a report never changes a hashed file."""
    dataset = load_dataset(Settings(data_dir=dataset_dir))
    manifest = dataset.manifest
    assert manifest is not None
    out_dir.mkdir(parents=True, exist_ok=True)
    readiness = freeze_readiness(dataset_dir, repo_root)
    artefacts = {
        "coverage_report": (coverage_report(dataset, manifest), render_coverage_markdown),
        "quality_report": (quality_report(dataset, manifest), render_quality_markdown),
        "freeze_readiness": (readiness.as_dict(), lambda _r: render_readiness_markdown(readiness)),
    }
    written: list[Path] = []
    for name, (payload, render) in artefacts.items():
        json_path = out_dir / f"{name}.json"
        md_path = out_dir / f"{name}.md"
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8", newline="\n")
        md_path.write_text(render(payload), encoding="utf-8", newline="\n")
        written += [json_path, md_path]
    return written


def prepare_freeze_candidate(dataset_dir: Path, repo_root: Path) -> Readiness:
    """Make a ``FREEZE READY`` draft a ``freeze_candidate``. Refuses (``RuntimeError``) otherwise."""
    readiness = freeze_readiness(dataset_dir, repo_root)
    if not readiness.ready:
        failing = [c.id for c in readiness.checks if c.status != "pass"]
        raise RuntimeError(f"not FREEZE READY; checks that do not pass: {failing}")
    manifest_path = dataset_dir / DATASET_MANIFEST_NAME
    record = json.loads(manifest_path.read_text(encoding="utf-8"))
    if record.get("status") != "draft":
        raise RuntimeError(f"manifest status is {record.get('status')!r}; only a draft becomes a freeze candidate.")
    if (dataset_dir / HASH_MANIFEST_NAME).exists():
        raise RuntimeError(f"{HASH_MANIFEST_NAME} already exists; a recorded manifest is never regenerated.")
    record["status"] = "freeze_candidate"
    manifest_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_hash_manifest(dataset_dir)
    problems = verify_hash_manifest(dataset_dir)
    if problems:
        raise RuntimeError(f"hash manifest does not verify right after writing: {problems}")
    return readiness


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    repo_root = Path(__file__).resolve().parents[2]
    if len(args) >= 2 and args[0] == "readiness":
        readiness = freeze_readiness(Path(args[1]), repo_root)
        print(render_readiness_markdown(readiness))
        return 0 if readiness.ready else 1
    if len(args) == 3 and args[0] == "reports":
        for path in write_reports(Path(args[1]), Path(args[2]), repo_root):
            print(path)
        return 0
    if len(args) == 2 and args[0] == "candidate":
        try:
            readiness = prepare_freeze_candidate(Path(args[1]), repo_root)
        except RuntimeError as exc:
            print(f"REFUSED: {exc}")
            return 1
        print(f"{readiness.dataset}: freeze_candidate written; hash manifest verified.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
