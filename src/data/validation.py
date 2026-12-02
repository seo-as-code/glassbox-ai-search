"""Cross-record (dataset-level) validation for Phase 1.

data/models.py (Pydantic) guarantees each *individual* record is
well-typed and has no empty required fields. This module guarantees
the *dataset as a whole* is coherent AND meets the Phase 1 Dataset
Acceptance Criteria: structural integrity, semantic integrity, and
("experimental integrity") the coverage/balance/non-triviality
properties a future retrieval experiment needs to be meaningful.

Every rule below is traceable to a numbered item in the acceptance
criteria brief; the docstring/comment for each rule says which one.
Three rules are explicitly documented as HEURISTIC PROXIES rather than
full semantic checks (see "query_lexical_variation",
"query_no_entity_bias" is NOT a proxy — it's exact — and
"distributed_evidence", which uses a structural proxy for lack of a
formal Evidence model in Phase 1). A human/LLM semantic review is
still recommended for query quality — see docs/methodology.md,
"What automated validation can and cannot check."
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlparse

from data.capture import capture_attempt_issues
from data.derivation import attribution_issues, product_label_issues
from data.fs_rules import fs_issues
from data.loader import Dataset
from data.manifest import DEFAULT_ID_PATTERNS, DatasetManifest, ValidationProfile, load_manifest

# ---------------------------------------------------------------------------
# Default thresholds (the values dataset v0.3.2 was validated with)
# ---------------------------------------------------------------------------
#
# Thresholds and controlled vocabularies are no longer hospitality constants
# of this module: each dataset declares its own in its dataset.json manifest
# (data/manifest.py: ValidationProfile, tangential_themes, dimensions_by_need,
# id_patterns). The names below are read-only aliases of the DEFAULT profile,
# kept so existing imports (tests, scripts) keep meaning what they meant at
# v0.3.2. They are NOT consulted by validate_dataset(); the manifest is.
#
# Acceptance-criteria references (§N) are documented on the rules that apply
# them, further down, and on ValidationProfile.
_DEFAULTS = ValidationProfile()

ID_PATTERNS: dict[str, re.Pattern[str]] = {k: re.compile(v) for k, v in DEFAULT_ID_PATTERNS.items()}

MIN_ENTITIES = _DEFAULTS.min_entities  # Acceptance criteria §1
MIN_INFORMATION_NEEDS = _DEFAULTS.min_information_needs  # §1, §6
MIN_QUERIES_PER_NEED = _DEFAULTS.min_queries_per_need  # §1, §8
EXACT_QUERIES_PER_NEED = _DEFAULTS.exact_queries_per_need  # Query Dataset Methodological Correction §8/§14
REQUIRED_QUERY_LANGUAGE = _DEFAULTS.required_query_language  # Query Dataset Methodological Correction §3
MIN_DOCUMENTS_PER_ENTITY = _DEFAULTS.min_documents_per_entity  # §1, §4
MIN_DISTINCT_THEMES_PER_ENTITY = _DEFAULTS.min_distinct_themes_per_entity  # §4, D1
MIN_CHUNKS_PER_DOCUMENT = _DEFAULTS.min_chunks_per_document  # §1, §14
MIN_DIMENSIONS_PER_NEED = _DEFAULTS.min_dimensions_per_need  # §6
MIN_ENTITIES_WITH_RELEVANCE_PER_NEED = _DEFAULTS.min_entities_with_relevance_per_need  # §17, RelevanceLabel score >= 1
MIN_MEANINGFUL_ENTITIES_PER_NEED = _DEFAULTS.min_meaningful_entities_per_need  # score >= 2
MIN_PARTIAL_ENTITIES_PER_NEED = _DEFAULTS.min_partial_entities_per_need  # score == 1
MAX_SINGLE_DOCUMENT_CHUNK_SHARE = _DEFAULTS.max_single_document_chunk_share  # §12 structural proxy
MIN_ENTITIES_WITH_DISTRIBUTED_EVIDENCE_SHARE = _DEFAULTS.min_entities_with_distributed_evidence_share
MAX_QUERY_TOKEN_JACCARD_WITHIN_NEED = _DEFAULTS.max_query_token_jaccard_within_need  # Q2 lexical heuristic


@dataclass(frozen=True)
class ValidationIssue:
    rule: str
    message: str

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"[{self.rule}] {self.message}"


class DatasetValidationError(ValueError):
    """Raised by validate_dataset_or_raise. Carries the full issue list
    so a caller can inspect ``.issues`` instead of re-parsing the
    message string.
    """

    def __init__(self, issues: list[ValidationIssue]) -> None:
        self.issues = issues
        summary = "\n".join(f"- {issue}" for issue in issues)
        super().__init__(f"Dataset validation failed with {len(issues)} issue(s):\n{summary}")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _default_manifest() -> DatasetManifest:
    # Imported lazily: config.settings -> (nothing from data), so no cycle, and
    # the default manifest is only read when an in-memory dataset has none.
    from config.settings import DEFAULT_SETTINGS

    return load_manifest(DEFAULT_SETTINGS.manifest_path)


def resolve_manifest(dataset: Dataset, manifest: DatasetManifest | None = None) -> DatasetManifest:
    """The manifest that governs validation of ``dataset``: an explicit
    argument, else the manifest the dataset was loaded with, else — for
    hand-built in-memory datasets only — the default (historical
    Hospitality v0.3.2) manifest. Real datasets always carry their own."""
    return manifest or dataset.manifest or _default_manifest()


def _unique_ids(items, label: str) -> list[ValidationIssue]:
    counts: dict[str, int] = {}
    for item in items:
        counts[item.id] = counts.get(item.id, 0) + 1
    return [
        ValidationIssue("unique_id", f"Duplicate {label} id {id_!r} appears {count} times.")
        for id_, count in counts.items()
        if count > 1
    ]


def _id_convention(items, label: str, pattern: re.Pattern[str]) -> list[ValidationIssue]:
    return [
        ValidationIssue(
            "id_convention",
            f"{label} id {item.id!r} does not match the expected pattern {pattern.pattern!r}.",
        )
        for item in items
        if not pattern.match(item.id)
    ]


def _valid_url(url: str | None) -> bool:
    if url is None:
        return True
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _entity_tokens(text: str) -> list[str]:
    """Lowercased, accent-stripped alphanumeric tokens: punctuation, quotes,
    hyphens and repeated whitespace are all separators."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.findall(r"[0-9a-z]+", stripped.casefold())


