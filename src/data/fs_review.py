"""Owner review package and agreement computation of the Financial Services pilot (D-23, decisions O-4, O-5).

Two things, both mechanical:

* ``write_package`` prepares the material the OWNER needs for the D-23 review, the blind second annotation and the
  adjudication. It selects the review set and the double-annotation sample with a fixed, recorded rule (no judgment) and
  writes CSV sheets. It never edits a first-pass annotation, never produces a second annotation and never adjudicates.
* ``compare_passes`` computes the pre-registered agreement (``AGREEMENT_PROTOCOL_v0.4.0.md``: linear weighted kappa of the
  derived grade over (chunk, need) pairs; Cohen's kappa for type, scope and polarity over annotation keys) from a second
  pass **filled in by a person**. It refuses an incomplete second pass, lists every disagreement, prepares the
  adjudication sheet with empty decision columns, and never changes a number to reach the threshold.

A model is never the second annotator: the only source of second-pass rows is the CSV the owner returns.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from data.derivation import SubjectAttributionError, annotation_base, attributed_subject, normalise_product_label
from data.fs_rules import fs_issues
from data.fs_agreement import agreement_rate, cohens_kappa, weighted_kappa
from data.fs_thresholds import LOCKED_ACCEPTANCE_THRESHOLDS
from data.loader import Dataset, load_dataset
from data.validation import find_legacy_relevance_anomalies, validate_dataset
from data.models import EvidenceAnnotation
from config.settings import Settings

SELECTION_SEED = "financial_services_es_retail_banking_0.4.0|D-23|v1"
GRADES = (0, 1, 2, 3)
NONE = "<none>"
DELIMITER = ";"

SECOND_PASS_COLUMNS = [
    "case_id", "chunk_ref", "need_id", "status", "dimension", "evidence_type", "evidence_scope", "evidence_polarity",
    "evidence_strength", "relevance", "subject_entity_id", "product_label", "evidence_text", "condition_text", "notes",
]
CODES = {
    "evidence_type": {"evidence", "claim", "inference", "noise"},
    "evidence_scope": {"property", "product", "brand", "format", "sector", "locality"},
    "evidence_polarity": {"exists", "absent", "typical", "conditional"},
    "evidence_strength": {"high", "medium", "low"},
    "relevance": {"high", "medium", "low", "none"},
}


class IncompleteSecondPass(ValueError):
    pass


# ----------------------------------------------------------------------------------------------- calibration selection
CALIBRATION_SEED = "financial_services_es_retail_banking_0.4.0|D-23|calibration|v2"
CALIBRATION_ALGORITHM = "greedy_feature_cover_v1"
FOLDER_A = "A_calibration_set"
FOLDER_B = "B_blind_second_pass"
FOLDER_C = "C_first_pass_reference_DO_NOT_OPEN_UNTIL_SECOND_PASS"
FOLDER_D = "D_private_mapping"
DEFAULT_OUT_DIR = Path(__file__).resolve().parents[2] / "docs" / "financial_services" / "reports" / "owner_review"
STATUS = "READY FOR SECOND ANNOTATION"


def _h(seed: str, *parts: str) -> str:
    return hashlib.sha256("|".join((seed, *parts)).encode("utf-8")).hexdigest()


def _rank(*parts: str) -> str:
    return _h(SELECTION_SEED, *parts)


@dataclass(frozen=True)
class ReviewSelection:
    mandatory: tuple[str, ...]
    random_other: tuple[str, ...]
    double_chunks: tuple[str, ...]

    @property
    def reviewed(self) -> set[str]:
        return set(self.mandatory) | set(self.random_other)


def _stratum(dataset: Dataset, document_id: str) -> str:
    entities = {e.id: e for e in dataset.entities}
    doc = next(d for d in dataset.documents if d.id == document_id)
    owner = entities[doc.entity_id]
    if owner.role == "subject":
        return owner.id
    return "sector" if doc.entity_id in {"SRC_001", "SRC_002"} else "external"


def merged_ledger_chunks(out_dir: Path = DEFAULT_OUT_DIR) -> set[str]:
    """Chunks whose first-pass rows were merged under the one-judgment-per-key rule (the ledger written at annotation time)."""
    path = out_dir / FOLDER_C / "merged_rows_ledger.json"
    if not path.exists():
        return set()
    return {row["key"]["chunk_id"] for row in json.loads(path.read_text(encoding="utf-8"))["merged_rows"]}


def chunk_features(dataset: Dataset, ledger_chunks: set[str]) -> dict[str, set[str]]:
    """The coverage features of every chunk, derived only from the stored first-pass annotations and records."""
    from data.fs_rules import lint_report

    lint_chunks = set(lint_report(dataset, dataset.manifest)) if dataset.manifest.is_financial_services_profile else set()
    superseded = {d.id for d in dataset.documents if d.document_status == "superseded"}
    chunk_doc = {c.id: c.document_id for c in dataset.chunks}
    features: dict[str, set[str]] = {c.id: set() for c in dataset.chunks}
    for c in dataset.chunks:
        f = features[c.id]
        f.add(f"stratum:{_stratum(dataset, c.document_id)}")
        if c.metadata.get("product_label_unavailable") is True:
            f.add("product_label_unavailable")
        if c.document_id in superseded:
            f.add("stale")
        if c.id in ledger_chunks:
            f.add("ambiguous:merged_key")
        if c.id in lint_chunks:
            f.add("ambiguous:lint_flag")
    for a in dataset.evidence_annotations:
        f = features[a.chunk_id]
        f.update({f"polarity:{a.evidence_polarity}", f"scope:{a.evidence_scope}", f"type:{a.evidence_type}",
                  f"need:{a.information_need_id}", f"dimension:{a.information_need_id}/{a.dimension}"})
        if a.evidence_strength == "low":
            f.add("ambiguous:low_strength")
    assert set(chunk_doc) == set(features)
    return features


def _required(feature: str) -> int:
    return 2 if feature.startswith(("stratum:", "ambiguous:")) else 1


#: The categories the owner asked the calibration set to cover (decision of 2026-10-06), as (label, feature) pairs.
REQUESTED_CATEGORIES = [
    ("exists", "polarity:exists"), ("conditional", "polarity:conditional"), ("absence / negative evidence", "polarity:absent"),
    ("typical (generalisation)", "polarity:typical"),
    ("scope product", "scope:product"), ("scope property", "scope:property"), ("scope sector", "scope:sector"),
    ("scope format", "scope:format"), ("scope brand", "scope:brand"), ("scope locality", "scope:locality"),
    ("product_label_unavailable", "product_label_unavailable"), ("stale document", "stale"),
    ("potentially ambiguous: merged key", "ambiguous:merged_key"), ("potentially ambiguous: lint flag", "ambiguous:lint_flag"),
    ("potentially ambiguous: low-strength annotation", "ambiguous:low_strength"),
    ("type evidence", "type:evidence"), ("type claim", "type:claim"), ("type noise", "type:noise"),
]


def select_calibration(dataset: Dataset, ledger_chunks: set[str] | None = None) -> tuple[list[str], dict]:
    """Deterministic selection of the real pilot chunks that form the calibration / second-pass set.

    Size: ``ceil(20 % of the chunks)`` (the pre-registered share of the double-annotation sample, ``AGREEMENT_PROTOCOL`` 1).
    Algorithm ``greedy_feature_cover_v1``: the chunks flagged ``product_label_unavailable`` are included first; then, until the
    size is reached, the chunk that adds the most still-uncovered features (each feature needs 1 chunk, each stratum and each
    ambiguity indicator needs 2); ties are broken by ``sha256(seed | chunk id)``. No chunk text is edited or created.
    Returns the sorted chunk ids and the coverage record (categories covered / not reached / NOT AVAILABLE IN PILOT).
    """
    ledger = merged_ledger_chunks() if ledger_chunks is None else ledger_chunks
    features = chunk_features(dataset, ledger)
    size = math.ceil(LOCKED_ACCEPTANCE_THRESHOLDS["double_annotation_share_of_judged_pairs"] * len(dataset.chunks))
    chosen = sorted(c for c, f in features.items() if "product_label_unavailable" in f)
    count: Counter = Counter(f for c in chosen for f in features[c])
    while len(chosen) < size:
        def gain(c: str) -> int:
            return sum(1 for f in features[c] if count[f] < _required(f))

        best = min((c for c in features if c not in chosen), key=lambda c: (-gain(c), _h(CALIBRATION_SEED, c)))
        chosen.append(best)
        count.update(features[best])
    chosen = sorted(chosen)

    def status(feature: str) -> dict:
        available = sum(1 for f in features.values() if feature in f)
        selected = sum(1 for c in chosen if feature in features[c])
        state = "NOT AVAILABLE IN PILOT" if available == 0 else ("covered" if selected >= min(_required(feature), available) else "available but not reached")
        return {"chunks_in_pilot": available, "chunks_in_set": selected, "status": state}

    dims = [f"dimension:{n}/{d}" for n, ds_ in sorted(dataset.manifest.dimensions_by_need.items()) for d in ds_]
    record = {
        "categories": {label: status(feature) for label, feature in REQUESTED_CATEGORIES},
        "dimensions": {d.removeprefix("dimension:"): status(d) for d in dims},
        "needs": {n.id: status(f"need:{n.id}") for n in dataset.information_needs},
        "strata": {s.removeprefix("stratum:"): status(s) for s in sorted({f for fs in features.values() for f in fs if f.startswith("stratum:")})},
    }
    return chosen, record


def _chunk_features_for_report(dataset: Dataset, chosen: list[str], ledger_chunks: set[str]) -> dict[str, list[str]]:
    features = chunk_features(dataset, ledger_chunks)
    return {c: sorted(features[c]) for c in chosen}


def select_review(dataset: Dataset, ledger_chunks: set[str] | None = None) -> ReviewSelection:
    """D-23 review set (19.7) and the double-annotation (calibration) sample.

    * mandatory: every ``conditional`` annotation and every annotation of type ``evidence``;
    * random: ``ceil(25 %)`` of the others, ordered by ``sha256(seed | annotation id)``;
    * double sample: ``select_calibration`` (real pilot chunks, 20 %, coverage-driven, deterministic).
    """
    annotations = dataset.evidence_annotations
    mandatory = sorted(a.id for a in annotations if a.evidence_polarity == "conditional" or a.evidence_type == "evidence")
    rest = sorted((a.id for a in annotations if a.id not in set(mandatory)), key=lambda i: _rank("annotation", i))
    need_random = math.ceil(LOCKED_ACCEPTANCE_THRESHOLDS["review_share_other_random"] * len(rest))
    random_other = sorted(rest[:need_random])
    chosen, _ = select_calibration(dataset, ledger_chunks)
    return ReviewSelection(tuple(mandatory), tuple(random_other), tuple(chosen))


def double_sample_shares(dataset: Dataset, selection: ReviewSelection) -> dict:
    chunk_of = {a.id: a.chunk_id for a in dataset.evidence_annotations}
    reviewed = selection.reviewed
    covered = sum(1 for i in reviewed if chunk_of[i] in selection.double_chunks)
    return {"chunks": len(selection.double_chunks) / len(dataset.chunks), "reviewed_annotations": covered / len(reviewed) if reviewed else 0.0}


# ----------------------------------------------------------------------------------------------- the package
def _first_pass_rows(dataset: Dataset, selection: ReviewSelection) -> list[dict]:
    chunks = {c.id: c for c in dataset.chunks}
    documents = {d.id: d for d in dataset.documents}
    entities = {e.id: e for e in dataset.entities}
    rows = []
    for a in dataset.evidence_annotations:
        chunk = chunks[a.chunk_id]
        doc = documents[chunk.document_id]
        owner = entities[doc.entity_id]
        subject = attributed_subject(a, owner, entities)
        rows.append(
            {
                "annotation_id": a.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "document_type": doc.document_type,
                "source_class": doc.source_class,
                "document_owner": owner.id,
                "chunk_id": a.chunk_id,
                "need_id": a.information_need_id,
                "dimension": a.dimension,
                "attributed_subject": subject or "",
                "evidence_scope": a.evidence_scope,
                "evidence_polarity": a.evidence_polarity,
                "evidence_type": a.evidence_type,
                "base": annotation_base(a),
                "evidence_strength": a.evidence_strength,
                "relevance": a.relevance,
                "product_label": a.product_label or "",
                "product_label_unavailable_chunk": "yes" if chunk.metadata.get("product_label_unavailable") else "",
                "evidence_text": a.evidence_text,
                "condition_text": a.condition_text or "",
                "first_annotation_basis": a.annotation_basis or "",
                "first_annotation_rationale": a.rationale,
                "d23_review": "mandatory" if a.id in selection.mandatory else ("random" if a.id in selection.random_other else "not selected"),
                "in_calibration_set": "yes" if a.chunk_id in selection.double_chunks else "",
            }
        )
    return rows


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=DELIMITER, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def case_ids(chosen: list[str]) -> dict[str, str]:
    """Anonymous chunk reference per chunk: numbered by a hash order that carries no information about the dataset ids."""
    ordered = sorted(chosen, key=lambda c: _h(CALIBRATION_SEED, "ref", c))
    return {c: f"CHK_{i:02d}" for i, c in enumerate(ordered, start=1)}


def write_package(dataset_dir: Path, out_dir: Path = DEFAULT_OUT_DIR) -> dict:
    """Write the owner package (A calibration set, B blind second pass, C first-pass reference, D private mapping, README).

    It never edits a first-pass annotation, never writes a second annotation and never adjudicates. The blind sheet carries no
    first-pass label, no grade, no D, no S and no adjudication.
    """
    dataset = load_dataset(Settings(data_dir=dataset_dir))
    ledger = merged_ledger_chunks(out_dir)
    selection = select_review(dataset, ledger)
    chosen = list(selection.double_chunks)
    _, coverage = select_calibration(dataset, ledger)
    first = _first_pass_rows(dataset, selection)
    needs = {n.id: n for n in dataset.information_needs}
    need_ids = sorted(needs)
    chunks = {c.id: c for c in dataset.chunks}
    documents = {d.id: d for d in dataset.documents}
    entities = {e.id: e for e in dataset.entities}
    refs = case_ids(chosen)
    order = sorted(chosen, key=lambda c: refs[c])
    shares = double_sample_shares(dataset, selection)

    # --- A: the calibration set (real chunks, full provenance, no first-pass information)
    a_rows = []
    for cid in sorted(chosen):
        c = chunks[cid]
        d = documents[c.document_id]
        a_rows.append(
            {"chunk_id": cid, "document_id": d.id, "document_title": d.title, "document_type": d.document_type, "source_class": d.source_class,
             "document_owner": d.entity_id, "document_owner_role": entities[d.entity_id].role, "url": d.url or "", "final_url": d.final_url or "",
             "retrieved_at": d.retrieved_at or "", "published_at": d.published_at or "", "content_sha256": d.content_sha256 or "",
             "chunk_position": c.metadata.get("position", ""), "chunk_sha256": hashlib.sha256(c.text.encode("utf-8")).hexdigest(), "text": c.text}
        )
    _write_csv(out_dir / FOLDER_A / "calibration_chunks.csv", list(a_rows[0].keys()), a_rows)
    record = {
        "dataset": f"{dataset.manifest.dataset_id}@{dataset.manifest.version}", "dataset_state": "PILOT — NOT FROZEN",
        "date": "2026-10-06", "seed": CALIBRATION_SEED, "algorithm": CALIBRATION_ALGORITHM,
        "universe": f"all {len(dataset.chunks)} real chunks of the pilot dataset (WEB_001, WEB_005, WEB_008, sector sources and external sources)",
        "size": len(chosen), "size_rule": "ceil(20 % of the chunks): the pre-registered share of the double-annotation sample (AGREEMENT_PROTOCOL 1)",
        "pairs": len(chosen) * len(need_ids), "judged_pairs": len(dataset.chunks) * len(need_ids),
        "inclusion_criteria": [
            "real pilot chunks only; no text is created or edited",
            "every chunk flagged product_label_unavailable is included first",
            "then greedily the chunk that adds the most uncovered features: polarity, scope, type, need, (need, dimension), stratum (x2: each pilot bank, sector, external), "
            "potentially ambiguous (x2: chunk with a merged key, chunk with a lint flag, chunk with a low-strength annotation)",
            "ties broken by sha256(seed | chunk id)",
        ],
        "chunk_ids": sorted(chosen),
        "shares": {"chunks": round(shares["chunks"], 4), "reviewed_annotations": round(shares["reviewed_annotations"], 4)},
        "coverage": coverage,
        "source_hashes": {p: _file_sha(dataset_dir / p) for p in ("chunks/chunks.jsonl", "documents/documents.jsonl", "evidence_annotations/evidence_annotations.jsonl")},
        "supersedes": "selection v1 (stratified by document, seed ...|D-23|v1), never used: no second pass existed when it was replaced",
    }
    (out_dir / FOLDER_A / "calibration_set.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8", newline=chr(10))

    # --- B: the blind second-pass sheet (anonymous case ids; no first-pass information of any kind)
    blind = []
    mapping = []
    for cid in order:
        c = chunks[cid]
        d = documents[c.document_id]
        owner = entities[d.entity_id]
        for n, need_id in enumerate(need_ids, start=1):
            case = f"{refs[cid]}-N{n}"
            subject_rule = (f"document owner is the bank {owner.id}: leave subject_entity_id empty" if owner.role == "subject"
                            else "document owner is a source: for scope property/product/brand write the bank the statement is about (WEB_xxx); empty for sector/format/locality")
            blind.append(
                {"case_id": case, "chunk_ref": refs[cid], "need_id": need_id, "status": "", "dimension": "", "evidence_type": "", "evidence_scope": "",
                 "evidence_polarity": "", "evidence_strength": "", "relevance": "", "subject_entity_id": "", "product_label": "", "evidence_text": "",
                 "condition_text": "", "notes": "",
                 "_need": f"{need_id} {needs[need_id].name}: {needs[need_id].description}",
                 "_allowed_dimensions": " | ".join(dataset.manifest.dimensions_by_need[need_id]),
                 "_document_context": f"{d.title} | {d.document_type} | {d.source_class} | retrieved {d.retrieved_at} | owner {owner.id} ({owner.public_name or owner.name}, {owner.role})",
                 "_subject_rule": subject_rule,
                 "_chunk_text": c.text}
            )
            mapping.append({"case_id": case, "chunk_ref": refs[cid], "chunk_id": cid, "need_id": need_id})
    _write_csv(out_dir / FOLDER_B / "second_pass_BLIND.csv", SECOND_PASS_COLUMNS + ["_need", "_allowed_dimensions", "_document_context", "_subject_rule", "_chunk_text"], blind)
    (out_dir / FOLDER_B / "INSTRUCTIONS_SECOND_ANNOTATION.md").write_text(_instructions(len(chosen), len(blind), need_ids), encoding="utf-8", newline=chr(10))

    # --- D: the private mapping
    _write_csv(out_dir / FOLDER_D / "case_mapping.csv", ["case_id", "chunk_ref", "chunk_id", "need_id"], mapping)

    # --- C: the first-pass reference (kept apart; not to be opened before the second pass is finished)
    _write_csv(out_dir / FOLDER_C / "first_pass_annotations.csv", list(first[0].keys()), first)
    review_sheet = [
        {**{k: r[k] for k in ("annotation_id", "chunk_id", "need_id", "dimension", "evidence_type", "evidence_polarity", "evidence_scope",
                              "evidence_strength", "relevance", "product_label", "evidence_text", "condition_text", "d23_review")},
         "owner_decision": "", "owner_notes": ""}
        for r in first if r["d23_review"] != "not selected"
    ]
    _write_csv(out_dir / FOLDER_C / "d23_review_sheet.csv", list(review_sheet[0].keys()), review_sheet)
    (out_dir / FOLDER_C / "selection_by_chunk.json").write_text(
        json.dumps({"seed_d23_random_review": SELECTION_SEED, "mandatory_review": list(selection.mandatory), "random_review": list(selection.random_other),
                    "calibration_chunk_features": _chunk_features_for_report(dataset, chosen, ledger)}, ensure_ascii=False, indent=2) + chr(10),
        encoding="utf-8", newline=chr(10))

    counts = {
        "annotations": len(first), "mandatory": len(selection.mandatory), "random": len(selection.random_other), "calibration_chunks": len(chosen),
        "chunks": len(dataset.chunks), "blind_rows": len(blind), "judged_pairs": len(dataset.chunks) * len(need_ids),
        "calibration_pairs": len(chosen) * len(need_ids), "share_chunks": round(shares["chunks"], 4),
        "share_reviewed_annotations": round(shares["reviewed_annotations"], 4),
    }
    (out_dir / "README_OWNER_REVIEW.md").write_text(_readme(counts, record), encoding="utf-8", newline=chr(10))
    return counts


BLIND_V1 = "second_pass_BLIND.csv"
BLIND_V2 = "second_pass_BLIND_v2.csv"
CONTEXT_COLUMN = "_need_context_es"


def write_blind_v2(dataset_dir: Path, out_dir: Path = DEFAULT_OUT_DIR) -> dict:
    """Create the v2 blind sheet: v1 plus ONE column, the canonical Spanish ``context`` of each need, copied literally from
    ``information_needs.jsonl``. v1 is never modified or overwritten and v2 is never overwritten. Nothing of the first pass is
    read or written; the queries are not added. Returns the traceability record (also written to ``TRACE_v1_to_v2.md``)."""
    folder = out_dir / FOLDER_B
    v1, v2 = folder / BLIND_V1, folder / BLIND_V2
    if v2.exists():
        raise FileExistsError(f"{v2.name} already exists: a published blind sheet is never overwritten")
    needs_path = dataset_dir / "information_needs" / "information_needs.jsonl"
    context = {rec["id"]: rec["context"] for rec in (json.loads(line) for line in needs_path.read_text(encoding="utf-8").splitlines() if line.strip())}
    with v1.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=DELIMITER)
        fields = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    if CONTEXT_COLUMN in fields:
        raise ValueError("v1 already has the context column")
    new_fields = fields[: fields.index("_need") + 1] + [CONTEXT_COLUMN] + fields[fields.index("_need") + 1 :]
    out_rows = [{**{k: r[k] for k in fields[: fields.index("_need") + 1]}, CONTEXT_COLUMN: context[r["need_id"]], **{k: r[k] for k in fields[fields.index("_need") + 1 :]}} for r in rows]
    _write_csv(v2, new_fields, out_rows)
    trace = {
        "v1": {"file": BLIND_V1, "sha256": _file_sha(v1), "rows": len(rows), "columns": fields},
        "v2": {"file": BLIND_V2, "sha256": _file_sha(v2), "rows": len(out_rows), "columns": new_fields},
        "added_columns": [CONTEXT_COLUMN], "rows_affected": len(out_rows),
        "context_source": {"file": "data/financial_services/v0.4.0/information_needs/information_needs.jsonl", "field": "context",
                           "sha256": _file_sha(needs_path), "literal": True, "needs": sorted(context)},
        "not_added": ["queries Q_101-Q_115", "any first-pass value (no first-pass file or column was read or written)"],
        "date": "2026-10-06",
        "reason": "Owner decision of 2026-10-06 (option A of LANGUAGE_AUDIT_2026-10-06.md): show the canonical Spanish context of each need.",
    }
    (folder / "TRACE_v1_to_v2.json").write_text(json.dumps(trace, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8", newline=chr(10))
    return trace


def _instructions(chunks: int, rows: int, need_ids: list[str]) -> str:
    return chr(10).join(
        [
            "# Second annotation — exact instructions",
            "",
            f"You are the second annotator. The sheet `B_blind_second_pass/second_pass_BLIND_v2.csv` (the only sheet to fill; `second_pass_BLIND.csv` is v1, kept intact for traceability, do not use it) has {rows} rows: {chunks} real chunks x {len(need_ids)} information needs. It shows no first-pass label, no grade, no D, no S and no earlier adjudication. **Do not open folder `C_first_pass_reference_DO_NOT_OPEN_UNTIL_SECOND_PASS` until you have finished.**",
            "",
            "## Procedure",
            "",
            "1. Read the chunk (`_chunk_text`) with its document context (`_document_context`) and the need (`_need`). Judge **only what the text states**, not what is true; the absence of text is never evidence of absence.",
            "2. For each row, decide whether the chunk states anything on the need. If it states **nothing relevant**: leave all annotation columns empty and write `done` in `status`.",
            "3. If it does: fill one row **per judgment**. A judgment is one (need, `dimension`, subject, product) key; judge each key once. If a chunk needs several judgments for the same need, copy the row (keep `case_id`) and fill each copy; write `done` in `status` on every copy.",
            "4. A row with `status` other than `done` is treated as not yet annotated, and the comparison refuses to run while any (chunk, need) case lacks a `done` row.",
            "",
            "## Columns (use these exact words)",
            "",
            "| column | values / rule |",
            "|---|---|",
            "| `dimension` | one of `_allowed_dimensions` of the row's need |",
            "| `evidence_type` | `evidence` (specific, checkable fact, term or requirement; a bare «sin comisiones» is evidence with low strength) / `claim` (promotional or unverifiable) / `inference` (needs reasoning beyond the text) / `noise` (on-topic words that do not help the need; the only type that may have relevance `none`) |",
            "| `evidence_scope` | `property` (the bank itself) / `product` (one specific named product; then `product_label` is required) / `brand` (a group or brand in general) / `format` (a category of provider) / `sector` (the market or its regulation) / `locality` |",
            "| `evidence_polarity` | `exists` (unconditional presence; no condition text) / `absent` (explicitly not offered or not required) / `typical` (a generalisation about a brand, format or sector; never with property or product) / `conditional` (presence only under stated conditions; `condition_text` required). A time limit («hasta el DD/MM/AAAA») is a condition |",
            "| `evidence_strength` | explicitness of the text only: `high` explicit, specific and complete / `medium` explicit but partial / `low` vague, hedged or indirect |",
            "| `relevance` | topical on-pointness to the (need, dimension), independent of polarity and of whether it is favourable: `high` / `medium` / `low` / `none` (only for `noise`) |",
            "| `subject_entity_id` | see `_subject_rule` of the row; sector, format and locality never carry a subject; a comparison naming several banks gives one judgment per bank |",
            "| `product_label` | required iff scope is `product`: the product name as the source writes it. If the source does not name the product, do not guess: do not use scope `product`, write `product_label_unavailable` in `notes`, and annotate at `property` only if the statement is really about the bank |",
            "| `evidence_text` | exact, verbatim substring of the chunk (do not edit, complete or paraphrase) |",
            "| `condition_text` | exact substring of the chunk stating the condition; required for `conditional`, forbidden for `exists` |",
            "| `notes` | your rationale (quote the decisive words); optional but recommended |",
            "",
            "## Operational clarifications (2026-10-08; they add no rule to the specification — see `docs/financial_services/ANNOTATION_OPERATIONAL_CLARIFICATIONS_2026-10-08.md`)",
            "",
            "- **`_need` and `_need_context_es`.** `_need` is the canonical name and description of the Information Need (in English, as defined in the dataset and the specification). `_need_context_es` is the canonical operational context of that need, in Spanish. It is **not** a query, **not** corpus text, **not** evidence and **not** an extra instruction, and it does not replace `_need`. Relevance is judged against the same need and dimension defined by the protocol.",
            "- **One judgment per key.** There is at most one annotation per key (chunk, need, `dimension`, `subject_entity_id`, `product_label`). A later row never replaces an earlier one: a duplicated key makes the sheet invalid.",
            "- **`evidence_text` when a chunk has several statements for the same key.** It is a literal substring of the chunk: the minimal fragment that justifies the annotation. Several statements may be included only if they form one continuous piece of evidence needed for the same annotation. Never concatenate separate fragments and never build evidence from non-contiguous parts. If the statements differ in polarity, condition, strength or in being claim / inference / noise, and that materially changes the annotation, do not merge them arbitrarily: separate statements that differ in dimension, subject or product are separate keys; if they truly share a key, annotate one, and write the doubt and the other statement in `notes`.",
            "- **`condition_text`.** `conditional`: required, a literal substring of the chunk. `exists`: forbidden. `absent` and `typical`: optional (if given, a literal substring). `typical` never with scope `property` or `product`. For `claim`, `inference` and `noise` the rule of their `evidence_polarity` applies (there is no other rule). `product_label` only with scope `product`; `relevance` `none` only with `noise`.",
            "- **`product_label_unavailable`.** It is metadata of the chunk (the source states something about a specific product without naming it reproducibly); it is **not** an annotation and **not** an inferred `product_label`. It does not change `relevance`, `dimension` or `evidence_type`, and it never turns into a support annotation. If you meet this situation, leave `product_label` empty, do not use scope `product`, and write the exact token `product_label_unavailable` in `notes` of the row (the sheet cannot carry chunk metadata). This is unrelated to the metric reason code with a similar name in the Controlled Retrieval specification.",
            "",
            "## Rules",
            "",
            "- The grade `g`, `D` and `S` are derived by the system; **never write them**.",
            "- Apply `docs/financial_services/ANNOTATION_GUIDELINES_v0.4.0.md` (sections 1 to 5 and the criteria of section 8). Do not look at any retrieval result.",
            "- Do not change the guidelines to improve agreement; a doubt about a guideline goes in `notes`.",
            "",
            "## Returning it",
            "",
            "Save the CSV (UTF-8, `;` as delimiter). The flow has three separate steps:",
            "",
            "1. **A — structural validation (you may run it at any time; it computes nothing about agreement and writes no file):**",
            "",
            "```bash",
            "python -m data.fs_review validate-second-pass path/to/second_pass_BLIND_v2.csv",
            "```",
            "",
            "2. **B — comparison between annotators** and 3. **C — kappa**: they are done only after the owner has explicitly authorised them, once the second pass has been validated. The `compare` command refuses to run without the owner's explicit `--owner-authorized-kappa` flag. Do not run it yourself.",
        ]
    ) + chr(10)


def _readme(c: dict, record: dict) -> str:
    missing = [k for k, v in {**record["coverage"]["categories"], **record["coverage"]["dimensions"]}.items() if v["status"] == "NOT AVAILABLE IN PILOT"]
    unreached = [k for k, v in {**record["coverage"]["categories"], **record["coverage"]["dimensions"]}.items() if v["status"] == "available but not reached"]
    return chr(10).join(
        [
            "# Financial Services pilot — owner package (D-23, second annotation)",
            "",
            f"**D-23 status: {STATUS}.** κ = **NOT CALCULATED** (no second annotation exists). The sheet to fill is `{FOLDER_B}/{BLIND_V2}` (blind sheet v2: v1 plus the canonical Spanish `context` of each need; `{BLIND_V1}` is v1, superseded and kept only as provenance, see `TRACE_v1_to_v2.json`). Nothing here was reviewed, second-annotated or adjudicated by a person; the first pass is `llm_drafted`. Dataset: `PILOT — NOT FROZEN`.",
            "",
            f"Calibration set: {c['calibration_chunks']} real pilot chunks ({c['share_chunks']:.1%} of {c['chunks']}) = {c['calibration_pairs']} (chunk, need) pairs ({c['calibration_pairs'] / c['judged_pairs']:.1%} of {c['judged_pairs']}); they hold {c['share_reviewed_annotations']:.1%} of the reviewed first-pass annotations. Selection: seed `{record['seed']}`, algorithm `{record['algorithm']}`.",
            "",
            "## Folders",
            "",
            "| folder | content | when |",
            "|---|---|---|",
            f"| `{FOLDER_A}/` | the selected chunks with full provenance, and the selection record (seed, algorithm, universe, criteria, ids, date, dataset hashes, coverage) | read freely |",
            f"| `{FOLDER_B}/` | `{BLIND_V2}` (anonymous case ids; no first-pass label, grade, D, S or adjudication; includes the canonical Spanish need context), `{BLIND_V1}` (v1, superseded), `TRACE_v1_to_v2.json` and `INSTRUCTIONS_SECOND_ANNOTATION.md` | **do this first** |",
            f"| `{FOLDER_C}/` | the first pass, the D-23 review sheet ({c['mandatory']} mandatory + {c['random']} random annotations), the merge ledger and the per-chunk coverage | **only after the second pass is finished** |",
            f"| `{FOLDER_D}/` | `case_mapping.csv`: anonymous case id → chunk id, used by the comparison command | private / auxiliary |",
            "",
            "## Coverage of the calibration set",
            "",
            "Categories that do not exist in the pilot are `NOT AVAILABLE IN PILOT` (not invented): " + (", ".join(missing) if missing else "none") + ".",
            "Available but not reached with this size: " + (", ".join(unreached) if unreached else "none") + ".",
            "",
            "## After the second pass",
            "",
            "Step A, structural validation (allowed at any time; computes nothing about agreement, writes no file): `python -m data.fs_review validate-second-pass <csv>`. Steps B (comparison between annotators, adjudication sheet) and C (kappa: linear weighted Cohen's kappa of the derived grade over the (chunk, need) pairs, Cohen's kappa for type, scope and polarity, threshold ≥ 0.70 each; `AGREEMENT_PROTOCOL_v0.4.0.md`) run with `python -m data.fs_review compare <csv> --owner-authorized-kappa` and are refused without that flag: they need the owner's explicit authorisation after the second pass is validated. The command refuses an incomplete second pass, never changes an annotation and never decides a disagreement. If a kappa is below 0.70 it is reported as such and expansion stays stopped. The state becomes `READY FOR ADJUDICATION` only once a second annotation exists and has been compared. Operational clarifications: `docs/financial_services/ANNOTATION_OPERATIONAL_CLARIFICATIONS_2026-10-08.md`.",
            "",
        ]
    ) + chr(10)


# ----------------------------------------------------------------------------------------------- comparison
def read_second_pass(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(r) for r in csv.DictReader(handle, delimiter=DELIMITER)]


def read_case_mapping(path: Path) -> dict[str, dict]:
    """The private mapping ``case_id -> {chunk_id, need_id}`` (folder D)."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {r["case_id"]: {"chunk_id": r["chunk_id"], "need_id": r["need_id"]} for r in csv.DictReader(handle, delimiter=DELIMITER)}


