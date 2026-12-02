"""Core data models for the AI Search Diagnostic Lab.

Each model represents exactly one concept from the future pipeline
(Entity, Document, Chunk, InformationNeed, Query) and nothing else.
They do not know how to retrieve, rank, select evidence, build a
context window, or generate an answer — that responsibility belongs to
later phases. Keeping these models narrow and "dumb" is what keeps the
architecture modular; see docs/architecture.md for how they compose
into the full pipeline, and docs/data-model.md for how they relate to
each other.

Validation here is deliberately limited to what a single record can
tell you on its own (types, required fields, basic shape). Whether a
Document points at a real Entity, whether IDs are unique across the
whole dataset, etc. is a property of the *dataset*, not of one record
in isolation — that lives in data/validation.py.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

#: Where a Document's content is said to come from. Phase 1 does not
#: fetch or verify any of these — it only records the claimed type so
#: later phases (and a human reviewer) can weigh evidence accordingly.
SourceType = Literal[
    "official_website",
    "official_hotel_page",
    "public_directory",
    "editorial",
    "other_public_source",
]


#: Whether an Entity is a *subject* of the study (something an Answer
#: Engine could mention, cite or recommend — and that therefore receives
#: RelevanceLabels) or a *source* (a document-owning body that is NOT a
#: candidate for recommendation: e.g. a regulator or sector publisher).
#: v0.4.0 decision (Option A, "role=source"): documents that do not
#: legitimately belong to one concrete subject are attached to an entity
#: whose role is explicitly "source" — never to an invented/artificial
#: subject. See docs/methodology.md, "Entity role (subject vs source)".
EntityRole = Literal["subject", "source"]

#: v0.4.0 (specification 24.1): strata of the subject entities.
EntitySegment = Literal["large_incumbent", "other_domestic", "digital_challenger"]


class Entity(BaseModel):
    """A real-world actor in the dataset. A `subject` (the default, and
    the only kind in dataset v0.3.2) is something that could, in a
    future phase, be mentioned, cited, or recommended by an Answer
    Engine — hotels in v0.3.2, banks in v0.4.0. A `source` entity
    represents the *function* of a document-owning body (regulator,
    sector publisher) and is never a recommendation candidate.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'HOTEL_001'.")
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    location: str = Field(min_length=1)
    attributes: list[str] = Field(default_factory=list)
    role: EntityRole = Field(
        default="subject",
        description="'subject' (default; studied entity) or 'source' (regulatory/sectoral document owner).",
    )
    public_name: str | None = Field(default=None, description="Consumer-facing name, if different from `name`.")
    aliases: list[str] = Field(
        default_factory=list,
        description="Other strings under which the entity is named (legal/group/former names, legitimate "
        "variants). Used with `name` and `public_name` by the query entity-mention check.",
    )
    segment: EntitySegment | None = Field(
        default=None,
        description="v0.4.0 (specification 24.1): stratum of a subject for balance and analysis. Required for "
        "subjects of a Financial Services dataset (data.fs_rules); never present in frozen v0.3.2 records.",
    )
    parent_group: str | None = Field(
        default=None,
        description="v0.4.0 (specification 5.3): group label. null means 'no group relationship documented', "
        "which is NOT a statement of independence.",
    )


#: Coarse provenance class of a Document (v0.4.0 corpus policy). Orthogonal
#: to `source` (the finer SourceType): OFFICIAL = published by the subject
#: entity itself; REGULATORY_PUBLIC = regulators/public bodies (Banco de
#: Espana, CNMV, CNMC, BOE...); EXTERNAL = comparators, press and other
#: third parties. One class never implies the authority of another.
SourceClass = Literal["OFFICIAL", "REGULATORY_PUBLIC", "EXTERNAL"]

