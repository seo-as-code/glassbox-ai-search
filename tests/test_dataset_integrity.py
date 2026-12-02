"""Integration test: loads the real curated dataset from data/ and
checks it end to end against the Phase 1 Dataset Acceptance Criteria.
This is the test referenced by that document's §21 ("the validation
pipeline must verify...") and by the Definition of Done ("A complete
dataset validation test should pass").
"""
from __future__ import annotations

from data.loader import load_dataset
from data.report import generate_dataset_report, generate_document_quality_audit
from data.validation import (
    MIN_CHUNKS_PER_DOCUMENT,
    MIN_DOCUMENTS_PER_ENTITY,
    MIN_ENTITIES,
    MIN_INFORMATION_NEEDS,
    MIN_QUERIES_PER_NEED,
    validate_dataset,
)

# Acceptance criteria §1: minimum expected scale.
MIN_DOCUMENTS_TOTAL = MIN_ENTITIES * MIN_DOCUMENTS_PER_ENTITY  # 50
MIN_CHUNKS_TOTAL = MIN_DOCUMENTS_TOTAL * MIN_CHUNKS_PER_DOCUMENT  # 150
MIN_QUERIES_TOTAL = MIN_INFORMATION_NEEDS * MIN_QUERIES_PER_NEED  # 15


def test_full_dataset_passes_validation() -> None:
    dataset = load_dataset()
    issues = validate_dataset(dataset)
    assert issues == [], "\n".join(str(issue) for issue in issues)


def test_dataset_meets_acceptance_criteria_minimum_scale() -> None:
    dataset = load_dataset()
    assert len(dataset.entities) >= MIN_ENTITIES
    assert len(dataset.documents) >= MIN_DOCUMENTS_TOTAL
    assert len(dataset.chunks) >= MIN_CHUNKS_TOTAL
    assert len(dataset.information_needs) >= MIN_INFORMATION_NEEDS
    assert len(dataset.queries) >= MIN_QUERIES_TOTAL
    # Every entity should have at least one document — otherwise it is
    # dead weight in the dataset with no evidence to ever retrieve.
    entity_ids_with_docs = {doc.entity_id for doc in dataset.documents}
    entities_without_docs = [e.id for e in dataset.entities if e.id not in entity_ids_with_docs]
    assert entities_without_docs == [], f"Entities with zero documents: {entities_without_docs}"


def test_dataset_has_uneven_evidence_coverage_by_design() -> None:
    """See docs/methodology.md: the corpus intentionally does NOT give
    every entity the same *relevance* profile across Information
    Needs, even though (per acceptance criteria §4) every entity gets
    the same minimum document *scaffolding* (six themed documents
    each). Unevenness now lives in relevance scores and content depth,
    not in raw document counts — see docs/methodology.md, "From doc-
    count unevenness to relevance-score unevenness" for why this
    changed between dataset v0.1.0 and v0.2.0. This test documents
    that choice in code instead of only in prose — if someone "fixes"
    the corpus into uniform scores, this test should force them to
    revisit that decision consciously.
    """
    dataset = load_dataset()
    scores = [label.score for label in dataset.relevance_labels]
    assert len(set(scores)) > 1, "All relevance labels use the same score — competition would be trivial."

    # Every entity should score 0 for at least one need (a real
    # mismatch) and >=2 for at least one other (a real strength) —
    # otherwise "unevenness" would only exist in aggregate, not per entity.
    scores_by_entity: dict[str, list[int]] = {}
    for label in dataset.relevance_labels:
        scores_by_entity.setdefault(label.entity_id, []).append(label.score)
    entities_without_contrast = [
        eid for eid, s in scores_by_entity.items() if not (min(s) == 0 and max(s) >= 2)
    ]
    assert entities_without_contrast == [], f"Entities with no strong/weak contrast across needs: {entities_without_contrast}"


def test_query_set_is_controlled_for_variation_experiments() -> None:
    """Query Dataset Methodological Correction — DoD checklist, made
    explicit here instead of only relying on validate_dataset():
    exactly 3 Spanish queries per need, identical context within a
    need's group.
    """
    dataset = load_dataset()
    assert len(dataset.queries) == 15
    assert all(q.language == "es" for q in dataset.queries)

    by_need: dict[str, list] = {}
    for q in dataset.queries:
        by_need.setdefault(q.information_need_id, []).append(q)
    assert set(by_need) == {n.id for n in dataset.information_needs}
    for need_id, qs in by_need.items():
        assert len(qs) == 3, f"{need_id} has {len(qs)} queries, expected exactly 3"
        assert len({q.context for q in qs}) == 1, f"{need_id} has non-identical contexts across its queries"
        assert len({q.text for q in qs}) == 3, f"{need_id} has duplicate query text"


def test_evidence_annotations_exist_and_cover_all_needs() -> None:
    """Ground Truth Methodology Update: preserves relevance_labels as a
    separate suitability layer (not reinterpreted) and adds this new,
    more granular evidence layer alongside it — this test checks both
    layers are present and the new one touches every need.
    """
    dataset = load_dataset()
    assert len(dataset.relevance_labels) == 50, "Existing suitability labels must be preserved untouched"
    assert len(dataset.evidence_annotations) > 0
    needs_covered = {a.information_need_id for a in dataset.evidence_annotations}
    assert needs_covered == {n.id for n in dataset.information_needs}
    types_present = {a.evidence_type for a in dataset.evidence_annotations}
    assert types_present == {"evidence", "claim", "inference", "noise"}, (
        f"Expected all 4 evidence types to appear at least once, got {types_present}"
    )


def test_document_quality_audit_generates() -> None:
    dataset = load_dataset()
    audit = generate_document_quality_audit(dataset)
    assert "content_status distribution" in audit
    assert "Evidence annotation type distribution" in audit
    for need_id in dataset.information_needs:
        assert need_id.id in audit


def test_dataset_report_generates_and_reflects_scale() -> None:
    """Acceptance criteria §22: the validation process must be able to
    output a statistics report. This does not assert exact wording —
    only that it runs against the real dataset and reports the right
    order of magnitude, so a broken report generator fails loudly.
    """
    dataset = load_dataset()
    report = generate_dataset_report(dataset)
    assert f"Entities: {len(dataset.entities)}" in report
    assert f"Documents: {len(dataset.documents)}" in report
    assert f"Chunks: {len(dataset.chunks)}" in report
    assert "Information Needs:" in report
    assert "Source distribution:" in report
    for need in dataset.information_needs:
        assert need.id in report