def apply_case_mapping(rows: list[dict], mapping: dict[str, dict]) -> list[dict]:
    """Attach ``chunk_id`` to each returned row from its anonymous ``case_id``; an unknown case or a changed need is an error."""
    out = []
    for n, row in enumerate(rows, start=2):
        case = (row.get("case_id") or "").strip()
        if case not in mapping:
            raise IncompleteSecondPass(f"row {n}: unknown case_id {case!r}")
        if (row.get("need_id") or "").strip() != mapping[case]["need_id"]:
            raise IncompleteSecondPass(f"row {n}: need_id does not match case {case}")
        out.append({**row, "chunk_id": mapping[case]["chunk_id"]})
    return out


def _norm(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


#: Annotation-level rules of the dataset that also bind the second pass (the same rules, not new ones): the rule names under which
#: ``fs_issues`` / ``validate_dataset`` report them.
_ANNOTATION_RULES_FS = {"fs_condition_text", "fs_duplicate_annotation"}
_ANNOTATION_RULES_CORE = {
    "invalid_scope_polarity_combination", "subject_attribution", "product_label", "relevance_polarity_conflation",
    "evidence_not_traceable", "invalid_evidence_dimension",
}


def second_pass_rule_issues(dataset: Dataset, annotations: list[EvidenceAnnotation], row_of: dict[str, int]) -> list[str]:
    """The existing annotation rules applied to the second pass, by reusing the dataset validators on a copy of the dataset whose
    annotations are the second pass (nothing is stored and the first pass is not read):

    * one judgment per key (chunk, need, dimension, attributed subject, normalised product label) -- a later row never
      overwrites an earlier one;
    * ``conditional`` needs a ``condition_text`` that is a substring of the chunk, ``exists`` must not carry one (D-8, H-6);
    * ``typical`` never with ``property`` / ``product``; ``product_label`` iff scope ``product`` (12.2); ``relevance = none``
      only for ``noise`` (D-24); subject attribution (10.3); ``evidence_text`` a substring of the chunk; observable dimension.
    """
    if not annotations:
        return []
    copy = replace(dataset, evidence_annotations=list(annotations))
    found: list[tuple[str, str]] = []
    found += [(rule, msg) for rule, msg in fs_issues(copy, copy.manifest, completeness=False) if rule in _ANNOTATION_RULES_FS]
    found += [(i.rule, i.message) for i in validate_dataset(copy, copy.manifest) if i.rule in _ANNOTATION_RULES_CORE]
    found += [("relevance_polarity_conflation", f"EvidenceAnnotation {a} has relevance='none' but is not 'noise'.") for a in find_legacy_relevance_anomalies(copy)]
    out: list[str] = []
    for rule, message in found:
        for annotation_id, row in row_of.items():
            message = message.replace(annotation_id, f"row {row}")
        text = f"[{rule}] {message}"
        if text not in out:
            out.append(text)
    return out


def build_second_annotations(
    dataset: Dataset, rows: list[dict], double_chunks: set[str], *, require_complete: bool = True
) -> tuple[list[EvidenceAnnotation], set[tuple[str, str]]]:
    """Validate a returned second pass and turn its annotated rows into ``EvidenceAnnotation`` objects.

    Returns the annotations and the set of (chunk, need) pairs the person marked ``done``. Raises ``IncompleteSecondPass`` if a
    row is invalid or breaks an annotation rule (``second_pass_rule_issues``) and, unless ``require_complete`` is False, if a pair
    of the sample is not marked ``done``. It reads no first-pass annotation and computes no grade and no agreement.
    """
    chunks = {c.id: c for c in dataset.chunks}
    need_ids = {n.id for n in dataset.information_needs}
    expected = {(c, n) for c in double_chunks for n in need_ids}
    done: set[tuple[str, str]] = set()
    problems: list[str] = []
    out: list[EvidenceAnnotation] = []
    row_of: dict[str, int] = {}
    for n, row in enumerate(rows, start=2):
        pair = (row.get("chunk_id", "").strip(), row.get("need_id", "").strip())
        if pair not in expected:
            problems.append(f"row {n}: ({pair[0]}, {pair[1]}) is not part of the second-pass sample")
            continue
        if (row.get("status") or "").strip().lower() != "done":
            if any(_norm(row.get(k)) for k in ("evidence_type", "evidence_text", "dimension")):
                problems.append(f"row {n}: the row has annotation values but its status is not 'done'")
            continue
        done.add(pair)
        if not _norm(row.get("evidence_type")):
            continue  # a pair judged to hold nothing relevant
        values = {k: (_norm(row.get(k)) or "") .lower() for k in CODES}
        bad = [k for k, v in values.items() if v not in CODES[k]]
        if bad:
            problems.append(f"row {n}: invalid value in {bad}")
            continue
        text = chunks[pair[0]].text
        if (_norm(row.get("dimension")) or "") not in dataset.manifest.dimensions_by_need.get(pair[1], []):
            problems.append(f"row {n}: dimension {row.get('dimension')!r} is not an observable dimension of {pair[1]}")
            continue
        evidence, condition = _norm(row.get("evidence_text")), _norm(row.get("condition_text"))
        if not evidence or evidence not in text or (condition is not None and condition not in text):
            problems.append(f"row {n}: evidence_text / condition_text must be exact substrings of {pair[0]}")
            continue
        try:
            annotation = EvidenceAnnotation(
                id=f"SECOND_{len(out) + 1:03d}", chunk_id=pair[0], information_need_id=pair[1],
                dimension=_norm(row.get("dimension")) or "", annotation_basis="human",
                evidence_text=evidence, condition_text=condition, rationale=_norm(row.get("notes")) or "second pass",
                subject_entity_id=_norm(row.get("subject_entity_id")), product_label=_norm(row.get("product_label")),
                **{k: v for k, v in values.items()},
            )
        except ValueError as exc:
            problems.append(f"row {n}: {exc}")
            continue
        row_of[annotation.id] = n
        out.append(annotation)
    problems += second_pass_rule_issues(dataset, out, row_of)
    missing = sorted(expected - done)
    if missing and require_complete:
        problems.append(f"{len(missing)} (chunk, need) pair(s) of the sample are not marked done, e.g. {missing[:5]}")
    if problems:
        raise IncompleteSecondPass(chr(10).join(problems))
    return out, done


def check_second_pass_schema(rows: list[dict], mapping: dict[str, dict]) -> list[str]:
    """Header and case coverage of a returned sheet: the expected columns are present, every case of the mapping appears at least
    once, and no row carries an unknown ``case_id``."""
    problems: list[str] = []
    if not rows:
        return ["the sheet has no rows"]
    missing_columns = [c for c in SECOND_PASS_COLUMNS if c not in rows[0]]
    if missing_columns:
        problems.append(f"missing column(s): {missing_columns}")
    cases = {(r.get("case_id") or "").strip() for r in rows}
    unknown = sorted(c for c in cases if c not in mapping)
    absent = sorted(set(mapping) - cases)
    if unknown:
        problems.append(f"unknown case_id(s): {unknown[:5]}")
    if absent:
        problems.append(f"case(s) of the sample missing from the sheet: {absent[:5]} ({len(absent)} in total)")
    return problems


def validate_second_pass(dataset: Dataset, rows: list[dict], mapping: dict[str, dict], double_chunks: set[str]) -> dict:
    """Structural validation of a (possibly partial) second pass -- and nothing more. It checks the schema, the enums, the
    substrings and the annotation rules; it never computes a grade, an agreement or a kappa, never reads the first pass and
    never writes a file. Status: ``NOT STARTED`` / ``INCOMPLETE`` / ``INVALID`` / ``STRUCTURALLY VALID`` (a validity statement, not
    an agreement result)."""
    problems = check_second_pass_schema(rows, mapping)
    cases_total = len(mapping)
    cases_done = 0
    annotated = 0
    if not problems:
        try:
            mapped = apply_case_mapping(rows, mapping)
            annotations, done = build_second_annotations(dataset, mapped, double_chunks, require_complete=False)
            cases_done, annotated = len(done), len(annotations)
        except IncompleteSecondPass as exc:
            problems += str(exc).splitlines()
            cases_done = len({(r.get("case_id") or "").strip() for r in rows if (r.get("status") or "").strip().lower() == "done"})
    if problems:
        status = "INVALID"
    elif cases_done == 0:
        status = "NOT STARTED"
    elif cases_done < cases_total:
        status = "INCOMPLETE"
    else:
        status = "STRUCTURALLY VALID"
    return {"status": status, "cases_total": cases_total, "cases_done": cases_done, "annotated_rows": annotated, "problems": problems,
            "kappa": "NOT CALCULATED"}


def _grade(annotations: list[EvidenceAnnotation], stale_chunks: set[str], chunk: str, need: str) -> int:
    if chunk in stale_chunks:
        return 0
    return max((annotation_base(a) for a in annotations if a.chunk_id == chunk and a.information_need_id == need), default=0)


def _key(dataset: Dataset, a: EvidenceAnnotation) -> tuple:
    chunks = {c.id: c for c in dataset.chunks}
    documents = {d.id: d for d in dataset.documents}
    entities = {e.id: e for e in dataset.entities}
    owner = entities[documents[chunks[a.chunk_id].document_id].entity_id]
    try:
        subject = attributed_subject(a, owner, entities)
    except SubjectAttributionError as exc:
        raise IncompleteSecondPass(f"{a.id}: {exc}") from exc
    label = normalise_product_label(a.product_label) if a.product_label else None
    return (a.chunk_id, a.information_need_id, a.dimension, subject, label)


@dataclass
class Comparison:
    pairs: int
    judged_pairs_total: int
    weights: str
    weighted_kappa_grade: float | None
    cohen_kappa: dict[str, float | None]
    agreement_rate_grade: float
    matrix: list[list[int]]
    disagreements: list[dict] = field(default_factory=list)
    status: str = ""
    threshold: float = 0.70

    def as_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("pairs", "judged_pairs_total", "weights", "weighted_kappa_grade", "cohen_kappa",
                                               "agreement_rate_grade", "matrix", "disagreements", "status", "threshold")}