#: Operational authority of the source *for this experiment* — NOT a
#: universal ranking of truth (same framing as the evidence hierarchy in
#: docs/methodology.md). Deliberately separate from SourceClass: an EXTERNAL
#: source must never be assumed to carry official or regulatory authority.
SourceAuthority = Literal["primary_issuer", "primary_regulator", "secondary_editorial", "commercial_aggregator"]

#: Temporal state of the document as observed at capture time.
DocumentStatus = Literal["current", "superseded", "unknown"]

#: v0.4.0 (specification 9, D-11): the ten experimental document types.
DocumentType = Literal[
    "product_page",
    "fee_schedule",
    "conditions_document",
    "eligibility_requirements",
    "help_faq",
    "corporate_information",
    "regulatory_text",
    "consumer_guidance",
    "comparison_page",
    "editorial_article",
]

#: How the content of a document was obtained (specification 24.2).
AccessMethod = Literal["manual_copy", "agent_assisted_fetch", "pdf_extraction", "not_recorded"]

#: How ``Document.content`` relates to the captured source (specification 18.7, D-9).
RepresentationKind = Literal["excerpt", "paraphrase", "mixed"]

#: Whether the representation was checked against the raw source (specification 18.7, D-9; H-9).
VerificationStatus = Literal["verified_against_raw", "partially_verified", "unverified"]

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class Document(BaseModel):
    """One piece of source content about exactly one Entity.

    A Document is not itself a unit of retrieval in later phases — it
    exists so that Chunks (see below) can trace back to a coherent
    source with a stated provenance (`source`, `url`).
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'DOC_001'.")
    entity_id: str = Field(min_length=1, description="Must reference an existing Entity.id.")
    source: SourceType
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    url: str | None = Field(default=None, description="Metadata only in Phase 1 — never fetched or crawled.")
    metadata: dict = Field(default_factory=dict)

    # --- v0.4.0 capture provenance / temporal state. All optional so that
    # --- dataset v0.3.2 loads unchanged; a dataset manifest can REQUIRE them
    # --- through `require_document_provenance` (see data/manifest.py).
    source_class: SourceClass | None = None
    source_authority: SourceAuthority | None = None
    retrieved_at: date | None = Field(default=None, description="Date the document was captured (corpus snapshot).")
    content_sha256: str | None = Field(default=None, description="sha256 (hex) of the captured source content.")
    published_at: date | None = Field(default=None, description="Publication date, when the source states one.")
    valid_from: date | None = Field(default=None, description="Start of validity, only when the document states it.")
    valid_until: date | None = Field(default=None, description="End of validity, only when the document states it.")
    document_status: DocumentStatus | None = None

    # --- v0.4.0 Financial Services fields (specification 24.2). Optional so that dataset
    # --- v0.3.2 loads unchanged; ``data.fs_rules`` REQUIRES them for a Financial Services dataset (H-4).
    document_type: DocumentType | None = None
    final_url: str | None = Field(default=None, description="URL after redirects, when different from `url`.")
    data_as_of: date | None = Field(default=None, description="Reference date of the figures themselves.")
    source_version: str | None = Field(default=None, description="Version label stated by the source.")
    access_method: AccessMethod | None = None
    extraction_method: str | None = Field(default=None, description="Tool and version used to extract a PDF.")
    language: str | None = Field(default=None, min_length=2, max_length=5)
    representation_kind: RepresentationKind | None = None
    verification_status: VerificationStatus | None = None

    @model_validator(mode="after")
    def _check_capture_fields(self) -> "Document":
        if self.content_sha256 is not None and not _SHA256_RE.match(self.content_sha256):
            raise ValueError("content_sha256 must be 64 lowercase hex characters")
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValueError("valid_until must not be earlier than valid_from")
        return self


class Chunk(BaseModel):
    """The smallest unit of evidence a future retrieval step can return.

    `entity_id` is intentionally duplicated from the parent Document
    rather than derived by a join. Retrieval experiments in later
    phases need to map a retrieved chunk back to an Entity cheaply and
    directly; requiring a Document lookup for that on every retrieved
    chunk would leak an implementation detail of Phase 1 into every
    later phase. This is a deliberate denormalization, not an
    oversight — data/validation.py checks that it never drifts out of
    sync with the parent Document's entity_id.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'CHUNK_001'.")
    document_id: str = Field(min_length=1, description="Must reference an existing Document.id.")
    entity_id: str = Field(min_length=1, description="Must equal document.entity_id for document_id.")
    text: str = Field(min_length=1)
    metadata: dict = Field(default_factory=dict)
    char_start: int | None = Field(
        default=None, ge=0, description="v0.4.0 (specification 24.4): offset of the chunk in Document.content."
    )
    char_end: int | None = Field(default=None, ge=0, description="Exclusive end offset; content[start:end] == text.")

    @model_validator(mode="after")
    def _check_offsets(self) -> "Chunk":
        if (self.char_start is None) != (self.char_end is None):
            raise ValueError("char_start and char_end must be given together")
        if self.char_start is not None and self.char_end is not None and self.char_end <= self.char_start:
            raise ValueError("char_end must be greater than char_start")
        return self


