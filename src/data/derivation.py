"""Derived relevance for Financial Services v0.4.0 (specification 10.3, 13.2, 14.2; D-4, D-6, D-7).

Entity x need relevance is NOT stored: chunk grade, document relevance and entity
support are deterministic functions of the stored ``EvidenceAnnotation`` records.
This module implements exactly the rule closed in the specification and nothing
else: ``g(c,n)``, ``g_e(c,n)``, ``D(d,n)``, ``S(e,n)`` and ``absent_stated(e,n)``.
It does **not** implement ``support_status`` (it needs ``CaptureAttempt``, which is
not implemented), the derived-support balance checks, or any retrieval.

Guarantees (specification 14.2, "Determinism guarantees"):

* pure function of each annotation's need, type, strength, relevance, scope,
  polarity and ``subject_entity_id``, of the owner's role and of the document's
  ``document_status`` - nothing else is read (not the rationale, the annotation
  basis, the order or the ids);
* the maximum over an empty set is 0;
* an annotation contributes to ``S(e,n)`` only if its **attributed subject** is
  ``e``: the grade of a chunk (a maximum over *all* its annotations) is never used
  to attribute support, so one entity's annotation cannot raise another entity's
  support even on the same chunk;
* the function is defined only on a dataset whose subject attribution is valid
  (``attribution_issues`` is empty); ``DerivedRelevance`` refuses to build otherwise.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from data.capture import failed_capture_slots
from data.loader import Dataset
from data.models import CaptureAttempt, Entity, EvidenceAnnotation
from data.textnorm import pre1_tokens

#: Identifier of the rule implemented here; reported with every derived value.
GRADE_RULE_VERSION = "grade-v1"

_STRENGTH_SCORE = {"high": 3, "medium": 2, "low": 1}
_RELEVANCE_SCORE = {"high": 3, "medium": 2, "low": 1, "none": 0}

#: Scopes that can carry a subject (10.3) ...
_SUBJECT_SCOPES = frozenset({"property", "product", "brand"})
#: ... and, of those, the only ones that can ever be entity support (14.2).
_SUPPORT_SCOPES = frozenset({"property", "product"})
#: Polarities that count as support. ``absent`` is relevant to the need but is
#: never support; ``typical`` cannot pair with property/product.
_AFFIRMATIVE = frozenset({"exists", "conditional"})


class SubjectAttributionError(ValueError):
    """An annotation violates the subject-attribution table of specification 10.3."""


class DerivationError(ValueError):
    """The derivation is defined only on a valid dataset; carries every problem found."""

    def __init__(self, problems: list[tuple[str, str]]) -> None:
        self.problems = problems
        super().__init__(
            "Derived relevance is undefined on an invalid dataset:\n"
            + "\n".join(f"- {ann_id}: {message}" for ann_id, message in problems)
        )


def annotation_base(annotation: EvidenceAnnotation) -> int:
    """``base(a)``: evidence -> min(strength, relevance); claim/inference -> min(1,
    relevance); noise -> 0 (13.2)."""
    relevance = _RELEVANCE_SCORE[annotation.relevance]
    if annotation.evidence_type == "evidence":
        return min(_STRENGTH_SCORE[annotation.evidence_strength], relevance)
    if annotation.evidence_type in {"claim", "inference"}:
        return min(1, relevance)
    return 0  # noise


def normalise_product_label(label: str) -> tuple[str, ...]:
    """The comparable form of a ``product_label`` (Financial Services 12.2): case, accents,
    punctuation and repeated whitespace ignored, "exactly as in 24.9.1" -- the ``PRE-1`` token
    sequence. Two labels are the same product iff their tuples are equal. Deterministic, and
    never inferred from outside the text. No alternative normalisation exists."""
    return tuple(pre1_tokens(label))


@dataclass(frozen=True)
class AnnotationFact:
    """What the Controlled Retrieval evaluator needs from ONE annotation (Controlled Retrieval
    Specification 12.9, finding F-1), exposed -- not recomputed -- from stored records.

    Every field is either stored on the annotation / its document or a deterministic function of
    them (``base`` is ``annotation_base``; ``subject`` is ``attributed_subject``; ``stale`` is
    ``document_status == 'superseded'``). Nothing here is a new judgment, and no value of ``g``,
    ``D``, ``S`` or ``absent_stated`` depends on this record type.
    """

    annotation_id: str
    chunk_id: str
    document_id: str
    need_id: str
    dimension: str
    evidence_type: str
    scope: str
    polarity: str
    base: int
    #: ``attrib(a)``: the attributed subject, or ``None`` for scopes that have no subject
    #: (sector, format, locality). For ``brand`` it is the subject; the evidence cell subject
    #: ``subj*(a)`` is this value only for scope property/product (specification 12.3).
    subject: str | None
    #: Document ``superseded`` at capture.
    stale: bool
    #: ``Document.source_class`` of the chunk's document (``None`` if the dataset does not record it).
    source_class: str | None
    #: Raw ``product_label`` as stored, and its ``normalise_product_label`` form (only if stored).
    product_label: str | None
    product_key: tuple[str, ...] | None


def attributed_subject(
    annotation: EvidenceAnnotation, owner: Entity, entities_by_id: dict[str, Entity]
) -> str | None:
    """``attrib(a)`` exactly as the table of specification 10.3.

    Returns the subject entity id, or ``None`` for scopes that have no subject
    (``sector``, ``format``, ``locality``). Raises ``SubjectAttributionError`` for
    every row the table marks invalid.
    """
    declared = annotation.subject_entity_id
    scope = annotation.evidence_scope

    if scope not in _SUBJECT_SCOPES:  # sector, format, locality
        if declared is not None:
            raise SubjectAttributionError(
                f"scope {scope!r} must not carry subject_entity_id (found {declared!r})."
            )
        return None

    if owner.role == "subject":
        if declared is None or declared == owner.id:
            return owner.id  # implicit (omitted) or redundant
        raise SubjectAttributionError(
            f"the owner {owner.id} is a subject, so subject_entity_id must be omitted or equal to the owner "
            f"(found {declared!r}): an entity's own page is never the source of another entity's offer."
        )

    # owner.role == "source": the field is required and must name a subject.
    if declared is None:
        raise SubjectAttributionError(
            f"the owner {owner.id} is a source and scope is {scope!r}: subject_entity_id is required."
        )
    subject = entities_by_id.get(declared)
    if subject is None:
        raise SubjectAttributionError(f"subject_entity_id {declared!r} does not reference an existing entity.")
    if subject.role != "subject":
        raise SubjectAttributionError(f"subject_entity_id {declared!r} references an entity whose role is not 'subject'.")
    return declared


def attribution_issues(dataset: Dataset) -> list[tuple[str, str]]:
    """``(annotation_id, message)`` for every annotation that violates 10.3.

    Annotations whose chunk, document or owner cannot be resolved are skipped
    here: referential integrity is reported by the other validation rules.
    """
    entities_by_id = {e.id: e for e in dataset.entities}
    chunks_by_id = {c.id: c for c in dataset.chunks}
    documents_by_id = {d.id: d for d in dataset.documents}
    problems: list[tuple[str, str]] = []
    for annotation in dataset.evidence_annotations:
        chunk = chunks_by_id.get(annotation.chunk_id)
        document = documents_by_id.get(chunk.document_id) if chunk else None
        owner = entities_by_id.get(document.entity_id) if document else None
        if owner is None:
            continue
        try:
            attributed_subject(annotation, owner, entities_by_id)
        except SubjectAttributionError as exc:
            problems.append((annotation.id, str(exc)))
    return problems


def product_label_issues(dataset: Dataset) -> list[tuple[str, str]]:
    """``(annotation_id, message)`` for every violation of the ``product_label`` rule of
    Financial Services 12.2: required **if and only if** ``evidence_scope = product`` (and a
    non-empty comparable label), absent for every other scope."""
    problems: list[tuple[str, str]] = []
    for annotation in dataset.evidence_annotations:
        label = annotation.product_label
        if annotation.evidence_scope == "product":
            if label is None:
                problems.append((annotation.id, "scope 'product' requires product_label."))
            elif not normalise_product_label(label):
                problems.append(
                    (annotation.id, f"product_label {label!r} has no comparable token after normalisation (PRE-1).")
                )
        elif label is not None:
            problems.append(
                (annotation.id, f"product_label must be absent when the scope is {annotation.evidence_scope!r}.")
            )
    return problems


class DerivedRelevance:
    """Read-only derivation over one in-memory dataset.

    ``DerivedRelevance(dataset)`` raises ``DerivationError`` if any annotation has
    an invalid subject attribution or an unresolvable chunk/document/owner.
    """

    rule_version = GRADE_RULE_VERSION

    def __init__(self, dataset: Dataset) -> None:
        entities_by_id = {e.id: e for e in dataset.entities}
        chunks_by_id = {c.id: c for c in dataset.chunks}
        documents_by_id = {d.id: d for d in dataset.documents}
        self._chunk_document = {c.id: c.document_id for c in dataset.chunks}
        self._stale = {d.id: d.document_status == "superseded" for d in dataset.documents}
        self._chunks_of_document: dict[str, list[str]] = {}
        for chunk in dataset.chunks:
            self._chunks_of_document.setdefault(chunk.document_id, []).append(chunk.id)

        # (chunk, need) -> [(base, attributed subject | None, affirmative support-scope?, absent-evidence?)]
        self._by_chunk_need: dict[tuple[str, str], list[tuple[int, str | None, bool, bool]]] = {}
        # Facts exposed to the evaluator (IP-3, F-1). Kept apart from ``_by_chunk_need`` on purpose:
        # g, D, S and absent_stated read only ``_by_chunk_need``, exactly as before.
        self._facts_by_need: dict[str, list[AnnotationFact]] = {}
        problems: list[tuple[str, str]] = []
        for annotation in dataset.evidence_annotations:
            chunk = chunks_by_id.get(annotation.chunk_id)
            document = documents_by_id.get(chunk.document_id) if chunk else None
            owner = entities_by_id.get(document.entity_id) if document else None
            if owner is None:
                problems.append((annotation.id, "its chunk, document or document owner cannot be resolved."))
                continue
            try:
                subject = attributed_subject(annotation, owner, entities_by_id)
            except SubjectAttributionError as exc:
                problems.append((annotation.id, str(exc)))
                continue
            base = annotation_base(annotation)
            supports = (
                subject is not None
                and annotation.evidence_scope in _SUPPORT_SCOPES
                and annotation.evidence_polarity in _AFFIRMATIVE
            )
            absent_evidence = (
                subject is not None
                and annotation.evidence_scope in _SUPPORT_SCOPES
                and annotation.evidence_type == "evidence"
                and annotation.evidence_polarity == "absent"
            )
            self._by_chunk_need.setdefault((annotation.chunk_id, annotation.information_need_id), []).append(
                (base, subject, supports, absent_evidence)
            )
            self._facts_by_need.setdefault(annotation.information_need_id, []).append(
                AnnotationFact(
                    annotation_id=annotation.id,
                    chunk_id=annotation.chunk_id,
                    document_id=document.id,
                    need_id=annotation.information_need_id,
                    dimension=annotation.dimension,
                    evidence_type=annotation.evidence_type,
                    scope=annotation.evidence_scope,
                    polarity=annotation.evidence_polarity,
                    base=base,
                    subject=subject,
                    stale=document.document_status == "superseded",
                    source_class=document.source_class,
                    product_label=annotation.product_label,
                    product_key=(
                        normalise_product_label(annotation.product_label)
                        if annotation.product_label is not None
                        else None
                    ),
                )
            )
        if problems:
            raise DerivationError(problems)
        self._chunk_ids = [c.id for c in dataset.chunks]

    # -- chunk level -----------------------------------------------------------

    def _is_stale(self, chunk_id: str) -> bool:
        return self._stale.get(self._chunk_document.get(chunk_id, ""), False)

    def chunk_grade(self, chunk_id: str, need_id: str) -> int:
        """``g(c,n)``: need-level grade, the maximum ``base`` over **all** the chunk's
        annotations for the need (any subject); 0 if stale or unannotated."""
        if self._is_stale(chunk_id):
            return 0
        return max((base for base, *_ in self._by_chunk_need.get((chunk_id, need_id), [])), default=0)

    def entity_chunk_grade(self, chunk_id: str, need_id: str, entity_id: str) -> int:
        """``g_e(c,n)``: the maximum ``base`` over **only** the chunk's annotations whose
        attributed subject is ``entity_id`` (scope property/product, affirmative
        polarity); 0 if stale or none."""
        if self._is_stale(chunk_id):
            return 0
        return max(
            (
                base
                for base, subject, supports, _ in self._by_chunk_need.get((chunk_id, need_id), [])
                if supports and subject == entity_id
            ),
            default=0,
        )

    # -- document / entity level -------------------------------------------------

    def document_relevance(self, document_id: str, need_id: str) -> int:
        """``D(d,n)``: the maximum ``g`` over the document's chunks (relevant iff >= 2)."""
        return max((self.chunk_grade(c, need_id) for c in self._chunks_of_document.get(document_id, [])), default=0)

    def entity_support(self, entity_id: str, need_id: str) -> int:
        """``S(e,n)``: the maximum ``g_e`` over all chunks; 0 if nothing contributes."""
        return max((self.entity_chunk_grade(c, need_id, entity_id) for c in self._chunk_ids), default=0)

    def absent_stated(self, entity_id: str, need_id: str) -> bool:
        """``absent_stated(e,n)``: a non-stale chunk has an ``evidence``-type, ``absent``
        annotation for the need whose attributed subject is ``entity_id`` (scope
        property/product) and whose ``base`` is >= 2."""
        for chunk_id in self._chunk_ids:
            if self._is_stale(chunk_id):
                continue
            for base, subject, _supports, absent_evidence in self._by_chunk_need.get((chunk_id, need_id), []):
                if absent_evidence and subject == entity_id and base >= 2:
                    return True
        return False

    def support_status(
        self,
        entity_id: str,
        need_id: str,
        capture_attempts: Iterable[CaptureAttempt],
        slot_needs: Mapping[str, Collection[str]] | None = None,
    ) -> str:
        """Derived ``support_status(e,n)``, applied in this order (Financial Services 15):
        (1) ``supported`` if ``S(e,n) >= 2``; (2) else ``absent_stated`` if ``absent_stated(e,n)``;
        (3) else ``source_unretrieved`` if a failed ``CaptureAttempt`` exists for a slot that
        serves ``n``; (4) else ``not_in_corpus`` (this includes ``S(e,n) = 1``: weak support).

        ``capture_attempts`` has no default: omitting it must be a conscious act (pass ``()`` only when the dataset has no
        CaptureAttempt layer), never a silent "no capture failed". ``slot_needs`` (slot -> needs it serves) is required only when a
        failed capture exists for the entity; see ``data.capture.failed_capture_slots``."""
        if self.entity_support(entity_id, need_id) >= 2:
            return "supported"
        if self.absent_stated(entity_id, need_id):
            return "absent_stated"
        if failed_capture_slots(entity_id, need_id, capture_attempts, slot_needs):
            return "source_unretrieved"
        return "not_in_corpus"

    def relevant_chunks(self, need_id: str, threshold: int = 2) -> list[str]:
        """``R_t(n)``: ids of the chunks whose need-level grade is >= ``threshold``."""
        return [c for c in self._chunk_ids if self.chunk_grade(c, need_id) >= threshold]

    # -- evaluator access (IP-3, specification 12.9) ------------------------------

    def annotation_facts(self, need_id: str) -> list[AnnotationFact]:
        """Every annotation of ``need_id`` with the attributes Evidence Recall needs
        (dimension, subject, polarity, scope, base, stale, source class, product label).
        Read-only information already stored; the order is that of the dataset's annotations.
        Adds no rule: ``g``, ``D``, ``S`` and ``absent_stated`` are unchanged."""
        return list(self._facts_by_need.get(need_id, []))

    @property
    def chunk_ids(self) -> list[str]:
        """Ids of every chunk of the dataset, in dataset order (the whole corpus)."""
        return list(self._chunk_ids)


def derive_all_entity_support(dataset: Dataset, entity_ids: Iterable[str], need_ids: Iterable[str]) -> dict[tuple[str, str], int]:
    """``S(e,n)`` for every (entity, need) pair - the 10 x 5 support matrix. A convenience
    for reports and tests; it adds no rule."""
    derived = DerivedRelevance(dataset)
    needs = list(need_ids)
    return {(e, n): derived.entity_support(e, n) for e in entity_ids for n in needs}