def compare_passes(dataset: Dataset, second_rows: list[dict], double_chunks: set[str]) -> tuple[Comparison, list[EvidenceAnnotation]]:
    second, _ = build_second_annotations(dataset, second_rows, double_chunks)
    first = [a for a in dataset.evidence_annotations if a.chunk_id in double_chunks]
    stale = {c.id for c in dataset.chunks for d in dataset.documents if d.id == c.document_id and d.document_status == "superseded"}
    need_ids = sorted(n.id for n in dataset.information_needs)
    pairs = [(c, n) for c in sorted(double_chunks) for n in need_ids]
    g1 = [_grade(first, stale, c, n) for c, n in pairs]
    g2 = [_grade(second, stale, c, n) for c, n in pairs]
    matrix = [[sum(1 for x, y in zip(g1, g2) if x == i and y == j) for j in GRADES] for i in GRADES]
    k1 = {_key(dataset, a): a for a in first}
    k2 = {_key(dataset, a): a for a in second}
    union = sorted(set(k1) | set(k2), key=str)
    cohen: dict[str, float | None] = {}
    for fieldname in ("evidence_type", "evidence_scope", "evidence_polarity"):
        la = [getattr(k1[k], fieldname) if k in k1 else NONE for k in union]
        lb = [getattr(k2[k], fieldname) if k in k2 else NONE for k in union]
        cohen[fieldname] = cohens_kappa(la, lb) if union else None
    kw = weighted_kappa(g1, g2, GRADES, weights="linear")
    dis: list[dict] = []
    for (c, n), x, y in zip(pairs, g1, g2):
        if x != y:
            dis.append({"kind": "grade", "chunk_id": c, "need_id": n, "dimension": "", "first": x, "second": y})
    for k in union:
        if k in k1 and k not in k2:
            dis.append({"kind": "key_only_in_first", "chunk_id": k[0], "need_id": k[1], "dimension": k[2], "first": k1[k].id, "second": ""})
        elif k in k2 and k not in k1:
            dis.append({"kind": "key_only_in_second", "chunk_id": k[0], "need_id": k[1], "dimension": k[2], "first": "", "second": k2[k].id})
        else:
            for fieldname in ("evidence_type", "evidence_scope", "evidence_polarity"):
                if getattr(k1[k], fieldname) != getattr(k2[k], fieldname):
                    dis.append({"kind": f"field:{fieldname}", "chunk_id": k[0], "need_id": k[1], "dimension": k[2],
                                "first": f"{k1[k].id}={getattr(k1[k], fieldname)}", "second": f"{k2[k].id}={getattr(k2[k], fieldname)}"})
    bound = LOCKED_ACCEPTANCE_THRESHOLDS["min_cohen_kappa"]
    values = {**cohen, "grade": kw}
    if any(v is None for v in values.values()):
        status = "UNDEFINED KAPPA (not a pass): " + ", ".join(k for k, v in values.items() if v is None)
    elif any(v < bound for v in values.values()):
        status = "BELOW THRESHOLD: " + ", ".join(f"{k}={v:.3f}" for k, v in values.items() if v < bound) + " — report, adjudicate, assess guideline revision, no expansion"
    else:
        status = "AT OR ABOVE THRESHOLD for all four coefficients"
    comparison = Comparison(
        pairs=len(pairs), judged_pairs_total=len(dataset.chunks) * len(need_ids), weights="linear", weighted_kappa_grade=kw,
        cohen_kappa=cohen, agreement_rate_grade=agreement_rate(g1, g2), matrix=matrix, disagreements=dis, status=status,
    )
    return comparison, second


