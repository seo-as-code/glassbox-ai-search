"""Financial Services validation rules (specification 24.9.2, 27.1; gates H-1 ... H-15).

``fs_issues(dataset, manifest, completeness=...)`` returns ``(rule, message)`` pairs and nothing
else; ``data.validation.validate_dataset`` wraps them as ``ValidationIssue``. The rules apply **only**
to a dataset whose manifest is a Financial Services profile (``manifest.is_financial_services_profile``,
i.e. it declares the type <-> class matrix of specification 24.8), so frozen Hospitality v0.3.2
validates exactly as before.

Two tiers, both deterministic and both read-only:

* **structural** rules hold at every moment of a build: a record that violates one is wrong now
  (an offset that does not reproduce the text, a ``conditional`` annotation without condition,
  an unknown slot, a conflict that links an annotation of another subject ...);
* **completeness** rules say the build is *finished*: every mandatory slot resolved, every chunk
  lint-reviewed, the external limits and publisher diversity met, every captured document linked
  to a ``CaptureAttempt``. They run when the manifest status is ``freeze_candidate`` or ``frozen``
  and whenever the caller asks for them (the freeze-readiness report). While a pilot or a
  half-built dataset is ``draft`` they are **reported by the coverage and quality reports, never
  silently skipped and never silently satisfied**.

Nothing here reads a retrieval result, a metric or an Answer Engine observation; it is Ground
Truth construction only. Nothing is "fixed": a violation is reported with its record id.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction
from urllib.parse import urlparse

from data.capture import unresolved_slots
from data.derivation import (
    GRADE_RULE_VERSION,
    DerivationError,
    DerivedRelevance,
    SubjectAttributionError,
    attributed_subject,
    normalise_product_label,
)
from data.fs_lint import lint_chunk, word_count
from data.fs_thresholds import LOCKED_ACCEPTANCE_THRESHOLDS, THRESHOLDS_LOCK_ID
from data.loader import Dataset
from data.manifest import DatasetManifest
from data.models import CAPTURE_OUTCOMES_WITH_DOCUMENT, Document

Issue = tuple[str, str]

#: ``Entity.category`` of the three kinds of role=source publishers that are not authorities (external protocol 2).
EXTERNAL_PUBLISHER_CATEGORIES = ("comparator", "press", "specialist_publication")
#: ``Entity.category`` of the competent public authorities (REGULATORY_PUBLIC owners; specification 4.3).
AUTHORITY_CATEGORIES = ("regulator", "public_body")
SUBJECT_CATEGORY = "bank"

_FREEZE_STATUSES = frozenset({"freeze_candidate", "frozen"})

#: Layers whose provenance a Financial Services manifest must declare explicitly (H-8). ``not_recorded`` is
#: allowed; silence is not.
REQUIRED_PROVENANCE_LAYERS = ("entities", "documents", "chunks", "information_needs", "queries")

_REQUIRED_DOCUMENT_FIELDS = (
    "entity_id",
    "source_class",
    "source_authority",
    "document_type",
    "url",
    "retrieved_at",
    "content_sha256",
    "access_method",
    "document_status",
    "representation_kind",
    "verification_status",
)


def _valid_url(url: str | None) -> bool:
    if url is None:
        return False
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _threshold(manifest: DatasetManifest, key: str) -> int | float:
    """The manifest copy of a locked threshold (H-15 separately proves it equals the lock)."""
    return manifest.acceptance_thresholds.get(key, LOCKED_ACCEPTANCE_THRESHOLDS[key])


def scope_subject_ids(dataset: Dataset, manifest: DatasetManifest) -> list[str]:
    """The subject entities a slot check applies to: the pilot entities for a pilot, else every subject."""
    subjects = [e.id for e in dataset.entities if e.role != "source"]
    if manifest.construction_stage == "pilot" and manifest.pilot_entity_ids:
        return sorted(e for e in manifest.pilot_entity_ids if e in set(subjects))
    return sorted(subjects)


def required_slot_pairs(dataset: Dataset, manifest: DatasetManifest) -> list[tuple[str, str]]:
    """The ``(entity_id, slot)`` pairs H-2 requires to resolve: every **mandatory subject slot** of every
    in-scope subject (slot matrix 2, 9). Optional slots are never required; an attempted one resolves by
    its own CaptureAttempt. Derived from manifest data only; ``data.capture.unresolved_slots`` stays pure."""
    mandatory = [s.slot for s in manifest.required_document_slots if s.scope == "subject" and s.obligation == "mandatory"]
    return [(entity, slot) for entity in scope_subject_ids(dataset, manifest) for slot in mandatory]


# ---------------------------------------------------------------------------
# manifest, entities, needs, queries
# ---------------------------------------------------------------------------


def _manifest_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    issues: list[Issue] = []
    if dict(manifest.acceptance_thresholds) != dict(LOCKED_ACCEPTANCE_THRESHOLDS):
        differing = sorted(
            k
            for k in set(manifest.acceptance_thresholds) | set(LOCKED_ACCEPTANCE_THRESHOLDS)
            if manifest.acceptance_thresholds.get(k) != LOCKED_ACCEPTANCE_THRESHOLDS.get(k)
        )
        issues.append(
            (
                "fs_thresholds_locked",
                f"H-15: manifest acceptance_thresholds differ from the thresholds locked before annotation "
                f"(27.0): {differing}. A failed criterion is fixed in the data or the protocol, never in the threshold.",
            )
        )
    if manifest.acceptance_thresholds_lock != THRESHOLDS_LOCK_ID:
        issues.append(
            (
                "fs_thresholds_locked",
                f"H-15: acceptance_thresholds_lock is {manifest.acceptance_thresholds_lock!r}, expected {THRESHOLDS_LOCK_ID!r}.",
            )
        )
    if manifest.judgment_protocol != "exhaustive_per_need":
        issues.append(
            (
                "fs_manifest",
                "judgment_protocol must be 'exhaustive_per_need' (D-12): it is the only basis that justifies 'no annotation => grade 0'.",
            )
        )
    if manifest.grade_rule_version != GRADE_RULE_VERSION:
        issues.append(
            (
                "fs_manifest",
                f"grade_rule_version is {manifest.grade_rule_version!r}; the derivation implements {GRADE_RULE_VERSION!r}.",
            )
        )
    if manifest.raw_source_archive is None or manifest.raw_source_archive.required_to_load:
        issues.append(("fs_manifest", "raw_source_archive must be declared with required_to_load = false (18.1, H-11)."))
    for name, expected in (
        ("max_excerpt_words", _threshold(manifest, "max_excerpt_words")),
        ("capture_window_days", _threshold(manifest, "capture_window_days")),
    ):
        if getattr(manifest, name) != expected:
            issues.append(("fs_manifest", f"{name} is {getattr(manifest, name)!r}; the locked value is {expected!r}."))
    if manifest.chunk_limits is None or manifest.chunk_limits.max_words != _threshold(manifest, "max_chunk_words"):
        issues.append(("fs_manifest", "chunk_limits.max_words must be declared and equal the locked 350 (D-5, H-13)."))
    limits = manifest.external_share_limits
    if limits is None or (
        limits.max_documents != _threshold(manifest, "external_max_document_share")
        or limits.max_chunks != _threshold(manifest, "external_max_chunk_share")
        or limits.max_per_publisher != _threshold(manifest, "external_max_documents_per_publisher")
    ):
        issues.append(("fs_manifest", "external_share_limits must be declared and equal the D-17 limits (18.6)."))
    if manifest.status in _FREEZE_STATUSES and manifest.construction_stage != "full":
        issues.append(
            (
                "fs_manifest",
                f"status {manifest.status!r} requires construction_stage = 'full': a pilot is never frozen (pilot protocol 2, 7).",
            )
        )
    if manifest.construction_stage == "pilot":
        known = set(manifest.closed_subject_entities)
        if len(manifest.pilot_entity_ids) != 3 or not set(manifest.pilot_entity_ids) <= known:
            issues.append(("fs_manifest", "a pilot declares exactly three pilot_entity_ids from the closed subject list (D-15)."))
    slot_names = [s.slot for s in manifest.required_document_slots]
    for slot, count in Counter(slot_names).items():
        if count > 1:
            issues.append(("fs_manifest", f"slot {slot!r} is declared {count} times."))
    for slot in manifest.required_document_slots:
        rule = manifest.document_type_rules.get(slot.document_type)
        expected_class = {"subject": "OFFICIAL", "sector": "REGULATORY_PUBLIC", "external": "EXTERNAL"}[slot.scope]
        if rule is None or rule.source_class != expected_class:
            issues.append(
                ("fs_manifest", f"slot {slot.slot!r} (scope {slot.scope}) names document_type {slot.document_type!r}, which is not a {expected_class} type.")
            )
    declared = {(need, dim) for need, dims in manifest.dimensions_by_need.items() for dim in dims}
    criteria = {tuple(key.split("/", 1)) for key in manifest.dimension_criteria if "/" in key}
    if declared - criteria:
        issues.append(("fs_manifest", f"dimension_criteria is missing criteria for {sorted(declared - criteria)} (24.8)."))
    for key, text in manifest.dimension_criteria.items():
        if "/" not in key or tuple(key.split("/", 1)) not in declared:
            issues.append(("fs_manifest", f"dimension_criteria key {key!r} is not a declared '<need>/<dimension>' pair."))
        elif not text.strip():
            issues.append(("fs_manifest", f"dimension_criteria[{key!r}] is empty."))
    for gate in ("slot_matrix", "external_protocol", "pilot_protocol", "annotation_guidelines", "agreement_protocol"):
        if gate not in manifest.pre_registration:
            issues.append(("fs_manifest", f"pre_registration has no record for gate {gate!r} (27.3)."))
    return issues


def _entity_need_query_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    issues: list[Issue] = []
    subjects = [e for e in dataset.entities if e.role != "source"]
    if manifest.closed_subject_entities and sorted(e.id for e in subjects) != sorted(manifest.closed_subject_entities):
        issues.append(
            (
                "fs_entities",
                f"H-2: the subject entities {sorted(e.id for e in subjects)} are not the closed list "
                f"{sorted(manifest.closed_subject_entities)} (the list changes only by an explicit methodological decision).",
            )
        )
    for entity in dataset.entities:
        if entity.role == "subject":
            if entity.segment is None:
                issues.append(("fs_entities", f"subject {entity.id} has no segment (required for subjects, 24.1)."))
            if entity.category != SUBJECT_CATEGORY:
                issues.append(("fs_entities", f"subject {entity.id} has category {entity.category!r}, expected {SUBJECT_CATEGORY!r}."))
        else:
            if entity.category not in (*AUTHORITY_CATEGORIES, *EXTERNAL_PUBLISHER_CATEGORIES):
                issues.append(("fs_entities", f"source {entity.id} has category {entity.category!r}, which is not a source category (4.3)."))
            if entity.segment is not None:
                issues.append(("fs_entities", f"source {entity.id} must not carry a segment (only subjects are stratified)."))
    for need in dataset.information_needs:
        if need.expected_answer_type is None:
            issues.append(("fs_needs", f"InformationNeed {need.id} has no expected_answer_type (required for FS, 24.5)."))
        if need.need_class is None:
            issues.append(("fs_needs", f"InformationNeed {need.id} has no need_class (required for FS, 24.5)."))
    by_need: dict[str, list] = defaultdict(list)
    for query in dataset.queries:
        by_need[query.information_need_id].append(query)
        if query.variation_type is None:
            issues.append(("fs_queries", f"Query {query.id} has no variation_type (required for FS, 24.6)."))
    expected_variants = {"formal_question", "colloquial_situated", "keyword_telegraphic"}
    for need in dataset.information_needs:
        variants = [q.variation_type for q in by_need.get(need.id, []) if q.variation_type is not None]
        if len(by_need.get(need.id, [])) == len(variants) and set(variants) != expected_variants:
            issues.append(
                ("fs_queries", f"H-1: need {need.id} must have exactly one query of each variation_type (found {sorted(variants)}).")
            )
        if len(variants) != len(set(variants)):
            issues.append(("fs_queries", f"H-1: need {need.id} repeats a variation_type ({sorted(variants)})."))
    return issues


# ---------------------------------------------------------------------------
# documents and capture
# ---------------------------------------------------------------------------


def _document_issues(dataset: Dataset, manifest: DatasetManifest, completeness: bool) -> list[Issue]:
    issues: list[Issue] = []
    entities = {e.id: e for e in dataset.entities}
    window = _threshold(manifest, "capture_window_days")
    cap = _threshold(manifest, "max_excerpt_words")
    for doc in dataset.documents:
        missing = [f for f in _REQUIRED_DOCUMENT_FIELDS if getattr(doc, f) is None]
        if missing:
            issues.append(("fs_document_fields", f"H-4: document {doc.id} is missing required field(s) {missing}."))
        if doc.url is not None and not _valid_url(doc.url):
            issues.append(("fs_document_fields", f"document {doc.id} has an invalid url {doc.url!r}."))
        if doc.final_url is not None and not _valid_url(doc.final_url):
            issues.append(("fs_document_fields", f"document {doc.id} has an invalid final_url {doc.final_url!r}."))
        if doc.language is not None and doc.language != manifest.language:
            issues.append(("fs_document_fields", f"document {doc.id} has language {doc.language!r}, expected {manifest.language!r}."))
        # type <-> class <-> authority matrix (specification 9, 24.8)
        if doc.document_type is not None:
            rule = manifest.document_type_rules.get(doc.document_type)
            if rule is None:
                issues.append(("fs_document_type_matrix", f"document {doc.id} has document_type {doc.document_type!r}, which the manifest does not declare."))
            else:
                if doc.source_class is not None and doc.source_class != rule.source_class:
                    issues.append(
                        (
                            "fs_document_type_matrix",
                            f"document {doc.id}: document_type {doc.document_type!r} requires source_class {rule.source_class!r}, found {doc.source_class!r}.",
                        )
                    )
                if doc.source_authority is not None and doc.source_authority not in rule.source_authorities:
                    issues.append(
                        (
                            "fs_document_type_matrix",
                            f"document {doc.id}: document_type {doc.document_type!r} allows source_authority {rule.source_authorities}, found {doc.source_authority!r}.",
                        )
                    )
        owner = entities.get(doc.entity_id)
        if owner is not None and doc.source_class == "EXTERNAL" and (
            owner.role != "source" or owner.category not in EXTERNAL_PUBLISHER_CATEGORIES
        ):
            issues.append(
                ("fs_document_type_matrix", f"document {doc.id} is EXTERNAL but its owner {owner.id} is not an external publisher (role source, comparator/press/specialist_publication).")
            )
        if owner is not None and doc.source_class == "REGULATORY_PUBLIC" and owner.category not in AUTHORITY_CATEGORIES:
            issues.append(
                ("fs_document_type_matrix", f"document {doc.id} is REGULATORY_PUBLIC but its owner {owner.id} is not a competent public authority (an authority is never EXTERNAL and vice versa).")
            )
        # H-5: temporal coherence
        if doc.retrieved_at is not None and manifest.as_of is not None and doc.retrieved_at > manifest.as_of:
            issues.append(("fs_capture_window", f"H-5: document {doc.id} was retrieved {doc.retrieved_at}, after as_of {manifest.as_of}."))
        if doc.retrieved_at is not None:
            stale_by_date = doc.valid_until is not None and doc.valid_until < doc.retrieved_at
            if stale_by_date != (doc.document_status == "superseded"):
                issues.append(
                    (
                        "fs_superseded_consistency",
                        f"H-5: document {doc.id}: 'superseded' iff valid_until < retrieved_at (status {doc.document_status!r}, "
                        f"valid_until {doc.valid_until}, retrieved_at {doc.retrieved_at}).",
                    )
                )
        # H-11: excerpt cap (a 'mixed' document is capped as a whole: the verbatim part is not separable in the model)
        if doc.representation_kind in {"excerpt", "mixed"} and word_count(doc.content) > cap:
            issues.append(
                ("fs_excerpt_cap", f"H-11: document {doc.id} ({doc.representation_kind}) has {word_count(doc.content)} words; the cap is {cap}.")
            )
    retrieved = sorted(d.retrieved_at for d in dataset.documents if d.retrieved_at is not None)
    if retrieved and (retrieved[-1] - retrieved[0]).days > window:
        issues.append(("fs_capture_window", f"H-5: retrieved_at spans {(retrieved[-1] - retrieved[0]).days} days (window {window})."))
    if completeness and manifest.as_of is None:
        issues.append(("fs_capture_window", "as_of is required before freeze (16, 24.8)."))
    # duplicate content: shared group text across entities is allowed and reported; a duplicate inside one
    # owner, or among EXTERNAL documents, is a duplicate page (18.5, protocol 3).
    by_hash: dict[str, list[Document]] = defaultdict(list)
    for doc in dataset.documents:
        if doc.content_sha256 is not None:
            by_hash[doc.content_sha256].append(doc)
    for digest, docs in by_hash.items():
        if len(docs) < 2:
            continue
        owners = Counter(d.entity_id for d in docs)
        if any(n > 1 for n in owners.values()):
            issues.append(("fs_duplicate_content", f"documents {sorted(d.id for d in docs)} share content_sha256 {digest[:12]} under one owner."))
        elif any(d.source_class == "EXTERNAL" for d in docs):
            issues.append(("fs_duplicate_content", f"EXTERNAL documents {sorted(d.id for d in docs)} share content_sha256 {digest[:12]} (duplicate page, protocol 3)."))
    return issues


def _slot_issues(dataset: Dataset, manifest: DatasetManifest, completeness: bool) -> list[Issue]:
    issues: list[Issue] = []
    slots = {s.slot: s for s in manifest.required_document_slots}
    entities = {e.id: e for e in dataset.entities}
    documents = {d.id: d for d in dataset.documents}
    scope_class = {"subject": "OFFICIAL", "sector": "REGULATORY_PUBLIC", "external": "EXTERNAL"}
    for attempt in dataset.capture_attempts:
        spec = slots.get(attempt.slot)
        if spec is None:
            issues.append(("fs_capture_slot", f"CaptureAttempt {attempt.id} names slot {attempt.slot!r}, which is not pre-registered."))
            continue
        owner = entities.get(attempt.entity_id)
        if owner is not None:
            if spec.scope == "subject" and owner.role != "subject":
                issues.append(("fs_capture_slot", f"CaptureAttempt {attempt.id}: slot {attempt.slot!r} is a subject slot but {owner.id} is a source."))
            if spec.scope != "subject" and owner.role != "source":
                issues.append(("fs_capture_slot", f"CaptureAttempt {attempt.id}: slot {attempt.slot!r} is a {spec.scope} slot but {owner.id} is a subject."))
        if attempt.document_id is not None and attempt.document_id in documents:
            doc = documents[attempt.document_id]
            if doc.document_type is not None and doc.document_type != spec.document_type:
                issues.append(
                    (
                        "fs_capture_slot",
                        f"CaptureAttempt {attempt.id}: document {doc.id} has document_type {doc.document_type!r} but slot "
                        f"{attempt.slot!r} requires {spec.document_type!r} (slot matrix 7, criterion 2).",
                    )
                )
            if doc.source_class is not None and doc.source_class != scope_class[spec.scope]:
                issues.append(
                    ("fs_capture_slot", f"CaptureAttempt {attempt.id}: document {doc.id} is {doc.source_class} but slot {attempt.slot!r} holds {scope_class[spec.scope]} documents.")
                )
    if not completeness:
        return issues
    # --- completeness: H-2 slot resolution (a document or a CaptureAttempt), sector minima, orphan documents
    for entity_id, slot in unresolved_slots(dataset, required_slot_pairs(dataset, manifest)):
        issues.append(
            ("fs_slot_unresolved", f"H-2: mandatory slot {slot!r} of {entity_id} resolves to neither a document nor a CaptureAttempt (construction error).")
        )
    ok_by_slot = Counter(a.slot for a in dataset.capture_attempts if a.outcome == "ok")
    for spec in manifest.required_document_slots:
        if spec.scope == "sector" and ok_by_slot[spec.slot] < spec.min_documents:
            issues.append(
                ("fs_slot_unresolved", f"sector slot {spec.slot!r} holds {ok_by_slot[spec.slot]} captured document(s); the minimum is {spec.min_documents} (slot matrix 3).")
            )
    linked = {a.document_id for a in dataset.capture_attempts if a.outcome in CAPTURE_OUTCOMES_WITH_DOCUMENT and a.document_id}
    for doc in dataset.documents:
        if doc.id not in linked:
            issues.append(("fs_orphan_document", f"document {doc.id} is linked by no CaptureAttempt (capture provenance, 17, 24.3)."))
    # Every captured document was found through a logged candidate (18.3 rule 2, 18.6 step 5): the candidate log keeps
    # rejections, and a document that was never a logged candidate cannot show it was not chosen for what it says.
    included = {(c.entity_id, c.url) for c in dataset.candidates if c.decision == "include" and c.url}
    included_urls = {url for _, url in included}
    for doc in dataset.documents:
        urls = {u for u in (doc.url, doc.final_url) if u}
        found = (
            bool(urls & included_urls)
            if doc.source_class == "EXTERNAL"
            else any((doc.entity_id, u) in included for u in urls)
        )
        if not found:
            issues.append(("fs_candidate_log", f"document {doc.id} ({doc.url}) has no 'include' record in the candidate log (18.3, 18.6)."))
    return issues


# ---------------------------------------------------------------------------
# chunks
# ---------------------------------------------------------------------------


def _chunk_issues(dataset: Dataset, manifest: DatasetManifest, completeness: bool) -> list[Issue]:
    issues: list[Issue] = []
    documents = {d.id: d for d in dataset.documents}
    max_words = manifest.chunk_limits.max_words if manifest.chunk_limits else int(_threshold(manifest, "max_chunk_words"))
    lint_reviewed = {
        record_id
        for entry in dataset.review_log
        if entry.kind == "lint_review" and entry.layer == "chunks"
        for record_id in entry.record_ids
    }
    for chunk in dataset.chunks:
        doc = documents.get(chunk.document_id)
        if chunk.char_start is None or chunk.char_end is None:
            issues.append(("fs_chunk_offsets", f"H-6: chunk {chunk.id} has no char_start/char_end (required for FS, 24.4)."))
        elif doc is not None:
            if chunk.char_end > len(doc.content):
                issues.append(("fs_chunk_offsets", f"H-6: chunk {chunk.id} ends at {chunk.char_end}, beyond its document ({len(doc.content)} characters)."))
            elif doc.content[chunk.char_start : chunk.char_end] != chunk.text:
                issues.append(("fs_chunk_offsets", f"H-6: chunk {chunk.id}: content[{chunk.char_start}:{chunk.char_end}] is not the chunk text."))
        if word_count(chunk.text) > max_words:
            issues.append(("fs_chunk_size", f"H-13: chunk {chunk.id} has {word_count(chunk.text)} words (maximum {max_words})."))
        if completeness and chunk.id not in lint_reviewed:
            issues.append(("fs_lint_review", f"H-13: chunk {chunk.id} has no lint_review entry (the lint must be reviewed for 100 % of chunks)."))
    # chunk overlap inside one document would make two chunks share evidence: reported as an issue, never merged
    by_doc: dict[str, list] = defaultdict(list)
    for chunk in dataset.chunks:
        if chunk.char_start is not None and chunk.char_end is not None:
            by_doc[chunk.document_id].append(chunk)
    for doc_id, chunks in by_doc.items():
        ordered = sorted(chunks, key=lambda c: (c.char_start, c.char_end, c.id))
        for left, right in zip(ordered, ordered[1:]):
            if right.char_start < left.char_end:
                issues.append(("fs_chunk_overlap", f"chunks {left.id} and {right.id} of document {doc_id} overlap (a span is annotated once)."))
    return issues


def lint_report(dataset: Dataset, manifest: DatasetManifest) -> dict[str, list[str]]:
    """Chunk id -> lint flags, for every chunk that has at least one (a report; never an auto-fix)."""
    max_words = manifest.chunk_limits.max_words if manifest.chunk_limits else int(_threshold(manifest, "max_chunk_words"))
    out = {c.id: lint_chunk(c, max_words=max_words) for c in dataset.chunks}
    return {chunk_id: flags for chunk_id, flags in out.items() if flags}


# ---------------------------------------------------------------------------
# annotations, conflicts, provenance
# ---------------------------------------------------------------------------


def _annotation_key_subject(dataset: Dataset):
    entities = {e.id: e for e in dataset.entities}
    chunks = {c.id: c for c in dataset.chunks}
    documents = {d.id: d for d in dataset.documents}

    def attrib(annotation):
        chunk = chunks.get(annotation.chunk_id)
        doc = documents.get(chunk.document_id) if chunk else None
        owner = entities.get(doc.entity_id) if doc else None
        if owner is None:
            return None
        try:
            return attributed_subject(annotation, owner, entities)
        except SubjectAttributionError:
            return None

    return attrib, chunks, documents


def _annotation_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    issues: list[Issue] = []
    chunks = {c.id: c for c in dataset.chunks}
    attrib, _, _ = _annotation_key_subject(dataset)
    seen: dict[tuple, str] = {}
    for ann in dataset.evidence_annotations:
        chunk = chunks.get(ann.chunk_id)
        if ann.evidence_polarity == "conditional":
            if not ann.condition_text or not ann.condition_text.strip():
                issues.append(("fs_condition_text", f"H-6 / D-8: annotation {ann.id} is 'conditional' but has no condition_text."))
            elif chunk is not None and ann.condition_text not in chunk.text:
                issues.append(("fs_condition_text", f"H-6: annotation {ann.id}: condition_text is not a substring of chunk {ann.chunk_id}."))
        elif ann.evidence_polarity == "exists":
            if ann.condition_text is not None:
                issues.append(("fs_condition_text", f"D-8: annotation {ann.id} is 'exists' and must not carry a condition_text (an unconditional statement has none)."))
        elif ann.condition_text is not None and chunk is not None and ann.condition_text not in chunk.text:
            issues.append(("fs_condition_text", f"H-6: annotation {ann.id}: condition_text is not a substring of chunk {ann.chunk_id}."))
        key = (
            ann.chunk_id,
            ann.information_need_id,
            ann.dimension,
            attrib(ann),
            normalise_product_label(ann.product_label) if ann.product_label else None,
        )
        if key in seen:
            issues.append(
                (
                    "fs_duplicate_annotation",
                    f"annotations {seen[key]} and {ann.id} judge the same (chunk, need, dimension, subject, product): one judgment per key (24.9.2 item 5).",
                )
            )
        else:
            seen[key] = ann.id
    return issues


def _interval_disjoint(a: Document, b: Document) -> bool:
    """Validity intervals that are both **stated** and disjoint (12.6). A missing bound is open-ended."""
    if a.valid_until is not None and b.valid_from is not None and a.valid_until < b.valid_from:
        return True
    if b.valid_until is not None and a.valid_from is not None and b.valid_until < a.valid_from:
        return True
    return False


def _conflict_issues(dataset: Dataset, manifest: DatasetManifest, completeness: bool) -> list[Issue]:
    issues: list[Issue] = []
    annotations = {a.id: a for a in dataset.evidence_annotations}
    attrib, chunks, documents = _annotation_key_subject(dataset)
    ids = Counter(c.id for c in dataset.source_conflicts)
    for conflict_id, count in ids.items():
        if count > 1:
            issues.append(("fs_conflict", f"duplicate SourceConflict id {conflict_id!r}."))
    covered: set[str] = set()
    for conflict in dataset.source_conflicts:
        linked = []
        for annotation_id in conflict.annotation_ids:
            ann = annotations.get(annotation_id)
            if ann is None:
                issues.append(("fs_conflict", f"SourceConflict {conflict.id} references unknown annotation {annotation_id!r}."))
            else:
                linked.append(ann)
        if len(linked) != len(conflict.annotation_ids):
            continue
        covered.update(conflict.annotation_ids)
        if any(a.information_need_id != conflict.information_need_id or a.dimension != conflict.dimension for a in linked):
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: every linked annotation must share the need and dimension of the record."))
        if any(attrib(a) != conflict.subject_entity_id for a in linked):
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: every linked annotation must have attrib(a) = {conflict.subject_entity_id}."))
        docs = [documents.get(chunks[a.chunk_id].document_id) for a in linked if a.chunk_id in chunks]
        if len(docs) != len(linked) or any(d is None for d in docs):
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: a linked annotation's chunk or document cannot be resolved."))
            continue
        if len({d.id for d in docs}) < 2:
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: the linked annotations must come from at least two distinct documents."))
        polarities = [a.evidence_polarity for a in linked]
        if conflict.condition_relation == "both_unconditional" and "conditional" in polarities:
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: 'both_unconditional' requires that no linked annotation is conditional."))
        if conflict.condition_relation == "equivalent" and any(p != "conditional" for p in polarities):
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: 'equivalent' requires every linked annotation to be conditional."))
        if "conditional" in polarities and any(p != "conditional" for p in polarities) and conflict.condition_relation != "different":
            issues.append(("fs_conflict", f"SourceConflict {conflict.id}: a mix of conditional and other polarities requires condition_relation 'different'."))
        # same-basis versus apparent disagreement (12.6, 24.10 validation 3, 4)
        products = {normalise_product_label(a.product_label) if a.product_label else None for a in linked}
        scopes = {a.evidence_scope for a in linked}
        disjoint = any(_interval_disjoint(x, y) for i, x in enumerate(docs) for y in docs[i + 1 :])
        same_basis = len(products) == 1 and len(scopes) == 1 and conflict.condition_relation != "different" and not disjoint
        if not same_basis:
            if len(products) > 1:
                expected = "different_product"
            elif conflict.condition_relation == "different":
                expected = "different_condition"
            elif disjoint:
                expected = "temporal_difference"
            else:
                issues.append(
                    ("fs_conflict", f"SourceConflict {conflict.id} is not same-basis and none of the three rules of 24.10 (product, condition, validity) determines its explanation (scopes {sorted(scopes)}).")
                )
                continue
            if conflict.likely_explanation != expected:
                issues.append(("fs_conflict", f"SourceConflict {conflict.id}: not same-basis, so likely_explanation is determined: expected {expected!r}, found {conflict.likely_explanation!r} (24.10)."))
    if completeness:
        issues.extend(_unrecorded_conflict_issues(dataset, covered))
    return issues


def candidate_conflicts(dataset: Dataset) -> list[tuple[str, str]]:
    """Pairs of annotation ids that **definitionally** contradict each other on the same basis: same need,
    dimension, attributed subject, product and scope, opposite unconditional polarity (``exists`` against
    ``absent``), different documents, validity intervals not stated-and-disjoint, neither document superseded.
    Not a verdict (12.6: a conflict is not a falsehood): a list of pairs a SourceConflict must cover (H-12).
    "Incompatible values" with equal polarity needs a judgment and is recorded by the annotator, not detected here."""
    attrib, chunks, documents = _annotation_key_subject(dataset)
    groups: dict[tuple, list] = defaultdict(list)
    for ann in dataset.evidence_annotations:
        subject = attrib(ann)
        chunk = chunks.get(ann.chunk_id)
        doc = documents.get(chunk.document_id) if chunk else None
        if subject is None or doc is None or ann.evidence_type == "noise":
            continue
        if ann.evidence_scope not in {"property", "product"} or ann.evidence_polarity not in {"exists", "absent"}:
            continue
        product = normalise_product_label(ann.product_label) if ann.product_label else None
        groups[(ann.information_need_id, ann.dimension, subject, product, ann.evidence_scope)].append((ann, doc))
    pairs: list[tuple[str, str]] = []
    for members in groups.values():
        for i, (a, da) in enumerate(members):
            for b, db in members[i + 1 :]:
                if {a.evidence_polarity, b.evidence_polarity} != {"exists", "absent"}:
                    continue
                if da.id == db.id or da.document_status == "superseded" or db.document_status == "superseded":
                    continue
                if _interval_disjoint(da, db):
                    continue
                pairs.append(tuple(sorted((a.id, b.id))))
    return sorted(set(pairs))


def _unrecorded_conflict_issues(dataset: Dataset, covered: set[str]) -> list[Issue]:
    recorded = [set(c.annotation_ids) for c in dataset.source_conflicts]
    issues: list[Issue] = []
    for a, b in candidate_conflicts(dataset):
        if not any({a, b} <= ids for ids in recorded):
            issues.append(("fs_unrecorded_conflict", f"H-12: annotations {a} and {b} contradict each other on the same basis and no SourceConflict links them."))
    return issues


def _provenance_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    issues: list[Issue] = []
    if manifest.annotation_basis is None:
        issues.append(("fs_provenance", "H-8: annotation_basis is not declared ('not_recorded' is allowed, silence is not)."))
    for layer in REQUIRED_PROVENANCE_LAYERS:
        if layer not in manifest.record_provenance:
            issues.append(("fs_provenance", f"H-8: record_provenance does not declare layer {layer!r}."))
    layer_ids = {
        "entities": [e.id for e in dataset.entities],
        "documents": [d.id for d in dataset.documents],
        "chunks": [c.id for c in dataset.chunks],
        "information_needs": [n.id for n in dataset.information_needs],
        "queries": [q.id for q in dataset.queries],
        "evidence_annotations": [a.id for a in dataset.evidence_annotations],
    }
    known_ids = {layer: set(ids) for layer, ids in layer_ids.items()}
    reviewed: dict[str, set[str]] = defaultdict(set)
    review_ids = Counter(e.id for e in dataset.review_log)
    for entry_id, count in review_ids.items():
        if count > 1:
            issues.append(("fs_review_log", f"duplicate review-log id {entry_id!r}."))
    for entry in dataset.review_log:
        unknown = [r for r in entry.record_ids if r not in known_ids.get(entry.layer, set())]
        if unknown:
            issues.append(("fs_review_log", f"review entry {entry.id} references unknown {entry.layer} record(s) {unknown}."))
        if entry.kind == "annotation_review":
            reviewed[entry.layer].update(entry.record_ids)
    for ann in dataset.evidence_annotations:
        basis = ann.annotation_basis or manifest.annotation_basis
        if basis == "llm_drafted_human_reviewed" and ann.id not in reviewed["evidence_annotations"]:
            issues.append(("fs_provenance", f"H-8: annotation {ann.id} is 'llm_drafted_human_reviewed' but no annotation_review entry covers it."))
    for layer in REQUIRED_PROVENANCE_LAYERS:
        if manifest.record_provenance.get(layer) == "llm_drafted_human_reviewed":  # type: ignore[call-overload]
            for record_id in layer_ids[layer]:
                if record_id not in reviewed[layer]:
                    issues.append(("fs_provenance", f"H-8: {layer} record {record_id} is declared 'llm_drafted_human_reviewed' but no review entry covers it."))
    return issues


def _verification_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    """H-9: every document that contributes a chunk of grade >= 2 is ``verified_against_raw``."""
    try:
        derived = DerivedRelevance(dataset)
    except DerivationError:
        return []  # subject attribution is reported by its own rule; the derivation is undefined until it holds
    floor = int(_threshold(manifest, "min_grade_requiring_raw_verification"))
    chunk_document = {c.id: c.document_id for c in dataset.chunks}
    needs = [n.id for n in dataset.information_needs]
    must_verify: dict[str, str] = {}
    for chunk_id, document_id in chunk_document.items():
        for need_id in needs:
            if derived.chunk_grade(chunk_id, need_id) >= floor:
                must_verify.setdefault(document_id, f"chunk {chunk_id} has grade >= {floor} for {need_id}")
    issues: list[Issue] = []
    documents = {d.id: d for d in dataset.documents}
    for document_id, reason in sorted(must_verify.items()):
        doc = documents.get(document_id)
        if doc is not None and doc.verification_status != "verified_against_raw":
            issues.append(("fs_verification", f"H-9: document {document_id} ({reason}) is {doc.verification_status!r}, not 'verified_against_raw'."))
    return issues


def _s2_evidence_issues(dataset: Dataset) -> list[Issue]:
    """A ``states_not_offered`` capture links a page that **states** the product is not offered; that
    statement must be annotated (``absent``) so the S2 state is documented, not asserted (24.3)."""
    issues: list[Issue] = []
    chunks_by_doc: dict[str, set[str]] = defaultdict(set)
    for chunk in dataset.chunks:
        chunks_by_doc[chunk.document_id].add(chunk.id)
    absent_chunks = {a.chunk_id for a in dataset.evidence_annotations if a.evidence_polarity == "absent"}
    for attempt in dataset.capture_attempts:
        if attempt.outcome == "states_not_offered" and attempt.document_id is not None:
            if not (chunks_by_doc.get(attempt.document_id, set()) & absent_chunks):
                issues.append(("fs_states_not_offered", f"CaptureAttempt {attempt.id} is 'states_not_offered' but no 'absent' annotation documents the statement in {attempt.document_id}."))
    return issues


# ---------------------------------------------------------------------------
# H-10: external layer composition
# ---------------------------------------------------------------------------


def external_composition(dataset: Dataset) -> dict:
    """``N_docs``, ``N_chunks``, ``E_docs``, ``E_chunks`` and the per-publisher counts, computed from the
    repository records alone (18.6, protocol 9): every document and chunk counts in the denominator."""
    external_docs = {d.id: d for d in dataset.documents if d.source_class == "EXTERNAL"}
    per_publisher = Counter(d.entity_id for d in external_docs.values())
    entities = {e.id: e for e in dataset.entities}
    categories = sorted({entities[p].category for p in per_publisher if p in entities})
    return {
        "N_docs": len(dataset.documents),
        "N_chunks": len(dataset.chunks),
        "E_docs": len(external_docs),
        "E_chunks": sum(1 for c in dataset.chunks if c.document_id in external_docs),
        "per_publisher": dict(sorted(per_publisher.items())),
        "publisher_categories": categories,
    }


def _external_issues(dataset: Dataset, manifest: DatasetManifest) -> list[Issue]:
    issues: list[Issue] = []
    limits = manifest.external_share_limits
    if limits is None:
        return issues
    c = external_composition(dataset)
    doc_limit = Fraction(str(limits.max_documents))
    chunk_limit = Fraction(str(limits.max_chunks))
    if c["E_docs"] > doc_limit * c["N_docs"]:  # integer-exact: E <= (num/den) N <=> E * den <= N * num
        issues.append(("fs_external_limits", f"H-10: E_docs {c['E_docs']} exceeds {limits.max_documents:.0%} of N_docs {c['N_docs']} (5 x E_docs <= N_docs)."))
    if c["E_chunks"] > chunk_limit * c["N_chunks"]:
        issues.append(("fs_external_limits", f"H-10: E_chunks {c['E_chunks']} exceeds {limits.max_chunks:.0%} of N_chunks {c['N_chunks']} (5 x E_chunks <= N_chunks)."))
    for publisher, count in c["per_publisher"].items():
        if count > limits.max_per_publisher:
            issues.append(("fs_external_limits", f"H-10: publisher {publisher} owns {count} documents (maximum {limits.max_per_publisher})."))
    publishers = len(c["per_publisher"])
    low, high = int(_threshold(manifest, "external_min_publishers")), int(_threshold(manifest, "external_max_publishers"))
    if not low <= publishers <= high:
        issues.append(("fs_external_limits", f"H-10: {publishers} external publisher(s); D-17 requires {low} to {high}."))
    missing = sorted(set(EXTERNAL_PUBLISHER_CATEGORIES) - set(c["publisher_categories"]))
    if missing:
        issues.append(("fs_external_limits", f"H-10: no external publisher of category {missing} (one comparator, one press outlet and one specialist publication are required)."))
    return issues


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------


def fs_issues(dataset: Dataset, manifest: DatasetManifest, *, completeness: bool | None = None) -> list[Issue]:
    """Every Financial Services rule violated by ``dataset``; ``[]`` for a manifest that is not an FS profile.

    ``completeness`` defaults to *the manifest says the build is finished* (status ``freeze_candidate`` or
    ``frozen``); pass ``True`` for the freeze-readiness report and ``False`` to inspect only the structural tier.
    """
    if not manifest.is_financial_services_profile:
        return []
    if completeness is None:
        completeness = manifest.status in _FREEZE_STATUSES
    issues: list[Issue] = []
    issues += _manifest_issues(dataset, manifest)
    issues += _entity_need_query_issues(dataset, manifest)
    issues += _document_issues(dataset, manifest, completeness)
    issues += _slot_issues(dataset, manifest, completeness)
    issues += _chunk_issues(dataset, manifest, completeness)
    issues += _annotation_issues(dataset, manifest)
    issues += _conflict_issues(dataset, manifest, completeness)
    issues += _provenance_issues(dataset, manifest)
    issues += _verification_issues(dataset, manifest)
    if completeness:
        issues += _s2_evidence_issues(dataset)
        if manifest.construction_stage != "pilot":
            issues += _external_issues(dataset, manifest)
    return issues