def find_entity_mentions(text: str, names: Iterable[str]) -> list[str]:
    """Names (from ``names``) that occur in ``text`` as a **whole token
    sequence**.

    Policy (docs/methodology.md, "Entity-mention detection"; specification
    24.9): comparison is case- and accent-insensitive; punctuation, quotes,
    hyphens and repeated whitespace are separators; a multi-word name matches
    only as a contiguous run of whole tokens ("Banco Toledo"); a name never
    matches inside a longer word ("NOVA" is not in "novedades"). Variants a
    dataset considers legitimate ("NOVA Direct", "Open Web") must be listed as
    aliases: a partial mention that is not listed is NOT detected. A name that
    is also an ordinary word or place is flagged and left to human review.
    """
    tokens = _entity_tokens(text)
    hits: list[str] = []
    for name in names:
        name_tokens = _entity_tokens(name)
        width = len(name_tokens)
        if width and any(tokens[i : i + width] == name_tokens for i in range(len(tokens) - width + 1)):
            hits.append(name)
    return hits


def find_legacy_relevance_anomalies(dataset: Dataset) -> list[str]:
    """Ids of EvidenceAnnotations that break the strict topical-relevance
    semantics: ``relevance="none"`` on a row that is not ``noise``. In frozen
    Hospitality v0.3.2 these are the five rows documented as the LEGACY
    BASELINE INCONSISTENCY (docs/methodology.md)."""
    return [a.id for a in dataset.evidence_annotations if a.relevance == "none" and a.evidence_type != "noise"]


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-záéíóúñü]+", text.lower()) if len(t) > 2}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def validate_dataset(  # noqa: C901 - checklist, not complex control flow
    dataset: Dataset, manifest: DatasetManifest | None = None
) -> list[ValidationIssue]:
    """Run every acceptance-criteria check and return the issues found.
    Empty list == PASS. Never raises on its own — use
    validate_dataset_or_raise for a fail-fast entry point.

    Thresholds, ID conventions, tangential themes and the observable
    dimensions per need come from the dataset's manifest (see
    ``resolve_manifest``), so a frozen dataset validates exactly as it did
    when it was frozen and another domain needs no change to this module.
    """
    manifest = resolve_manifest(dataset, manifest)
    p = manifest.validation
    id_patterns = manifest.compiled_id_patterns()
    dimensions_by_need = manifest.dimension_sets()
    tangential_themes = set(manifest.tangential_themes)
    # Entities whose role is "source" (regulators, sector publishers) own
    # documents but are not candidates for recommendation: the per-subject
    # balance rules below only consider subjects. In dataset v0.3.2 every
    # entity is a subject, so this is the whole entity list there.
    subjects = [e for e in dataset.entities if e.role != "source"]
    source_entity_ids = {e.id for e in dataset.entities if e.role == "source"}
    issues: list[ValidationIssue] = []

    # ---- §1 dataset scope -------------------------------------------------
    if len(subjects) < p.min_entities:
        issues.append(ValidationIssue("dataset_scope", f"Expected >= {p.min_entities} entities, found {len(subjects)}."))
    if len(dataset.information_needs) < p.min_information_needs:
        issues.append(
            ValidationIssue(
                "dataset_scope",
                f"Expected >= {p.min_information_needs} information needs, found {len(dataset.information_needs)}.",
            )
        )

    # ---- structural: unique IDs (§15/§16 no orphans, plus general hygiene) ----
    issues += _unique_ids(dataset.entities, "Entity")
    issues += _unique_ids(dataset.documents, "Document")
    issues += _unique_ids(dataset.chunks, "Chunk")
    issues += _unique_ids(dataset.information_needs, "InformationNeed")
    issues += _unique_ids(dataset.queries, "Query")
    issues += _unique_ids(dataset.relevance_labels, "RelevanceLabel")
    issues += _unique_ids(dataset.evidence_annotations, "EvidenceAnnotation")

    # ---- §14 / structural: consistent ID naming convention ----------------
    issues += _id_convention(dataset.entities, "Entity", id_patterns["entity"])
    issues += _id_convention(dataset.documents, "Document", id_patterns["document"])
    issues += _id_convention(dataset.chunks, "Chunk", id_patterns["chunk"])
    issues += _id_convention(dataset.information_needs, "InformationNeed", id_patterns["information_need"])
    issues += _id_convention(dataset.queries, "Query", id_patterns["query"])
    issues += _id_convention(dataset.relevance_labels, "RelevanceLabel", id_patterns["relevance_label"])
    issues += _id_convention(dataset.evidence_annotations, "EvidenceAnnotation", id_patterns["evidence_annotation"])

    entity_ids = {e.id for e in dataset.entities}
    document_ids = {d.id for d in dataset.documents}
    document_entity = {d.id: d.entity_id for d in dataset.documents}
    need_ids = {n.id for n in dataset.information_needs}

    # ---- §15 Document -> Entity --------------------------------------------
    for doc in dataset.documents:
        if doc.entity_id not in entity_ids:
            issues.append(
                ValidationIssue("referential_integrity", f"Document {doc.id} references unknown entity_id {doc.entity_id!r}.")
            )

    # ---- §15 Chunk -> Document, and Chunk.entity_id == Document.entity_id --
    for chunk in dataset.chunks:
        if chunk.document_id not in document_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity", f"Chunk {chunk.id} references unknown document_id {chunk.document_id!r}."
                )
            )
            continue
        expected_entity = document_entity[chunk.document_id]
        if chunk.entity_id != expected_entity:
            issues.append(
                ValidationIssue(
                    "entity_consistency",
                    f"Chunk {chunk.id} has entity_id {chunk.entity_id!r} but its document "
                    f"{chunk.document_id} belongs to entity {expected_entity!r}.",
                )
            )
        elif chunk.entity_id not in entity_ids:
            issues.append(
                ValidationIssue("referential_integrity", f"Chunk {chunk.id} references unknown entity_id {chunk.entity_id!r}.")
            )

    # ---- §16 Query -> InformationNeed --------------------------------------
    for query in dataset.queries:
        if query.information_need_id not in need_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity",
                    f"Query {query.id} references unknown information_need_id {query.information_need_id!r}.",
                )
            )

    # ---- RelevanceLabel -> Entity / InformationNeed, and uniqueness -------
    seen_pairs: set[tuple[str, str]] = set()
    for label in dataset.relevance_labels:
        if label.entity_id not in entity_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity", f"RelevanceLabel {label.id} references unknown entity_id {label.entity_id!r}."
                )
            )
        if label.information_need_id not in need_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity",
                    f"RelevanceLabel {label.id} references unknown information_need_id {label.information_need_id!r}.",
                )
            )
        pair = (label.entity_id, label.information_need_id)
        if pair in seen_pairs:
            issues.append(
                ValidationIssue(
                    "unique_id", f"Duplicate RelevanceLabel for (entity={pair[0]}, need={pair[1]})."
                )
            )
        seen_pairs.add(pair)

    # ---- Ground Truth Methodology Update: EvidenceAnnotation checks -------
    chunk_ids = {c.id for c in dataset.chunks}
    chunk_text = {c.id: c.text for c in dataset.chunks}
    for ann in dataset.evidence_annotations:
        if ann.chunk_id not in chunk_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity", f"EvidenceAnnotation {ann.id} references unknown chunk_id {ann.chunk_id!r}."
                )
            )
        if ann.information_need_id not in need_ids:
            issues.append(
                ValidationIssue(
                    "referential_integrity",
                    f"EvidenceAnnotation {ann.id} references unknown information_need_id {ann.information_need_id!r}.",
                )
            )
            continue  # can't check dimension validity without a real need
        valid_dims = dimensions_by_need.get(ann.information_need_id, set())
        if ann.dimension not in valid_dims:
            issues.append(
                ValidationIssue(
                    "invalid_evidence_dimension",
                    f"EvidenceAnnotation {ann.id} uses dimension {ann.dimension!r} for {ann.information_need_id}, "
                    f"which is not an observable dimension for that need (valid: {sorted(valid_dims)}). "
                    "Abstract-outcome dimensions are never directly annotatable — see docs/methodology.md.",
                )
            )
        if ann.chunk_id in chunk_text and ann.evidence_text not in chunk_text[ann.chunk_id]:
            issues.append(
                ValidationIssue(
                    "evidence_not_traceable",
                    f"EvidenceAnnotation {ann.id}'s evidence_text is not a substring of chunk {ann.chunk_id}'s text — "
                    "every annotation must be traceable to explicit text in its chunk.",
                )
            )
        # v0.3.1 Ground Truth Audit: "hotels of this type usually offer X"
        # is never property-level existence evidence (see EVID_005,
        # EVID_010, EVID_053, EVID_054). A "typical" polarity is by
        # definition a brand/format/locality generalization, so it can
        # never be paired with evidence_scope="property". v0.4.0: the same
        # holds for the new "product" scope — a statement about ONE specific
        # product is as specific as one about the entity itself (the new
        # "conditional" polarity is valid with both).
        if ann.evidence_polarity == "typical" and ann.evidence_scope in {"property", "product"}:
            issues.append(
                ValidationIssue(
                    "invalid_scope_polarity_combination",
                    f"EvidenceAnnotation {ann.id} has evidence_polarity='typical' with evidence_scope='{ann.evidence_scope}' — "
                    "'typical' describes what is generally true of a brand/format/locality, never a specific "
                    "property, so this combination is never valid (see docs/methodology.md, 'Evidence scope').",
                )
            )

    # ---- §6 InformationNeed: dimensions ------------------------------------
    for need in dataset.information_needs:
        if len(need.dimensions) < p.min_dimensions_per_need:
            issues.append(
                ValidationIssue(
                    "min_dimensions",
                    f"InformationNeed {need.id} has {len(need.dimensions)} dimension(s); "
                    f"at least {p.min_dimensions_per_need} are required.",
                )
            )

    # ---- §8 / §1 InformationNeed: minimum queries --------------------------
    queries_per_need: dict[str, list] = {n.id: [] for n in dataset.information_needs}
    for query in dataset.queries:
        queries_per_need.setdefault(query.information_need_id, []).append(query)
    for need in dataset.information_needs:
        count = len(queries_per_need.get(need.id, []))
        if count < p.min_queries_per_need:
            issues.append(
                ValidationIssue(
                    "min_queries_per_need",
                    f"InformationNeed {need.id} has only {count} quer(y/ies); at least {p.min_queries_per_need} are required.",
                )
            )
        # Query Dataset Methodological Correction §8/§14: the controlled
        # query-variation design requires EXACTLY 3 (not merely >=3) so
        # every need has the same, comparable number of formulations.
        if count != p.exact_queries_per_need:
            issues.append(
                ValidationIssue(
                    "exact_queries_per_need",
                    f"InformationNeed {need.id} has {count} quer(y/ies); exactly {p.exact_queries_per_need} are required "
                    "for controlled query-variation experiments.",
                )
            )

    # ---- Query Dataset Methodological Correction §3: language is controlled ----
    for query in dataset.queries:
        if query.language != p.required_query_language:
            issues.append(
                ValidationIssue(
                    "query_language_controlled",
                    f"Query {query.id} has language {query.language!r}; Phase 1 requires "
                    f"{p.required_query_language!r} for all queries (language variation is a separate future experiment).",
                )
            )

    # ---- Query Dataset Methodological Correction §4: context is controlled ----
    for need_id, qs in queries_per_need.items():
        contexts = {q.context for q in qs}
        if len(contexts) > 1:
            issues.append(
                ValidationIssue(
                    "query_context_controlled",
                    f"InformationNeed {need_id} has queries with {len(contexts)} different context values "
                    f"({sorted(contexts)}); all queries for one need must share an identical context so "
                    "query-variation experiments don't confound wording with context.",
                )
            )

    # ---- §12 (best-effort) is a per-entity check below; here: Q3 no hidden
    # entity bias — a query must not name any entity by its canonical name.
    # Matching is by whole tokens (see find_entity_mentions), over the entity's
    # name, public_name and aliases — never a bare substring test, which would
    # flag "novedades" for an entity called "NOVA".
    entity_name_variants = [
        (e.id, [e.name, *([e.public_name] if e.public_name else []), *e.aliases]) for e in dataset.entities
    ]
    for query in dataset.queries:
        for eid, variants in entity_name_variants:
            mentions = find_entity_mentions(query.text, variants)
            if mentions:
                issues.append(
                    ValidationIssue(
                        "query_no_entity_bias",
                        f"Query {query.id} names entity {eid} ({mentions[0]!r}) explicitly — "
                        "queries should test whether the need alone surfaces relevant entities.",
                    )
                )

    # ---- Q2 heuristic: same-need queries shouldn't be near-duplicates -----
    for need_id, qs in queries_per_need.items():
        token_sets = [(q.id, _tokenize(q.text)) for q in qs]
        for i in range(len(token_sets)):
            for j in range(i + 1, len(token_sets)):
                qid_a, tokens_a = token_sets[i]
                qid_b, tokens_b = token_sets[j]
                overlap = _jaccard(tokens_a, tokens_b)
                if overlap > p.max_query_token_jaccard_within_need:
                    issues.append(
                        ValidationIssue(
                            "query_lexical_variation_heuristic",
                            f"Queries {qid_a} and {qid_b} (need {need_id}) have a lexical token overlap of "
                            f"{overlap:.2f} (> {p.max_query_token_jaccard_within_need}) — possibly too similar. "
                            "This is a lexical heuristic, not a semantic judgment; review manually before trusting it.",
                        )
                    )

    # ---- §13 URL structure --------------------------------------------------
    for doc in dataset.documents:
        if not _valid_url(doc.url):
            issues.append(ValidationIssue("url_structure", f"Document {doc.id} has an invalid url: {doc.url!r}."))

    # ---- §4 / §1 documents per entity, and §4/D1 thematic distinctness ----
    docs_by_entity: dict[str, list] = {e.id: [] for e in dataset.entities}
    for doc in dataset.documents:
        docs_by_entity.setdefault(doc.entity_id, []).append(doc)
    for entity in subjects:
        docs = docs_by_entity.get(entity.id, [])
        if len(docs) < p.min_documents_per_entity:
            issues.append(
                ValidationIssue(
                    "min_documents_per_entity",
                    f"Entity {entity.id} has {len(docs)} document(s); at least {p.min_documents_per_entity} are required.",
                )
            )
        themes = {d.metadata.get("theme") for d in docs if d.metadata.get("theme")}
        if len(themes) < p.min_distinct_themes_per_entity:
            issues.append(
                ValidationIssue(
                    "document_theme_diversity",
                    f"Entity {entity.id} has only {len(themes)} distinct document theme(s) "
                    f"({sorted(themes)}); at least {p.min_distinct_themes_per_entity} are required (D1).",
                )
            )
        # §13 negative/irrelevant content: at least one tangential-theme doc.
        if tangential_themes and not (themes & tangential_themes):
            issues.append(
                ValidationIssue(
                    "negative_evidence_presence",
                    f"Entity {entity.id} has no document tagged with a tangential/low-relevance theme "
                    f"(one of {sorted(tangential_themes)}) — see acceptance criteria §13.",
                )
            )

    # ---- §14 / §1 chunks per document --------------------------------------
    chunks_by_document: dict[str, list] = {d.id: [] for d in dataset.documents}
    for chunk in dataset.chunks:
        chunks_by_document.setdefault(chunk.document_id, []).append(chunk)
    for doc in dataset.documents:
        n_chunks = len(chunks_by_document.get(doc.id, []))
        if doc.id in manifest.chunk_count_exceptions:
            continue  # the documented exception list of specification 27.0.1 (empty for v0.3.2)
        if n_chunks < p.min_chunks_per_document:
            issues.append(
                ValidationIssue(
                    "min_chunks_per_document",
                    f"Document {doc.id} has {n_chunks} chunk(s); at least {p.min_chunks_per_document} are required.",
                )
            )

    # ---- §12 distributed evidence (structural proxy — see constant docstring) --
    chunks_by_entity: dict[str, list] = {e.id: [] for e in dataset.entities}
    for chunk in dataset.chunks:
        chunks_by_entity.setdefault(chunk.entity_id, []).append(chunk)
    distributed_count = 0
    for entity in subjects:
        entity_chunks = chunks_by_entity.get(entity.id, [])
        total = len(entity_chunks)
        if total == 0:
            continue
        per_doc = Counter(c.document_id for c in entity_chunks)
        max_share = max(per_doc.values()) / total
        if max_share <= p.max_single_document_chunk_share:
            distributed_count += 1
    if subjects:
        share = distributed_count / len(subjects)
        if share < p.min_entities_with_distributed_evidence_share:
            issues.append(
                ValidationIssue(
                    "distributed_evidence",
                    f"Only {distributed_count}/{len(subjects)} entities ({share:.0%}) have evidence "
                    f"distributed across documents (no single doc > {p.max_single_document_chunk_share:.0%} of chunks); "
                    f"at least {p.min_entities_with_distributed_evidence_share:.0%} are required (§12).",
                )
            )

    # ---- v0.4.0 role=source integrity (inactive when no entity has role "source"
    # ---- and no document declares a source_class — i.e. all of dataset v0.3.2) ----
    for label in dataset.relevance_labels:
        if label.entity_id in source_entity_ids:
            issues.append(
                ValidationIssue(
                    "relevance_label_for_source_entity",
                    f"RelevanceLabel {label.id} targets entity {label.entity_id}, whose role is 'source': "
                    "source entities (regulators, sector publishers) are not recommendation candidates.",
                )
            )
    for doc in dataset.documents:
        if doc.source_class == "REGULATORY_PUBLIC" and doc.entity_id not in source_entity_ids:
            issues.append(
                ValidationIssue(
                    "source_class_entity_role",
                    f"Document {doc.id} is REGULATORY_PUBLIC but belongs to {doc.entity_id}, which is not a "
                    "role='source' entity — a regulatory document must never be attributed to a subject entity.",
                )
            )
        if doc.source_class == "OFFICIAL" and doc.entity_id in source_entity_ids:
            issues.append(
                ValidationIssue(
                    "source_class_entity_role",
                    f"Document {doc.id} is OFFICIAL (published by the entity itself) but belongs to "
                    f"{doc.entity_id}, whose role is 'source'.",
                )
            )

    # ---- v0.4.0 manifest-gated semantics (inactive for frozen v0.3.2) --------
    if manifest.relevance_semantics == "strict_topical":
        for ann_id in find_legacy_relevance_anomalies(dataset):
            issues.append(
                ValidationIssue(
                    "relevance_polarity_conflation",
                    f"EvidenceAnnotation {ann_id} has relevance='none' but is not 'noise'. Under strict topical "
                    "semantics relevance measures on-pointness only (never polarity or the entity's fit), so 'none' "
                    "is valid only for noise — the LEGACY BASELINE INCONSISTENCY of v0.3.2 must not be replicated.",
                )
            )
    if manifest.entity_level_relevance == "derived" and dataset.relevance_labels:
        issues.append(
            ValidationIssue(
                "stored_relevance_label_in_derived_dataset",
                f"{len(dataset.relevance_labels)} RelevanceLabel(s) are stored, but dataset manifest {manifest.ref} "
                "declares entity x need relevance as DERIVED (specification D-6): it is computed from evidence "
                "annotations and must not be stored as a second, independent layer.",
            )
        )

    if manifest.entity_level_relevance == "derived":
        # Specification 10.3 / 24.9.2: every subject-attribution row marked invalid is rejected,
        # so the derivation (data.derivation) is only ever defined on a valid dataset.
        for ann_id, message in attribution_issues(dataset):
            issues.append(ValidationIssue("subject_attribution", f"EvidenceAnnotation {ann_id}: {message}"))
        # Financial Services 12.2: product_label required iff scope = product, absent otherwise.
        for ann_id, message in product_label_issues(dataset):
            issues.append(ValidationIssue("product_label", f"EvidenceAnnotation {ann_id}: {message}"))

    # CaptureAttempt layer (Financial Services 24.3): checked whenever the dataset has one.
    for attempt_id, message in capture_attempt_issues(dataset):
        issues.append(ValidationIssue("capture_attempt", f"CaptureAttempt {attempt_id}: {message}"))

    # Financial Services rules (specification 24.9.2, 27.1): inert unless the manifest is an FS profile.
    for rule, message in fs_issues(dataset, manifest):
        issues.append(ValidationIssue(rule, message))

    # ---- v0.4.0 capture provenance, when the manifest requires it ----------
    if manifest.require_document_provenance:
        for doc in dataset.documents:
            missing = [
                name
                for name in ("source_class", "source_authority", "retrieved_at", "content_sha256")
                if getattr(doc, name) is None
            ]
            if missing:
                issues.append(
                    ValidationIssue(
                        "document_provenance_required",
                        f"Document {doc.id} is missing required capture provenance: {missing} "
                        f"(required by dataset manifest {manifest.ref}).",
                    )
                )

    # ---- §17 / §18 per-need entity coverage balance ------------------------
    scores_by_need: dict[str, dict[str, int]] = {n.id: {} for n in dataset.information_needs}
    for label in dataset.relevance_labels:
        scores_by_need.setdefault(label.information_need_id, {})[label.entity_id] = label.score
    # Stored-label balance rules apply only when relevance labels are stored. For
    # entity_level_relevance="derived" the equivalent checks run on the derived
    # support S(e,n) (specification 27.3/27.4); that derivation is specified but
    # not implemented yet, and dataset construction must not start before it is.
    for need in dataset.information_needs if manifest.entity_level_relevance == "stored" else []:
        scores = scores_by_need.get(need.id, {})
        # Naming note (Ground Truth Freeze Review §2): these are RelevanceLabel
        # scores (entity x InformationNeed suitability), never EvidenceAnnotation
        # — "relevance", not "evidence", throughout this block and its messages.
        with_relevance = [eid for eid, s in scores.items() if s >= 1]
        meaningful = [eid for eid, s in scores.items() if s >= 2]
        partial = [eid for eid, s in scores.items() if s == 1]
        if len(with_relevance) < p.min_entities_with_relevance_per_need:
            issues.append(
                ValidationIssue(
                    "coverage_balance",
                    f"InformationNeed {need.id} has relevance (score>=1) from only {len(with_relevance)} entities; "
                    f"at least {p.min_entities_with_relevance_per_need} are required (§17).",
                )
            )
        if len(meaningful) < p.min_meaningful_entities_per_need:
            issues.append(
                ValidationIssue(
                    "coverage_balance",
                    f"InformationNeed {need.id} has only {len(meaningful)} entities with meaningful (score>=2) "
                    f"relevance; at least {p.min_meaningful_entities_per_need} are required (§17).",
                )
            )
        if len(partial) < p.min_partial_entities_per_need:
            issues.append(
                ValidationIssue(
                    "coverage_balance",
                    f"InformationNeed {need.id} has only {len(partial)} entities with partial/weak (score==1) "
                    f"relevance; at least {p.min_partial_entities_per_need} are required (§17).",
                )
            )
        # §18 non-trivial recommendation: recommendation is trivial if there
        # is at most one entity with any real (>=2) relevance at all.
        if len(meaningful) < 2:
            issues.append(
                ValidationIssue(
                    "non_trivial_recommendation",
                    f"InformationNeed {need.id} has fewer than 2 entities with meaningful relevance — "
                    "the recommendation would be trivial/obvious (§18).",
                )
            )

    return issues