def write_adjudication_sheet(path: Path, comparison: Comparison) -> None:
    rows = [{**d, "owner_decision": "", "owner_notes": ""} for d in comparison.disagreements]
    fields = ["kind", "chunk_id", "need_id", "dimension", "first", "second", "owner_decision", "owner_notes"]
    _write_csv(path, fields, rows)


# ----------------------------------------------------------------------------------------------- pilot statistics (phase F)
def pilot_statistics(dataset: Dataset) -> dict:
    """The only calculations the pilot authorises (O-4, phase F): grade distribution, annotation distributions, coverage per
    subject and need, evidence dimensions, conditional evidence, product coverage and source classes. Pure functions of the
    stored records; no retrieval, no metric, no model."""
    from data.derivation import DerivedRelevance

    derived = DerivedRelevance(dataset)
    needs = sorted(n.id for n in dataset.information_needs)
    chunks = {c.id: c for c in dataset.chunks}
    documents = {d.id: d for d in dataset.documents}
    entities = {e.id: e for e in dataset.entities}
    from data.fs_seed import PILOT_ENTITY_IDS

    pilot = sorted(PILOT_ENTITY_IDS)
    annotations = dataset.evidence_annotations
    grades = Counter(derived.chunk_grade(c.id, n) for c in dataset.chunks for n in needs)
    per_need_grades = {n: dict(sorted(Counter(derived.chunk_grade(c.id, n) for c in dataset.chunks).items())) for n in needs}
    subjects = Counter()
    for a in annotations:
        owner = entities[documents[chunks[a.chunk_id].document_id].entity_id]
        subjects[attributed_subject(a, owner, entities) or "(no subject: sector/format/locality)"] += 1
    coverage = {}
    for e in pilot:
        coverage[e] = {
            n: {
                "S": derived.entity_support(e, n),
                "annotations": sum(1 for a in annotations if a.information_need_id == n and _subject_of(a, chunks, documents, entities) == e),
                "dimensions": sorted({a.dimension for a in annotations if a.information_need_id == n and _subject_of(a, chunks, documents, entities) == e and annotation_base(a) >= 1}),
            }
            for n in needs
        }
    product = Counter((_subject_of(a, chunks, documents, entities), a.product_label) for a in annotations if a.evidence_scope == "product")
    return {
        "chunks": len(dataset.chunks), "annotations": len(annotations), "judged_pairs": len(dataset.chunks) * len(needs),
        "grade_distribution_chunk_need_pairs": dict(sorted(grades.items())),
        "grade_distribution_by_need": per_need_grades,
        "by_dimension": dict(sorted(Counter(f"{a.information_need_id}/{a.dimension}" for a in annotations).items())),
        "by_subject": dict(sorted(subjects.items())),
        "by_polarity": dict(Counter(a.evidence_polarity for a in annotations)),
        "by_scope": dict(Counter(a.evidence_scope for a in annotations)),
        "by_type": dict(Counter(a.evidence_type for a in annotations)),
        "by_strength": dict(Counter(a.evidence_strength for a in annotations)),
        "conditional_evidence_by_need": dict(sorted(Counter(a.information_need_id for a in annotations if a.evidence_polarity == "conditional").items())),
        "product_labels": {f"{s}/{label}": n for (s, label), n in sorted(product.items(), key=lambda kv: str(kv[0]))},
        "product_label_unavailable_chunks": sorted(c.id for c in dataset.chunks if c.metadata.get("product_label_unavailable")),
        "annotations_by_source_class": dict(Counter(documents[chunks[a.chunk_id].document_id].source_class for a in annotations)),
        "chunks_by_source_class": dict(Counter(documents[c.document_id].source_class for c in dataset.chunks)),
        "documents_by_type": dict(Counter(d.document_type for d in dataset.documents)),
        "coverage_per_subject_and_need": coverage,
        "annotation_basis": dict(Counter(a.annotation_basis for a in annotations)),
    }