#: v0.4.0 (specification 24.5).
ExpectedAnswerType = Literal[
    "entity_list_with_conditions", "comparison_across_entities", "criteria_list", "procedure_steps", "segment_offer"
]
NeedClass = Literal["standard", "control_low_discrimination"]

#: v0.4.0 (specification 7.1, 24.6): the one factor that varies across the three queries of a need.
VariationType = Literal["formal_question", "colloquial_situated", "keyword_telegraphic"]


class InformationNeed(BaseModel):
    """*Why* a user is searching — kept deliberately separate from the
    *words* they type (see Query). Multiple Queries can express the
    same Information Need in different language; that relationship is
    the reason this model exists as its own concept instead of being a
    field on Query. See docs/methodology.md.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'IN_001'.")
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    intent: str = Field(min_length=1)
    context: str = Field(min_length=1)
    constraints: list[str] = Field(default_factory=list)
    dimensions: list[str] = Field(
        default_factory=list,
        description="Semantic/research dimensions of the need — not keywords. See docs/methodology.md.",
    )
    expected_answer_type: ExpectedAnswerType | None = Field(
        default=None, description="v0.4.0 (specification 24.5): shape of a correct answer. Required for Financial Services."
    )
    need_class: NeedClass | None = Field(
        default=None,
        description="v0.4.0 (specification 24.5, 6.4): 'control_low_discrimination' exempts the need from the "
        "discrimination criteria (IN_104 only). Required for Financial Services.",
    )


class Query(BaseModel):
    """One linguistic formulation of an Information Need."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'Q_001'.")
    information_need_id: str = Field(min_length=1, description="Must reference an existing InformationNeed.id.")
    text: str = Field(min_length=1)
    language: str = Field(min_length=2, max_length=5, description="e.g. 'es', 'en'.")
    context: str = Field(min_length=1)
    variation_type: VariationType | None = Field(
        default=None, description="v0.4.0 (specification 24.6): required for Financial Services; never in v0.3.2."
    )


#: 0 = irrelevant, 1 = weakly relevant, 2 = relevant, 3 = highly relevant.
#: See docs/methodology.md, "Ground truth vs. derived label" for the
#: documented meaning of each point on this scale.
RelevanceScore = Literal[0, 1, 2, 3]


