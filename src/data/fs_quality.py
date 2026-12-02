"""Coverage report, quality report and experimental-criteria report of a Financial Services dataset
(IP-1, steps 2.9, 2.10; specification 21, 27.2).

**This is Ground Truth coverage.** Every number here is a pure function of the stored records and of
the derived relevance (``g``, ``D``, ``S``, ``absent_stated``, ``support_status``). **No retrieval is run**,
no metric of the Controlled Retrieval specification is computed, and nothing is added, filled or
"improved" because a figure is low: *gaps are reported, not filled* (specification 21). Absence is never
turned into a number: an undefined cell stays ``None`` or a named state.

The three reports are plain dictionaries (``json``-serialisable) plus a Markdown renderer, so a report can
be stored next to the dataset and compared byte for byte.

Vocabulary of "missing / unavailable" (kept apart, never merged):

* ``no_evidence``            -- the controlled corpus holds no affirmative statement for the pair and no failed
                                 capture explains it (``not_in_corpus`` with ``S = 0``);
* ``weak_support_only``      -- ``S = 1``: claims, inferences or low-strength evidence only (``not_in_corpus`` by 15);
* ``absent_stated``          -- a source explicitly states the product / requirement is not offered (S2);
* ``capture_failure``        -- a pre-registered slot that serves the need could not be captured (S3);
* ``slot_unresolved``        -- a mandatory slot has neither a document nor a CaptureAttempt (construction gap, H-2);
* ``product_label_unavailable`` -- chunk marked as stating something about a specific product whose label the source
                                 does not name reproducibly (``Chunk.metadata['product_label_unavailable']``); excluded
                                 from product-level cells, never guessed;
* ``no_product_cells``       -- a subject that has no product-scope annotation (the product-level stratum is empty).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from data.capture import unresolved_slots
from data.derivation import DerivationError, DerivedRelevance
from data.fs_rules import (
    _threshold,
    candidate_conflicts,
    external_composition,
    lint_report,
    required_slot_pairs,
    scope_subject_ids,
)
from data.loader import Dataset
from data.manifest import DatasetManifest
from data.models import CAPTURE_OUTCOMES_WITH_DOCUMENT
from data.validation import resolve_manifest, validate_dataset


def _subjects(dataset: Dataset, manifest: DatasetManifest) -> list[str]:
    """The subjects the report covers: the pilot entities for a pilot slice, every subject otherwise. The others
    are listed as ``out_of_scope_subjects`` in the coverage report, never silently counted as empty."""
    return scope_subject_ids(dataset, manifest)


def _derived(dataset: Dataset) -> DerivedRelevance | None:
    try:
        return DerivedRelevance(dataset)
    except DerivationError:
        return None


def _status(derived: DerivedRelevance, dataset: Dataset, manifest: DatasetManifest, entity: str, need: str) -> str:
    return derived.support_status(entity, need, dataset.capture_attempts, manifest.slot_needs())


# ---------------------------------------------------------------------------
# Coverage report (2.9)
# ---------------------------------------------------------------------------


def coverage_report(dataset: Dataset, manifest: DatasetManifest | None = None) -> dict:
    """Ground Truth coverage per entity and per Information Need. No retrieval is used."""
    manifest = resolve_manifest(dataset, manifest)
    needs = [n.id for n in dataset.information_needs]
    subjects = _subjects(dataset, manifest)
    derived = _derived(dataset)
    documents = {d.id: d for d in dataset.documents}
    chunk_doc = {c.id: c.document_id for c in dataset.chunks}
    dims_by_need = manifest.dimension_sets()
    slot_needs = manifest.slot_needs()
    out: dict = {
        "dataset": manifest.ref,
        "status": manifest.status,
        "derivation": "available" if derived is not None else "undefined (subject attribution invalid)",
        "entities": {},
        "needs": {},
        "support_matrix": {},
        "unavailable": {},
        "construction_stage": manifest.construction_stage,
        "out_of_scope_subjects": sorted(e.id for e in dataset.entities if e.role != "source" and e.id not in set(subjects)),
    }
    if derived is None:
        return out

    facts_by_need = {n: derived.annotation_facts(n) for n in needs}
    for entity_id in subjects:
        docs = [d for d in dataset.documents if d.entity_id == entity_id]
        chunks = [c for c in dataset.chunks if c.entity_id == entity_id]
        facts = [f for n in needs for f in facts_by_need[n] if f.subject == entity_id]
        attempts = [a for a in dataset.capture_attempts if a.entity_id == entity_id]
        per_need: dict = {}
        for need in needs:
            status = _status(derived, dataset, manifest, entity_id, need)
            support = derived.entity_support(entity_id, need)
            affirmative_dims = sorted(
                {f.dimension for f in facts_by_need[need] if f.subject == entity_id and f.polarity in {"exists", "conditional"} and not f.stale and f.scope in {"property", "product"}}
            )
            missing_cells = sorted(dims_by_need.get(need, set()) - set(affirmative_dims))
            per_need[need] = {
                "S": support,
                "support_status": status,
                "dimensions_with_affirmative_evidence": affirmative_dims,
                "missing_cells": missing_cells,
                "conditional_annotations": sum(
                    1 for f in facts_by_need[need] if f.subject == entity_id and f.polarity == "conditional"
                ),
            }
            out["support_matrix"][f"{entity_id}/{need}"] = {"S": support, "support_status": status}
        product_keys = sorted({" ".join(f.product_key) for f in facts if f.product_key})
        out["entities"][entity_id] = {
            "documents": len(docs),
            "chunks": len(chunks),
            "annotations": len(facts),
            "document_types": dict(sorted(Counter(d.document_type for d in docs if d.document_type).items())),
            "source_classes": dict(sorted(Counter(d.source_class for d in docs if d.source_class).items())),
            "retrieved_at": [
                min((d.retrieved_at for d in docs if d.retrieved_at), default=None),
                max((d.retrieved_at for d in docs if d.retrieved_at), default=None),
            ],
            "published_at": sorted({d.published_at.isoformat() for d in docs if d.published_at}),
            "superseded_documents": sorted(d.id for d in docs if d.document_status == "superseded"),
            "capture_status": dict(sorted(Counter(a.outcome for a in attempts).items())),
            "failed_captures": sorted(f"{a.slot}:{a.outcome}" for a in attempts if a.outcome not in CAPTURE_OUTCOMES_WITH_DOCUMENT),
            "needs": per_need,
            "products": product_keys,
            "product_level_annotations": sum(1 for f in facts if f.scope == "product"),
            "conflicts": sum(
                1
                for c in dataset.source_conflicts
                if c.subject_entity_id == entity_id
            ),
        }
    for need in needs:
        entity_rows = {e: out["entities"][e]["needs"][need] for e in subjects}
        facts = facts_by_need[need]
        affirmative = [f for f in facts if f.polarity in {"exists", "conditional"} and f.scope in {"property", "product"} and not f.stale]
        out["needs"][need] = {
            "need_class": next((n.need_class for n in dataset.information_needs if n.id == need), None),
            "entities_with_support_ge_2": sorted(e for e, r in entity_rows.items() if r["S"] >= 2),
            "entities_with_weak_support_only": sorted(e for e, r in entity_rows.items() if r["S"] == 1),
            "entities_without_evidence": sorted(e for e, r in entity_rows.items() if r["S"] == 0),
            "entities_by_state": {
                state: sorted(e for e, r in entity_rows.items() if r["support_status"] == state)
                for state in ("supported", "absent_stated", "source_unretrieved", "not_in_corpus")
            },
            "dimensions_covered": sorted(dims_by_need.get(need, set()) & {f.dimension for f in affirmative}),
            "dimensions_uncovered": sorted(dims_by_need.get(need, set()) - {f.dimension for f in affirmative}),
            "product_level_annotations": sum(1 for f in facts if f.scope == "product"),
            "conditional_annotations": sum(1 for f in facts if f.polarity == "conditional"),
            "relevant_chunks_g_ge_2": len(derived.relevant_chunks(need, 2)),
            "essential_chunks_g_eq_3": len(derived.relevant_chunks(need, 3)),
        }
    # "unavailable": kept distinct from absence of evidence (see the module docstring)
    unresolved = unresolved_slots(dataset, required_slot_pairs(dataset, manifest))
    out["unavailable"] = {
        "slot_unresolved": [f"{e}/{s}" for e, s in unresolved],
        "capture_failure": sorted(
            f"{a.entity_id}/{a.slot}:{a.outcome}" for a in dataset.capture_attempts if a.outcome not in CAPTURE_OUTCOMES_WITH_DOCUMENT
        ),
        "states_not_offered": sorted(f"{a.entity_id}/{a.slot}" for a in dataset.capture_attempts if a.outcome == "states_not_offered"),
        "product_label_unavailable": sorted(c.id for c in dataset.chunks if c.metadata.get("product_label_unavailable") is True),
        "no_product_cells": sorted(e for e in subjects if out["entities"][e]["product_level_annotations"] == 0),
        "no_evidence_pairs": sorted(
            k for k, v in out["support_matrix"].items() if v["support_status"] == "not_in_corpus" and v["S"] == 0
        ),
        "weak_support_pairs": sorted(k for k, v in out["support_matrix"].items() if v["support_status"] == "not_in_corpus" and v["S"] == 1),
    }
    return out


# ---------------------------------------------------------------------------
# Quality report (2.10)
# ---------------------------------------------------------------------------


def quality_report(dataset: Dataset, manifest: DatasetManifest | None = None) -> dict:
    """Everything that is wrong or notable, none of it hidden. Each key lists record ids (or short texts);
    an empty list means *checked and clean*, never *not checked*."""
    manifest = resolve_manifest(dataset, manifest)
    issues = validate_dataset(dataset, manifest)
    by_rule: dict[str, list[str]] = defaultdict(list)
    for issue in issues:
        by_rule[issue.rule].append(issue.message)
    chunk_ids = {c.id for c in dataset.chunks}
    document_ids = {d.id for d in dataset.documents}
    annotated_chunks = {a.chunk_id for a in dataset.evidence_annotations}
    chunked_documents = {c.document_id for c in dataset.chunks}
    linked_documents = {a.document_id for a in dataset.capture_attempts if a.document_id}

    def duplicates(ids: list[str]) -> list[str]:
        return sorted(i for i, n in Counter(ids).items() if n > 1)

    texts = Counter(c.text.strip() for c in dataset.chunks)
    superseded = {d.id for d in dataset.documents if d.document_status == "superseded"}
    chunk_doc = {c.id: c.document_id for c in dataset.chunks}
    product_labels = [a for a in dataset.evidence_annotations if a.evidence_scope == "product"]
    from data.derivation import product_label_issues  # local: keeps the module import light

    return {
        "dataset": manifest.ref,
        "status": manifest.status,
        "validation_issue_count": len(issues),
        "corpus_size": {
            "documents": len(dataset.documents),
            "chunks": len(dataset.chunks),
            "annotations": len(dataset.evidence_annotations),
            "capture_attempts": len(dataset.capture_attempts),
        },
        "validation_issues_by_rule": {rule: sorted(msgs) for rule, msgs in sorted(by_rule.items())},
        "orphan_annotations": sorted(a.id for a in dataset.evidence_annotations if a.chunk_id not in chunk_ids),
        "orphan_chunks": sorted(c.id for c in dataset.chunks if c.document_id not in document_ids),
        "orphan_documents": {
            "without_chunks": sorted(document_ids - chunked_documents),
            "without_capture_attempt": sorted(document_ids - linked_documents),
        },
        "unannotated_chunks": len(chunk_ids - annotated_chunks),
        "duplicate_ids": {
            "entities": duplicates([e.id for e in dataset.entities]),
            "documents": duplicates([d.id for d in dataset.documents]),
            "chunks": duplicates([c.id for c in dataset.chunks]),
            "annotations": duplicates([a.id for a in dataset.evidence_annotations]),
            "capture_attempts": duplicates([a.id for a in dataset.capture_attempts]),
        },
        "duplicate_chunk_text": sorted(t[:60] for t, n in texts.items() if n > 1),
        "duplicate_content_sha256": sorted(
            digest[:12]
            for digest, n in Counter(d.content_sha256 for d in dataset.documents if d.content_sha256).items()
            if n > 1
        ),
        "invalid_product_labels": sorted(f"{i}: {m}" for i, m in product_label_issues(dataset)),
        "product_scope_annotations": len(product_labels),
        "missing_subjects": sorted(
            m.split(":", 1)[0] if ":" in m else m for m in by_rule.get("subject_attribution", [])
        ),
        "invalid_dimensions": sorted(by_rule.get("invalid_evidence_dimension", [])),
        "invalid_polarity_or_scope": sorted(by_rule.get("invalid_scope_polarity_combination", [])),
        "stale_evidence": {
            "superseded_documents": sorted(superseded),
            "annotations_on_superseded_documents": sorted(
                a.id for a in dataset.evidence_annotations if chunk_doc.get(a.chunk_id) in superseded
            ),
        },
        "capture_failures": sorted(
            f"{a.id} {a.entity_id}/{a.slot}:{a.outcome}" for a in dataset.capture_attempts if a.outcome not in CAPTURE_OUTCOMES_WITH_DOCUMENT
        ),
        "unavailable_product_cells": sorted(c.id for c in dataset.chunks if c.metadata.get("product_label_unavailable") is True),
        "conflicts": {
            "recorded": len(dataset.source_conflicts),
            "by_explanation": dict(sorted(Counter(c.likely_explanation for c in dataset.source_conflicts).items())),
            "same_basis_candidates_without_record": [
                f"{a}~{b}"
                for a, b in candidate_conflicts(dataset)
                if not any({a, b} <= set(c.annotation_ids) for c in dataset.source_conflicts)
            ],
        },
        "lint_flags": lint_report(dataset, manifest) if manifest.is_financial_services_profile else {},
        "external_composition": external_composition(dataset),
    }


# ---------------------------------------------------------------------------
# Experimental criteria (27.2): judged separately, never merged into one number
# ---------------------------------------------------------------------------

#: ``pass`` / ``fail`` are computed; ``not_evaluable`` means the criterion needs an input the records do not
#: hold yet (a manual audit, a double annotation, a kappa) and is **not** counted as passed.
STATUSES = ("pass", "fail", "not_evaluable")


@dataclass
class CriterionResult:
    id: str
    category: str
    status: str
    detail: str
    gating_in_pilot: bool = False
    #: ``True`` when the figure rests on a documented interpretation or proxy rather than on the literal text.
    interpreted: bool = False
    values: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "status": self.status,
            "detail": self.detail,
            "gating_in_pilot": self.gating_in_pilot,
            "interpreted": self.interpreted,
            "values": self.values,
        }


def experimental_criteria(dataset: Dataset, manifest: DatasetManifest | None = None) -> list[CriterionResult]:
    """The criteria of 27.2 that can be computed from the records. Computed on whatever the dataset holds: for
    a pilot slice the entity-count-dependent ones are **reported only** (pilot protocol 4.2)."""
    manifest = resolve_manifest(dataset, manifest)
    t = lambda key: _threshold(manifest, key)  # noqa: E731
    derived = _derived(dataset)
    results: list[CriterionResult] = []
    if derived is None:
        return [CriterionResult("Q-*", "all", "not_evaluable", "derived relevance is undefined: subject attribution is invalid")]
    subjects = _subjects(dataset, manifest)
    needs = [n for n in dataset.information_needs]
    standard = [n.id for n in needs if n.need_class != "control_low_discrimination"]
    all_need_ids = [n.id for n in needs]
    docs = {d.id: d for d in dataset.documents}
    chunk_doc = {c.id: c.document_id for c in dataset.chunks}
    entities = {e.id: e for e in dataset.entities}

    def support(e: str, n: str) -> int:
        return derived.entity_support(e, n)

    # --- Q-Coverage
    coverage_rows = {}
    ok = True
    for n in standard:
        s = [support(e, n) for e in subjects]
        row = {
            "relevant_chunks": len(derived.relevant_chunks(n, 2)),
            "subjects_S_ge_1": sum(1 for v in s if v >= 1),
            "subjects_S_ge_2": sum(1 for v in s if v >= 2),
            "subjects_S_eq_1": sum(1 for v in s if v == 1),
        }
        coverage_rows[n] = row
        ok &= (
            row["relevant_chunks"] >= t("q_coverage_min_relevant_chunks_per_need")
            and row["subjects_S_ge_1"] >= t("q_coverage_min_subjects_with_support_ge_1")
            and row["subjects_S_ge_2"] >= t("q_coverage_min_subjects_with_support_ge_2")
            and row["subjects_S_eq_1"] >= t("q_coverage_min_subjects_with_support_eq_1")
            and row["subjects_S_ge_2"] >= t("q_coverage_min_nontrivial_subjects_ge_2")
        )
    from data.validation import classify_evidence_coverage

    pairs = classify_evidence_coverage(dataset, manifest)
    pair_values = [state for (n, _), state in pairs.items() if n in standard]
    covered_share = (sum(1 for s in pair_values if s == "covered") / len(pair_values)) if pair_values else 0.0
    ok &= covered_share >= t("q_coverage_min_need_dimension_pairs_covered_share")
    results.append(
        CriterionResult(
            "Q-Coverage", "coverage", "pass" if ok and standard else "fail",
            "relevant chunks, subjects with S>=1/>=2/==1, and the share of (need, dimension) pairs covered (each uncovered pair is reported, not filled)",
            values={"per_need": coverage_rows, "pairs_covered_share": round(covered_share, 4)},
        )
    )
    # --- Q-Score spread
    spread = {n: sorted({support(e, n) for e in subjects}) for n in standard}
    ok = all(
        len(v) >= t("q_spread_min_distinct_support_values") and (max(v) - min(v)) >= t("q_spread_min_range") for v in spread.values()
    )
    results.append(CriterionResult("Q-Score spread", "discrimination", "pass" if ok and standard else "fail", "S(e,n) takes >=3 distinct values and max-min >=2 across the subjects (non-control needs)", values={"support_values": spread}))
    # --- Q-Entity representation
    per_entity = {}
    ok = True
    for e in subjects:
        with_support = [n for n in all_need_ids if support(e, n) >= 1]
        gaps = [n for n in all_need_ids if support(e, n) < 1]
        explained = [n for n in gaps if _status(derived, dataset, manifest, e, n) in {"absent_stated", "source_unretrieved"}]
        captured = [d for d in dataset.documents if d.entity_id == e]
        types = {d.document_type for d in captured if d.document_type}
        row_ok = (
            (len(with_support) >= t("q_entity_min_needs_with_support") or len(explained) == len(gaps))
            and len(captured) >= t("q_entity_min_captured_documents")
            and len(types) >= t("q_entity_min_distinct_document_types")
        )
        per_entity[e] = {"needs_with_support": len(with_support), "gaps_explained": f"{len(explained)}/{len(gaps)}", "documents": len(captured), "document_types": len(types), "ok": row_ok}
        ok &= row_ok
    results.append(CriterionResult("Q-Entity representation", "balance", "pass" if ok and subjects else "fail", "every subject has support for >=3 needs (or each gap explained by S2/S3) and >=4 captured documents of >=4 types", values=per_entity))
    # --- Q-Need representation
    rep = {}
    ok = True
    for n in all_need_ids:
        relevant = derived.relevant_chunks(n, 2)
        owners = set()
        classes = set()
        for c in relevant:
            doc = docs.get(chunk_doc[c])
            if doc is None:
                continue
            classes.add(doc.source_class)
            if entities.get(doc.entity_id) is not None and entities[doc.entity_id].role == "subject":
                owners.add(doc.entity_id)
        # entity-attributed chunks of source-owned documents also represent a subject
        for f in derived.annotation_facts(n):
            if f.subject and f.base >= 2 and not f.stale:
                owners.add(f.subject)
        rep[n] = {"subjects": len(owners), "source_classes": sorted(c for c in classes if c)}
        ok &= len(owners) >= t("q_need_min_subjects") and len(classes) >= t("q_need_min_source_classes")
    results.append(CriterionResult("Q-Need representation", "balance", "pass" if ok and all_need_ids else "fail", "relevant chunks from >=6 subjects and >=2 source classes per need (IN_105 may be OFFICIAL only if documented: not checkable here)", values=rep, interpreted=True))
    # --- Q-Dominance
    dom = {}
    ok = True
    for n in all_need_ids:
        relevant = derived.relevant_chunks(n, 2)
        if not relevant:
            dom[n] = {"relevant_chunks": 0}
            continue
        per_doc = Counter(chunk_doc[c] for c in relevant)
        per_class = Counter(docs[chunk_doc[c]].source_class for c in relevant if chunk_doc[c] in docs)
        total = len(relevant)
        ext_limit = t("q_dominance_max_external_share_of_relevant_set_IN_102") if n == "IN_102" else t("q_dominance_max_external_share_of_relevant_set")
        attributable = Counter(owner for owner in (entities[docs[chunk_doc[c]].entity_id].id if docs[chunk_doc[c]].entity_id in entities and entities[docs[chunk_doc[c]].entity_id].role == "subject" else None for c in relevant) if owner)
        att_total = sum(attributable.values())
        row = {
            "max_document_share": round(max(per_doc.values()) / total, 4),
            "max_source_class_share": round(max(per_class.values()) / total, 4) if per_class else 0.0,
            "external_share": round(per_class.get("EXTERNAL", 0) / total, 4),
            "max_entity_share_of_attributable": round(max(attributable.values()) / att_total, 4) if att_total else 0.0,
        }
        dom[n] = row
        ok &= (
            row["max_document_share"] <= t("q_dominance_max_document_share_of_relevant_set")
            and row["max_source_class_share"] <= t("q_dominance_max_source_class_share_of_relevant_set")
            and row["external_share"] <= ext_limit
            and row["max_entity_share_of_attributable"] <= t("q_dominance_max_entity_share_of_attributable_chunks")
        )
    evaluable = any(row.get("relevant_chunks", 1) for row in dom.values())  # no relevant chunk at all: nothing to be dominated
    results.append(CriterionResult("Q-Dominance", "balance", ("pass" if ok else "fail") if evaluable else "not_evaluable", "no document > 15 %, no source class > 60 %, EXTERNAL <= 30 % (IN_102 <= 50 %), no entity > 25 % of the attributable relevant chunks of a need", values=dom, interpreted=True))
    # --- Q-Positive/negative cases
    cases = {}
    ok = True
    for n in standard:
        positives = len(derived.relevant_chunks(n, 2))
        serving = {t_ for t_, r in manifest.document_type_rules.items() if n in r.needs}
        proxy_negatives = sum(
            1 for c in dataset.chunks if derived.chunk_grade(c.id, n) <= 1 and docs.get(c.document_id) is not None and docs[c.document_id].document_type in serving
        )
        zero = sum(1 for e in subjects if support(e, n) == 0)
        cases[n] = {"positives": positives, "hard_negative_proxy": proxy_negatives, "subjects_S_eq_0": zero}
        ok &= positives >= t("q_cases_min_positives_per_need") and zero >= t("q_cases_min_subjects_with_support_eq_0")
    results.append(CriterionResult("Q-Positive/negative cases", "discrimination", "not_evaluable" if ok else "fail", "positives and S=0 subjects are computed; the >=40 *topically similar* hard negatives need a judgment: a document-type proxy is reported, not accepted as proof", values=cases, interpreted=True))
    # --- Q-Discrimination
    jacc = {}
    ok = True
    for a, b in combinations(all_need_ids, 2):
        ra, rb = set(derived.relevant_chunks(a, 2)), set(derived.relevant_chunks(b, 2))
        union = ra | rb
        value = len(ra & rb) / len(union) if union else None
        jacc[f"{a}~{b}"] = None if value is None else round(value, 4)
        if value is not None:
            ok &= value <= t("q_discrimination_max_pairwise_jaccard_of_relevant_sets")
    s3 = {n: sum(1 for e in subjects if support(e, n) == 3) for n in standard}
    ok &= all(v >= t("q_discrimination_min_subjects_with_support_eq_3") for v in s3.values())
    results.append(CriterionResult("Q-Discrimination", "discrimination", "pass" if ok and standard else "fail", "pairwise Jaccard of R2(n) <= 0.35 between needs and >=2 subjects with S=3 per non-control need; the variants' semantic audit (15/15) is manual and is not claimed here", values={"jaccard": jacc, "subjects_S_eq_3": s3}))
    # --- Q-Evidence quality, Q-Temporal integrity, Q-Annotation consistency, Q-Retrieval readiness: need recorded acts
    entries = Counter(e.kind for e in dataset.review_log)
    ci_ids = {r for e in dataset.review_log if e.kind == "context_independence" for r in e.record_ids}
    ci_unchanged = [e for e in dataset.review_log if e.kind == "context_independence" and e.outcome == "confirmed"]
    n_chunks = len(dataset.chunks)
    if n_chunks and ci_ids:
        share = len(ci_ids & {c.id for c in dataset.chunks}) / n_chunks
        sample_ok = share >= t("q_evidence_context_independence_sample_share")
        total_ci = sum(len(e.record_ids) for e in dataset.review_log if e.kind == "context_independence")
        unchanged = sum(len(e.record_ids) for e in ci_unchanged)
        unchanged_share = unchanged / total_ci if total_ci else 0.0
        status = "pass" if sample_ok and unchanged_share >= t("q_evidence_min_unchanged_share") else "fail"
        detail = f"context-independence sample {share:.0%} of chunks; unchanged {unchanged_share:.0%}"
    else:
        status, detail = "not_evaluable", "no context_independence review entries recorded"
    results.append(CriterionResult("Q-Evidence quality", "evidence", status, detail, gating_in_pilot=True, values={"review_entries": entries.get("context_independence", 0)}))
    recapture = {r for e in dataset.review_log if e.kind == "recapture_check" for r in e.record_ids}
    n_docs = len(dataset.documents)
    if n_docs and recapture:
        share = len(recapture & set(docs)) / n_docs
        status = "pass" if share >= t("q_temporal_min_recapture_share") else "fail"
        detail = f"recapture hash check covers {share:.0%} of documents"
    else:
        status, detail = "not_evaluable", "no recapture_check review entries recorded"
    results.append(CriterionResult("Q-Temporal integrity", "temporal", status, detail, gating_in_pilot=True))
    results.append(
        CriterionResult(
            "Q-Annotation consistency", "annotation",
            "not_evaluable",
            f"{entries.get('double_annotation', 0)} double_annotation and {entries.get('adjudication', 0)} adjudication entries recorded; the kappas come from data.fs_agreement on the two annotation passes",
            gating_in_pilot=True,
        )
    )
    return results


def experimental_criteria_dict(dataset: Dataset, manifest: DatasetManifest | None = None) -> list[dict]:
    return [r.as_dict() for r in experimental_criteria(dataset, manifest)]


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


def render_coverage_markdown(report: dict) -> str:
    lines = [f"# Ground Truth coverage report: {report['dataset']} ({report['status']})", ""]
    lines.append("No retrieval was run to produce this report: it is a function of the stored records and of the derived relevance only.")
    lines.append("")
    if report["derivation"] != "available":
        return "\n".join(lines + [f"Derivation: **{report['derivation']}**"])
    needs = sorted(report["needs"])
    lines += ["## Entities", "", "| entity | docs | chunks | annotations | " + " | ".join(f"S {n}" for n in needs) + " |", "|---|---|---|---|" + "---|" * len(needs)]
    for entity, row in sorted(report["entities"].items()):
        lines.append(
            f"| {entity} | {row['documents']} | {row['chunks']} | {row['annotations']} | "
            + " | ".join(f"{row['needs'][n]['S']} ({row['needs'][n]['support_status']})" for n in needs)
            + " |"
        )
    lines += ["", "## Information needs", "", "| need | S>=2 | S=1 | S=0 | R2 chunks | R3 chunks | uncovered dimensions | conditional |", "|---|---|---|---|---|---|---|---|"]
    for need, row in sorted(report["needs"].items()):
        lines.append(
            f"| {need} | {len(row['entities_with_support_ge_2'])} | {len(row['entities_with_weak_support_only'])} | "
            f"{len(row['entities_without_evidence'])} | {row['relevant_chunks_g_ge_2']} | {row['essential_chunks_g_eq_3']} | "
            f"{', '.join(row['dimensions_uncovered']) or '-'} | {row['conditional_annotations']} |"
        )
    lines += ["", "## Unavailable (kept apart from 'no evidence')", ""]
    for key, values in report["unavailable"].items():
        lines.append(f"- **{key}**: {len(values)}" + (f" ({', '.join(values[:12])}{' ...' if len(values) > 12 else ''})" if values else ""))
    return "\n".join(lines) + "\n"


def _size(value) -> str:
    """A readable count for one entry of the quality report: a list is its length, a mapping of lists/ints is
    broken down by key, anything else is shown as is. ``0`` always means *checked and clean*."""
    if isinstance(value, list):
        return str(len(value))
    if isinstance(value, dict):
        parts = [f"{k}={_size(v)}" for k, v in value.items()]
        return ", ".join(parts) if parts else "0"
    return str(value)


def render_quality_markdown(report: dict) -> str:
    lines = [f"# Quality report: {report['dataset']} ({report['status']})", "", f"Validation issues: **{report['validation_issue_count']}**", ""]
    if report.get("corpus_size", {}).get("documents") == 0:
        lines += ["**The dataset holds no captured documents: every 'clean' below is vacuous (nothing exists that could be unclean).**", ""]
    for key, value in report.items():
        if key in {"dataset", "status", "validation_issue_count"}:
            continue
        shown = _size(value)
        clean = key != "corpus_size" and (shown == "0" or (isinstance(value, dict) and all(_size(v) == "0" for v in value.values())))
        lines.append(f"- **{key}**: {shown}" + (" (checked, clean)" if clean else ""))
    return chr(10).join(lines) + chr(10)