def _subject_of(a: EvidenceAnnotation, chunks: dict, documents: dict, entities: dict) -> str | None:
    return attributed_subject(a, entities[documents[chunks[a.chunk_id].document_id].entity_id], entities)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(__file__).resolve().parents[2]
    dataset_dir = root / "data" / "financial_services" / "v0.4.0"
    out_dir = DEFAULT_OUT_DIR
    if not args or args[0] not in {"package", "compare", "stats", "validate-second-pass"}:
        print(__doc__)
        return 2
    if args[0] == "stats":
        stats = pilot_statistics(load_dataset(Settings(data_dir=dataset_dir)))
        (out_dir.parent / "pilot_statistics.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8", newline=chr(10))
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        return 0
    if args[0] == "package":
        print(json.dumps(write_package(dataset_dir, out_dir), indent=2))
        return 0
    if len(args) < 2:
        print("usage: python -m data.fs_review validate-second-pass <csv>  |  compare <csv> --owner-authorized-kappa")
        return 2
    dataset = load_dataset(Settings(data_dir=dataset_dir))
    record = json.loads((out_dir / FOLDER_A / "calibration_set.json").read_text(encoding="utf-8"))
    double = set(record["chunk_ids"])
    mapping = read_case_mapping(out_dir / FOLDER_D / "case_mapping.csv")
    sheet = read_second_pass(Path(args[1]))
    if args[0] == "validate-second-pass":
        # step A only: schema, enums, substrings and the annotation rules. No grade, no agreement, no kappa, no file written.
        report = validate_second_pass(dataset, sheet, mapping, double)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] in {"STRUCTURALLY VALID", "INCOMPLETE", "NOT STARTED"} else 1
    if "--owner-authorized-kappa" not in args:
        print("REFUSED: the comparison and kappa (steps B and C) need the owner's explicit authorisation, given after the second pass has "
              "been validated (step A: `validate-second-pass`). Re-run with --owner-authorized-kappa only when the owner has authorised it.")
        return 3
    try:
        rows = apply_case_mapping(sheet, mapping)
        comparison, _ = compare_passes(dataset, rows, double)
    except IncompleteSecondPass as exc:
        print("REFUSED: the second pass is incomplete or invalid:" + chr(10) + str(exc))
        return 1
    write_adjudication_sheet(out_dir / FOLDER_C / "adjudication_sheet.csv", comparison)
    (out_dir / FOLDER_C / "agreement_comparison.json").write_text(json.dumps(comparison.as_dict(), ensure_ascii=False, indent=2) + chr(10), encoding="utf-8", newline=chr(10))
    print(comparison.status)
    print(json.dumps({k: v for k, v in comparison.as_dict().items() if k != "disagreements"}, indent=2))
    print(f"{len(comparison.disagreements)} disagreement(s) written to adjudication_sheet.csv (decision columns empty)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