class RelevanceLabel(BaseModel):
    """A researcher-derived judgment of how well one Entity fits one
    InformationNeed, on the documented 0-3 scale above.

    This is explicitly a **derived label**, not ground truth: it is the
    implementing engineer's summary assessment after reading an
    entity's documents, not a fact any single document states
    verbatim. `basis` is fixed to "derived_label" so this can never be
    silently confused with an extracted fact in a later phase. See
    docs/methodology.md for the full ground-truth-vs-derived-label
    argument, and docs/data-model.md for why this exists as a
    separate model instead of a field on Entity or InformationNeed.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'REL_001'.")
    entity_id: str = Field(min_length=1, description="Must reference an existing Entity.id.")
    information_need_id: str = Field(min_length=1, description="Must reference an existing InformationNeed.id.")
    score: RelevanceScore
    basis: Literal["derived_label"] = "derived_label"
    rationale: str = Field(min_length=1, description="Why this score — should cite the grounding document(s).")


#: See docs/methodology.md, "Evidence, claim, inference, noise" for the
#: full definition of each value and worked examples from this corpus.
EvidenceType = Literal["evidence", "claim", "inference", "noise"]

#: How explicit/specific the supporting text is, independent of
#: whether the finding is positive or negative for the entity.
EvidenceStrength = Literal["high", "medium", "low"]

#: How topically relevant the chunk is to the (need, dimension) pair —
#: NOT whether it confirms or disconfirms fit. A chunk that explicitly
#: states a hotel LACKS meeting rooms is "high" relevance evidence for
#: meeting_facilities (it directly addresses the question), even
#: though it is a negative finding. Polarity is not modeled by this
#: field — see docs/methodology.md, "Relevance is not polarity."
EvidenceRelevance = Literal["high", "medium", "low", "none"]

#: WHO/WHAT the evidence is actually about — independent of how
#: confident we are in the source (that's `Document.metadata.
#: content_status`) and independent of whether the finding is
#: positive or negative (that's `evidence_polarity` below). Added in
#: the v0.3.1 Ground Truth Audit specifically to stop property-level
#: conclusions being drawn from brand- or format-level statements.
#: See docs/methodology.md, "Evidence scope" and "Evidence quality
#: hierarchy."
#:
#: v0.4.0 (Financial Services) extends the vocabulary WITHOUT renaming any
#: existing value, to keep comparability with v0.3.2. Meaning per domain:
#:   property — the entity ITSELF (a hotel in v0.3.2; a bank in v0.4.0)
#:   brand    — the chain/group/brand generally
#:   format   — a category/type of entity, not a specific one
#:   locality — a place (neighbourhood, city, region, branch area)
#:   product  — ONE specific product of the entity (e.g. a given account); a
#:              statement about a product is not a statement about the whole bank
#:   sector   — the market/sector or its regulation (not about any one entity)
#: See docs/methodology.md, "Evidence scope in Financial Services".
EvidenceScope = Literal["property", "brand", "format", "locality", "product", "sector"]

#: Whether the chunk asserts that something IS present ("exists"),
#: explicitly IS NOT present ("absent"), or describes what is
#: generally true of a brand/format/category/locality without
#: confirming it for this specific property ("typical"). A sentence
#: of the shape "hotels of this type usually offer X" is `typical`,
#: never `exists` — seeing this pattern and correcting it (EVID_005,
#: EVID_010, EVID_053, EVID_054) was the main trigger for adding this
#: field. `validate_dataset` enforces that `typical` can only pair
#: with a non-`property` scope — see docs/methodology.md.
#:
#: v0.4.0 adds "conditional": the text asserts that something exists ONLY
#: under stated conditions ("free if you domicile your payroll"). Rule
#: "conditional != exists": an unconditional presence claim must never be
#: inferred from a conditional one (analogous to "typical != exists").
EvidencePolarity = Literal["exists", "absent", "typical", "conditional"]

#: Who authored a record layer or an annotation. Recorded per dataset in the
#: manifest (`annotation_basis` for EvidenceAnnotations, `record_provenance`
#: for the other layers) and, optionally, per annotation.
#:   llm_drafted_human_reviewed — drafted by Claude Code, then reviewed by the
#:       project owner (declared by the owner for dataset v0.3.2's annotations)
#:   human / llm_drafted — as named
#:   not_recorded — the exact provenance is NOT documented. This is an honest
#:       "unknown": it is neither a claim that the record is human-authored nor
#:       that it is LLM-authored. Provenance is never inferred where no evidence
#:       of it exists.
AnnotationBasis = Literal["human", "llm_drafted_human_reviewed", "llm_drafted", "not_recorded"]


class EvidenceAnnotation(BaseModel):
    """One manually-authored judgment about what a single Chunk
    establishes with respect to one (InformationNeed, dimension) pair.

    This is the ground-truth layer Phase 2+ retrieval evaluation will
    actually score against — distinct from, and more granular than,
    the entity-level `RelevanceLabel` (suitability) layer. See
    docs/methodology.md, "Suitability vs. retrieval-relevance ground
    truth" for why both layers exist and neither replaces the other.

    `dimension` must be one of the *observable* dimensions for the
    given `information_need_id` (see `data.validation.DIMENSIONS_BY_NEED`)
    — abstract-outcome dimensions (e.g. IN_002's "disconnection") are
    never a valid target here, by design: they are not directly
    observable in text (see docs/methodology.md, "Evidence must be
    observable").
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable, globally unique identifier, e.g. 'EVID_001'.")
    chunk_id: str = Field(min_length=1, description="Must reference an existing Chunk.id.")
    information_need_id: str = Field(min_length=1, description="Must reference an existing InformationNeed.id.")
    dimension: str = Field(min_length=1, description="Must be an observable dimension for information_need_id.")
    evidence_type: EvidenceType
    evidence_scope: EvidenceScope
    evidence_polarity: EvidencePolarity
    evidence_strength: EvidenceStrength
    relevance: EvidenceRelevance
    annotation_basis: AnnotationBasis | None = Field(
        default=None,
        description="Optional per-annotation override of the dataset-level annotation_basis in the manifest.",
    )
    evidence_text: str = Field(
        min_length=1,
        description="Must be traceable to (a substring of) the chunk's text. May be a sub-span of the "
        "chunk, not necessarily the whole chunk — see docs/methodology.md, 'Annotation granularity.'",
    )
    rationale: str = Field(min_length=1)
    subject_entity_id: str | None = Field(
        default=None,
        description="v0.4.0 (specification 10.3, D-4): the subject entity the evidence is about. Omitted means "
        "'the document owner', but only when the owner is a subject and the scope is property/product/brand. "
        "Required for those scopes when the owner is a source; must be absent for sector/format/locality. "
        "The exact rules live in data.derivation.attributed_subject. Never present in frozen v0.3.2 records.",
    )
    condition_text: str | None = Field(
        default=None,
        description="v0.4.0 (specification 12.3, D-8, 24.7): the substring of the chunk that states the condition(s). "
        "Required for 'conditional'; forbidden for 'exists'; optional for 'absent' and 'typical'. "
        "Enforced by data.fs_rules for Financial Services datasets. Never present in frozen v0.3.2 records.",
    )
    product_label: str | None = Field(
        default=None,
        description="v0.4.0 (Financial Services specification 12.2, D-13): the product the evidence is about, as the "
        "annotated source writes it. Required if and only if evidence_scope is 'product' and absent for every other "
        "scope (enforced by data.validation for datasets declaring entity_level_relevance='derived'). Two labels are "
        "the same product when their PRE-1 token sequences are equal (data.derivation.normalise_product_label). "
        "No product model, registry or identifier exists. Never present in frozen v0.3.2 records.",
    )


#: Outcome of an attempt to capture the document of a pre-registered slot (Financial Services
#: specification 24.3, D-18). ``ok`` links a captured Document; ``states_not_offered`` links the
#: captured page that states the product is not offered (an S2 statement); every other value is a
#: failed capture (state S3, ``source_unretrieved``) with no document.
CaptureOutcome = Literal[
    "ok",
    "not_found",
    "blocked",
    "paywalled",
    "requires_login",
    "timeout",
    "js_unrenderable",
    "pdf_unextractable",
    "withdrawn",
    "states_not_offered",
]

#: Outcomes that link a captured Document (every other outcome has none).
CAPTURE_OUTCOMES_WITH_DOCUMENT = frozenset({"ok", "states_not_offered"})


class CaptureAttempt(BaseModel):
    """What happened when a pre-registered slot was captured (specification 24.3, D-18).

    Without it a source that could not be captured would silently vanish (survivorship
    bias): state S3 of the absence model (specification 15). A ``CaptureAttempt`` is about
    *web capture by the dataset constructor*, never about retrieval by any system. It is
    a record, not a score: the absence of a CaptureAttempt is never turned into a number.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable identifier, e.g. 'CAP_031'.")
    entity_id: str = Field(min_length=1, description="The intended owner of the slot's document.")
    slot: str = Field(min_length=1, description="The pre-registered slot (see the slot matrix).")
    attempted_at: date
    url_attempted: str | None = None
    outcome: CaptureOutcome
    document_id: str | None = Field(
        default=None,
        description="Required if outcome is 'ok'; allowed for 'states_not_offered' (the page that states the "
        "absence); forbidden for every failed-capture outcome.",
    )
    access_method: AccessMethod | None = None
    notes: str | None = Field(default=None, description="No secrets.")

    @model_validator(mode="after")
    def _check_document_link(self) -> "CaptureAttempt":
        if self.outcome == "ok" and self.document_id is None:
            raise ValueError("document_id is required when outcome is 'ok'")
        if self.outcome not in CAPTURE_OUTCOMES_WITH_DOCUMENT and self.document_id is not None:
            raise ValueError(
                f"document_id must be absent when outcome is {self.outcome!r} (a failed capture has no document)"
            )
        return self


# ---------------------------------------------------------------------------
# v0.4.0 Financial Services records that are not part of the v0.3.2 model
# ---------------------------------------------------------------------------

#: Specification 24.10 (D-13).
ConditionRelation = Literal["both_unconditional", "equivalent", "different"]
ConflictExplanation = Literal[
    "temporal_difference",
    "outdated_source",
    "different_product",
    "different_condition",
    "editorial_interpretation",
    "source_error",
    "unresolved",
]


class SourceConflict(BaseModel):
    """A stored disagreement between two sources about the same (need, dimension, subject)
    (specification 12.6, 24.10, D-13). Both sources stay in the corpus; the record neither
    removes, down-grades nor labels any of them false, and it never changes a grade. Authority
    is not truth: ``likely_explanation`` is an annotator's hypothesis, never a verdict."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="``CONF_###``.")
    information_need_id: str = Field(min_length=1)
    dimension: str = Field(min_length=1)
    subject_entity_id: str = Field(min_length=1, description="The entity both statements are about (= attrib).")
    annotation_ids: list[str] = Field(min_length=2, description="The linked EvidenceAnnotations (>= 2 documents).")
    condition_relation: ConditionRelation
    likely_explanation: ConflictExplanation = "unresolved"
    note: str | None = None

    @model_validator(mode="after")
    def _check_annotation_ids(self) -> "SourceConflict":
        if len(set(self.annotation_ids)) != len(self.annotation_ids):
            raise ValueError("annotation_ids must be distinct")
        return self


#: What a review-log entry attests (specification 19, D-23; protocol 18.5, 19.1, 27.1 H-8/H-9/H-13).
ReviewKind = Literal[
    "annotation_review",  # human review of an annotation batch (D-23)
    "lint_review",  # the condition-complete lint flags of a chunk were reviewed (11.4, H-13)
    "raw_verification",  # a representation was verified against the raw material (18.7, H-9)
    "double_annotation",  # an independent second pass (19.6)
    "adjudication",  # a disagreement was adjudicated and logged (19.6)
    "recapture_check",  # a recapture hash check (27.2, Q-Temporal integrity)
    "context_independence",  # the context-independence test (27.2, Q-Evidence quality)
]
ReviewLayer = Literal[
    "entities", "documents", "chunks", "information_needs", "queries", "evidence_annotations"
]
ReviewOutcome = Literal["confirmed", "amended", "disagreement_logged"]


class ReviewLogEntry(BaseModel):
    """One recorded act of review. An item is ``llm_drafted_human_reviewed`` only when an entry
    covers it (specification 17, 19.7, H-8): a claim that a human reviewed something, with no
    entry, is not accepted."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="``REV_###``.")
    kind: ReviewKind
    layer: ReviewLayer
    record_ids: list[str] = Field(min_length=1)
    reviewer: str = Field(min_length=1, description="Who reviewed (a person or a named independent pass).")
    reviewed_at: date
    outcome: ReviewOutcome
    notes: str | None = None

    @model_validator(mode="after")
    def _check_record_ids(self) -> "ReviewLogEntry":
        if len(set(self.record_ids)) != len(self.record_ids):
            raise ValueError("record_ids must be distinct")
        return self


CandidateScope = Literal["subject_slot", "sector_slot", "external_publisher", "external_page"]
CandidateDecision = Literal["include", "exclude"]

#: Reason codes of the external search protocol (section 8), plus two for the slot tie-break (18.3).
CANDIDATE_REASON_CODES = (
    "ok",
    "not_spanish",
    "no_date",
    "unattributable",
    "duplicate_hash",
    "snippet_only",
    "promotional",
    "owned_by_included_bank",
    "no_editorial_independence",
    "undisclosed_sponsorship",
    "login_or_paywall",
    "image_only",
    "generated_no_provenance",
    "over_publisher_cap",
    "over_publisher_count",
    "not_selected_by_rule",
    "not_canonical_for_slot",
    "wrong_document_type",
)


class CandidateRecord(BaseModel):
    """One logged candidate (publisher, page or slot candidate URL), **including rejections**
    (specification 18.3 rule 2, 18.6 step 5; external search protocol 8). Rejections stay in the
    log: a corpus whose candidate log is missing cannot show that nothing was chosen because of
    what it says."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="``EXT_C###`` for external candidates, ``CAND_###`` for slot candidates.")
    scope: CandidateScope
    slot: str | None = Field(default=None, description="The slot a slot candidate was considered for.")
    entity_id: str | None = Field(default=None, description="The owner the slot belongs to (subject or source entity).")
    publisher: str | None = Field(default=None, description="Publisher name (external candidates).")
    domain: str | None = Field(default=None, description="Registered domain (external candidates).")
    need_id: str | None = Field(default=None, description="The need an external page was searched for.")
    term: str | None = Field(default=None, description="The pre-registered term that surfaced the page.")
    url: str | None = None
    date_seen: date
    decision: CandidateDecision
    reason_code: Literal[CANDIDATE_REASON_CODES]  # type: ignore[valid-type]
    notes: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "CandidateRecord":
        external = self.scope in {"external_publisher", "external_page"}
        prefix = "EXT_C" if external else "CAND_"
        if not re.fullmatch(rf"{prefix}\d{{3,}}", self.id):
            raise ValueError(f"id {self.id!r} must match {prefix}### for scope {self.scope!r}")
        if (self.decision == "include") != (self.reason_code == "ok"):
            raise ValueError("decision 'include' requires reason_code 'ok', and 'ok' is only valid for 'include'")
        if self.scope in {"subject_slot", "sector_slot"} and not (self.slot and self.entity_id):
            raise ValueError("a slot candidate must name its slot and its owner entity_id")
        if self.scope == "external_publisher" and not (self.publisher and self.domain):
            raise ValueError("an external publisher candidate must name the publisher and its registered domain")
        if self.scope == "external_page" and not (self.url and self.need_id and self.term):
            raise ValueError("an external page candidate must record its url, the need and the term that surfaced it")
        return self
