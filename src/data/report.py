"""Dataset statistics report — Phase 1 Acceptance Criteria §22.

This becomes part of experiment metadata: any future experiment run
against a given DATASET_VERSION should be able to point at the report
this module produced for that version.

Deliberately a plain function returning a string, not a CLI framework
or a report-generation class hierarchy — Phase 1 has one dataset and
one report shape to produce (see original Phase 1 brief, "Avoid
unnecessary abstractions").
"""
from __future__ import annotations

from collections import Counter
from statistics import mean

from data.loader import Dataset, load_dataset
from data.validation import classify_evidence_coverage, resolve_manifest

#: content_status values that mean "not confirmed against the property's
#: own official page" — see docs/methodology.md, "Real entities and
#: factual conservatism."
_UNVERIFIED_CONTENT_STATUSES = {"partially_verified", "public_knowledge_conservative"}

#: Collapses the 5-value SourceType into the 3 buckets the acceptance
#: criteria's report format asks for ("official / editorial / other").
_SOURCE_BUCKETS = {
    "official_website": "official",
    "official_hotel_page": "official",
    "editorial": "editorial",
    "public_directory": "other",
    "other_public_source": "other",
}


def _min_mean_max(values: list[int]) -> str:
    if not values:
        return "n/a (no records)"
    return f"{min(values)} / {mean(values):.2f} / {max(values)}"


def generate_dataset_report(dataset: Dataset) -> str:
    profile = resolve_manifest(dataset).validation
    lines: list[str] = []
    lines.append(f"Entities: {len(dataset.entities)}")
    lines.append(f"Documents: {len(dataset.documents)}")
    lines.append(f"Chunks: {len(dataset.chunks)}")
    lines.append(f"Information Needs: {len(dataset.information_needs)}")
    lines.append(f"Queries: {len(dataset.queries)}")
    lines.append(f"Relevance labels: {len(dataset.relevance_labels)}")
    lines.append("")

    docs_per_entity = Counter(d.entity_id for d in dataset.documents)
    lines.append("Documents per entity:")
    lines.append(_min_mean_max([docs_per_entity.get(e.id, 0) for e in dataset.entities]))
    lines.append("")

    chunks_per_doc = Counter(c.document_id for c in dataset.chunks)
    lines.append("Chunks per document:")
    lines.append(_min_mean_max([chunks_per_doc.get(d.id, 0) for d in dataset.documents]))
    lines.append("")

    queries_per_need = Counter(q.information_need_id for q in dataset.queries)
    lines.append("Queries per Information Need:")
    lines.append(_min_mean_max([queries_per_need.get(n.id, 0) for n in dataset.information_needs]))
    lines.append("")

    scores_by_need: dict[str, dict[str, int]] = {n.id: {} for n in dataset.information_needs}
    for label in dataset.relevance_labels:
        scores_by_need.setdefault(label.information_need_id, {})[label.entity_id] = label.score

    lines.append(
        f"Entities with high relevance per Information Need (score >= 2; "
        f"minimum required: {profile.min_meaningful_entities_per_need}):"
    )
    for need in dataset.information_needs:
        scores = scores_by_need.get(need.id, {})
        strong = sorted(eid for eid, s in scores.items() if s >= 2)
        lines.append(f"  {need.id} ({need.name}): {len(strong)} - {strong}")
    lines.append("")

    lines.append(
        f"Entities with partial relevance per Information Need (score == 1; "
        f"minimum required: {profile.min_partial_entities_per_need}):"
    )
    for need in dataset.information_needs:
        scores = scores_by_need.get(need.id, {})
        partial = sorted(eid for eid, s in scores.items() if s == 1)
        lines.append(f"  {need.id} ({need.name}): {len(partial)} - {partial}")
    lines.append("")

    lines.append(
        f"Entities with any relevance per Information Need (score >= 1; "
        f"minimum required: {profile.min_entities_with_relevance_per_need}):"
    )
    for need in dataset.information_needs:
        scores = scores_by_need.get(need.id, {})
        any_relevance = sorted(eid for eid, s in scores.items() if s >= 1)
        lines.append(f"  {need.id} ({need.name}): {len(any_relevance)} - {any_relevance}")
    lines.append("")

    source_counts = Counter(_SOURCE_BUCKETS[d.source] for d in dataset.documents)
    lines.append("Source distribution:")
    for bucket in ("official", "editorial", "other"):
        lines.append(f"  {bucket}: {source_counts.get(bucket, 0)}")

    return "\n".join(lines)


def generate_document_quality_audit(dataset: Dataset) -> str:
    """Ground Truth Methodology Update — document quality audit.

    Surfaces, rather than silently hides, source material whose
    methodological status a retrieval-evaluation reader needs to know:
    which documents are unverified/brand-level, and which (need,
    dimension) pairs currently have thin or zero *evidence*-type
    (as opposed to claim/inference/noise) support. This does not
    delete or exclude anything — it makes the gaps visible, per the
    Ground Truth Methodology Update brief's explicit instruction not
    to "silently delete such documents."
    """
    lines: list[str] = []

    lines.append("Document content_status distribution (verification level):")
    status_counts = Counter(d.metadata.get("content_status", "unknown") for d in dataset.documents)
    for status in ("verified_official_site", "partially_verified", "public_knowledge_conservative"):
        lines.append(f"  {status}: {status_counts.get(status, 0)}")
    unverified_total = sum(status_counts.get(s, 0) for s in _UNVERIFIED_CONTENT_STATUSES)
    lines.append(
        f"  -> {unverified_total}/{len(dataset.documents)} documents are brand-level, generic, or "
        "otherwise unverified against the property's own official page."
    )
    lines.append("")

    lines.append("Evidence annotation type distribution:")
    type_counts = Counter(a.evidence_type for a in dataset.evidence_annotations)
    for t in ("evidence", "claim", "inference", "noise"):
        lines.append(f"  {t}: {type_counts.get(t, 0)}")
    lines.append(f"  total: {len(dataset.evidence_annotations)}")
    lines.append("")

    lines.append("Evidence Coverage per (Information Need, dimension) — Ground Truth Freeze Review §6:")
    lines.append(
        "  NOT_COVERED does not mean the entity lacks that characteristic in reality — "
        "it means the experimental corpus currently lacks sufficient evidence-grade "
        "support for it. See docs/methodology.md, 'Corpus absence is not real-world absence.'"
    )
    any_counts: dict[tuple[str, str], int] = Counter()
    for a in dataset.evidence_annotations:
        any_counts[(a.information_need_id, a.dimension)] += 1
    coverage = classify_evidence_coverage(dataset)
    status_labels = {
        "covered": "COVERED",
        "partially_covered": "PARTIALLY COVERED",
        "not_covered": "NOT COVERED",
    }
    dimensions_by_need = resolve_manifest(dataset).dimension_sets()
    for need_id in sorted(dimensions_by_need):
        for dim in sorted(dimensions_by_need[need_id]):
            key = (need_id, dim)
            status = status_labels[coverage[key]]
            total = any_counts.get(key, 0)
            lines.append(f"  {need_id} / {dim}: {status} (of {total} total annotations)")

    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover - manual invocation helper
    print(generate_dataset_report(load_dataset()))
    print()
    print(generate_document_quality_audit(load_dataset()))