def validate_dataset_or_raise(dataset: Dataset, manifest: DatasetManifest | None = None) -> None:
    """Convenience wrapper: raise DatasetValidationError if any issue
    is found, otherwise return None.
    """
    issues = validate_dataset(dataset, manifest)
    if issues:
        raise DatasetValidationError(issues)


# ---------------------------------------------------------------------------
# Evidence Coverage classification (Ground Truth Freeze Review §6)
# ---------------------------------------------------------------------------
#
# Deliberately NOT part of validate_dataset()'s pass/fail issue list:
# "not_covered" is an accepted, documented property of this experimental
# corpus (see the Freeze Review brief, §7 "No rellenar los gaps" — the
# corpus must NOT be padded with new documents/chunks/annotations just to
# turn a not_covered dimension into a covered one), not a defect for
# validate_dataset() to flag. This function is purely descriptive
# reporting, consumed by data.report and the Research Interface.

EVIDENCE_COVERAGE_STATUSES = ("covered", "partially_covered", "not_covered")

#: An annotation only clears the "covered" bar if it is itself
#: type=evidence at high/medium strength — the same "evidence-grade" bar
#: data.report's audit already used before this became its own concept.
_STRONG_EVIDENCE_STRENGTHS = {"high", "medium"}


def classify_evidence_coverage(dataset: Dataset, manifest: DatasetManifest | None = None) -> dict[tuple[str, str], str]:
    """For every (InformationNeed.id, observable dimension) pair in
    the dataset manifest's ``dimensions_by_need``, classify how well the
    current EvidenceAnnotation corpus covers it:

    - "covered" — at least one annotation with evidence_type="evidence"
      and evidence_strength in {high, medium}: a clear, observable,
      evidence-grade statement exists for this dimension.
    - "partially_covered" — not covered, but at least one annotation with
      evidence_type="evidence" (any strength) or evidence_type="inference"
      exists: some related signal is present, but it is incomplete,
      indirect, or too weak to call evidence-grade.
    - "not_covered" — no evidence/inference-type annotation exists for
      this pair at all (whether because there are zero annotations, or
      only claim/noise ones, which by definition demonstrate nothing).

    IMPORTANT — see docs/methodology.md, "Corpus absence is not
    real-world absence": "not_covered" means *this experimental corpus*
    currently lacks evidence-grade support for that dimension. It does
    NOT mean the real hotel lacks that attribute, and nothing in this
    function (or the phase that introduced it) may be used to add
    documents/chunks/annotations to "fix" a not_covered result — the gap
    itself is the finding.
    """
    dimensions_by_need = resolve_manifest(dataset, manifest).dimension_sets()
    result: dict[tuple[str, str], str] = {
        (need_id, dim): "not_covered" for need_id, dims in dimensions_by_need.items() for dim in dims
    }
    for ann in dataset.evidence_annotations:
        key = (ann.information_need_id, ann.dimension)
        if key not in result:
            continue  # an invalid (need, dimension) pair — invalid_evidence_dimension already flags this
        if ann.evidence_type == "evidence" and ann.evidence_strength in _STRONG_EVIDENCE_STRENGTHS:
            result[key] = "covered"
        elif result[key] != "covered" and ann.evidence_type in ("evidence", "inference"):
            result[key] = "partially_covered"
    return result
