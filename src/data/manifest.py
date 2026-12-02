"""Dataset manifest and integrity tooling.

Every dataset directory (``data/<domain>/v<version>/``) carries a
``dataset.json`` manifest that *describes* the dataset: who it is
(``dataset_id`` + ``version``), what state it is in (``draft`` or
``frozen``), and which validation thresholds and controlled vocabularies
apply to it. ``data.validation`` reads these from the manifest instead of
from hospitality-specific constants, so a second domain can be added
without touching validation code — and a frozen dataset keeps validating
exactly as it did when it was frozen.

A frozen dataset additionally carries ``MANIFEST.sha256`` (one
``<sha256>  <relative path>`` line per file). ``verify_hash_manifest``
checks it byte-for-byte; ``python -m data.integrity`` exposes it as a CLI.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from data.models import AnnotationBasis, DocumentType, SourceAuthority, SourceClass

HASH_MANIFEST_NAME = "MANIFEST.sha256"
DATASET_MANIFEST_NAME = "dataset.json"

#: Default ID conventions (the ones dataset v0.3.2 uses). A manifest can override them.
DEFAULT_ID_PATTERNS: dict[str, str] = {
    "entity": r"^[A-Z][A-Z0-9]*_\d{3,}$",
    "document": r"^DOC_\d{3,}$",
    "chunk": r"^CHUNK_\d{3,}$",
    "information_need": r"^IN_\d{3,}$",
    "query": r"^Q_\d{3,}$",
    "relevance_label": r"^REL_\d{3,}$",
    "evidence_annotation": r"^EVID_\d{3,}$",
}

_SLUG = r"^[a-z][a-z0-9_]*$"

#: Record layers whose provenance a manifest can declare via ``record_provenance``.
#: (EvidenceAnnotations have their own field, ``annotation_basis``.)
RecordLayer = Literal["entities", "documents", "chunks", "information_needs", "queries", "relevance_labels"]


class ValidationProfile(BaseModel):
    """Numeric thresholds used by ``data.validation``. Defaults equal the
    values dataset v0.3.2 was validated with (Dataset Acceptance Criteria §N
    in the comments of data/validation.py)."""

    model_config = ConfigDict(extra="forbid")

    min_entities: int = 10
    min_information_needs: int = 5
    min_queries_per_need: int = 3
    exact_queries_per_need: int = 3
    required_query_language: str = "es"
    min_documents_per_entity: int = 5
    min_distinct_themes_per_entity: int = 5
    min_chunks_per_document: int = 3
    min_dimensions_per_need: int = 3
    min_entities_with_relevance_per_need: int = 5
    min_meaningful_entities_per_need: int = 3
    min_partial_entities_per_need: int = 2
    max_single_document_chunk_share: float = 0.5
    min_entities_with_distributed_evidence_share: float = 0.5
    max_query_token_jaccard_within_need: float = 0.6


class RawArchivePolicy(BaseModel):
    """Specification 18.1 / 24.8: the private raw-source archive is never a loading dependency."""

    model_config = ConfigDict(extra="forbid")

    required_to_load: bool
    location_in_config: bool


class ExternalShareLimits(BaseModel):
    """D-17 (specification 18.6, 24.8). Denominators: all documents / all chunks of the frozen dataset."""

    model_config = ConfigDict(extra="forbid")

    max_documents: float = Field(gt=0, le=1)
    max_chunks: float = Field(gt=0, le=1)
    max_per_publisher: int = Field(ge=1)


class ChunkLimits(BaseModel):
    """Lint thresholds (specification 11.3 rule 6, D-5): bounds, not substitutes for judgement."""

    model_config = ConfigDict(extra="forbid")

    max_words: int = Field(ge=1)
    target_words: int = Field(ge=1)


class DocumentTypeRule(BaseModel):
    """One row of the type <-> class <-> authority <-> need matrix (specification 9, 24.8)."""

    model_config = ConfigDict(extra="forbid")

    source_class: SourceClass
    source_authorities: list[SourceAuthority] = Field(min_length=1)
    needs: list[str] = Field(description="The needs the type serves, incidental ones included (specification 9).")


class SlotSpec(BaseModel):
    """A pre-registered document slot (slot matrix, specification 18.2, 24.8)."""

    model_config = ConfigDict(extra="forbid")

    slot: str = Field(pattern=_SLUG)
    scope: Literal["subject", "sector", "external"]
    document_type: DocumentType
    obligation: Literal["mandatory", "optional"]
    min_documents: int = Field(default=1, ge=1, description="Documents a sector slot must hold (slot matrix 3).")


class GateRecord(BaseModel):
    """Approval record of one pre-registered gate document (slot matrix 10, external protocol 11,
    pilot protocol 8). The hash fixes the exact text that was approved; ``approved_by`` stays
    ``null`` until the owner approves it, and a gate that is not approved is never treated as
    approved by any code."""

    model_config = ConfigDict(extra="forbid")

    document: str = Field(min_length=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    approved_by: str | None = None
    approved_on: date | None = None
    git_tag: str | None = None

    @property
    def approved(self) -> bool:
        return bool(self.approved_by and self.approved_on and self.git_tag and self.sha256)


class DatasetManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(pattern=_SLUG, description="Stable dataset family id, e.g. 'hospitality_es_hotels'.")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    domain: str = Field(pattern=_SLUG, description="Directory name under data/ (data/<domain>/v<version>/).")
    description: str = Field(min_length=1)
    status: Literal["draft", "freeze_candidate", "frozen"] = Field(
        description="'freeze_candidate' (Financial Services build): every check passed and the hash manifest is "
        "written, but the owner has not yet frozen the dataset; it is neither 'draft' nor 'frozen'. "
        "'frozen' is the only status the Controlled Retrieval evaluation accepts."
    )
    language: str = Field(min_length=2, max_length=5, description="Primary language of the dataset's queries.")
    as_of: date | None = Field(default=None, description="Corpus snapshot date, when the dataset has a captured corpus.")
    chunking_policy: Literal["sentence_per_chunk", "condition_complete"]
    annotation_basis: AnnotationBasis | None = Field(
        default=None, description="Dataset-level provenance of EvidenceAnnotations (per-annotation value overrides it)."
    )
    relevance_semantics: Literal["legacy_v0_3", "strict_topical"] = Field(
        default="legacy_v0_3",
        description="'strict_topical': EvidenceAnnotation.relevance is topical on-pointness only, so 'none' is valid "
        "only for evidence_type 'noise'. 'legacy_v0_3' preserves the v0.3.x coding, which has a documented "
        "inconsistency (five evidence rows coded 'none'); it is the default so frozen datasets are unaffected.",
    )
    entity_level_relevance: Literal["stored", "derived"] = Field(
        default="stored",
        description="'derived': entity x need relevance is computed from evidence annotations and no RelevanceLabel "
        "is stored (specification D-6). 'stored' is the v0.3.x behaviour.",
    )
    record_provenance: dict[RecordLayer, AnnotationBasis] = Field(
        default_factory=dict,
        description="Provenance of the other record layers. A layer that is absent is 'not_recorded': "
        "provenance is never inferred where it is not documented.",
    )
    require_document_provenance: bool = Field(
        default=False,
        description="If true, every Document must carry source_class, source_authority, retrieved_at and content_sha256.",
    )
    validation: ValidationProfile = Field(default_factory=ValidationProfile)
    id_patterns: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_ID_PATTERNS))
    tangential_themes: list[str] = Field(default_factory=list)
    dimensions_by_need: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Observable dimensions per InformationNeed.id: the only valid EvidenceAnnotation.dimension values.",
    )

    # --- v0.4.0 Financial Services manifest fields (specification 24.8). All optional / empty by
    # --- default so frozen v0.3.2 loads unchanged. A manifest with a non-empty ``document_type_rules``
    # --- is a *Financial Services profile*: data.fs_rules then applies the FS rules to the dataset.
    raw_source_archive: RawArchivePolicy | None = None
    max_excerpt_words: int | None = Field(default=None, ge=1)
    external_share_limits: ExternalShareLimits | None = None
    judgment_protocol: Literal["exhaustive_per_need", "unspecified"] | None = None
    grade_rule_version: str | None = None
    capture_window_days: int | None = Field(default=None, ge=1)
    chunk_limits: ChunkLimits | None = None
    document_type_rules: dict[DocumentType, DocumentTypeRule] = Field(default_factory=dict)
    required_document_slots: list[SlotSpec] = Field(default_factory=list)
    negative_document_types: list[DocumentType] = Field(default_factory=list)
    dimension_criteria: dict[str, str] = Field(
        default_factory=dict,
        description="'<need_id>/<dimension>' -> criteria text (specification 24.8): moved out of Python.",
    )
    acceptance_thresholds: dict[str, int | float] = Field(
        default_factory=dict,
        description="The numeric values of section 27, copied unchanged and locked before annotation (27.0, H-15).",
    )
    acceptance_thresholds_lock: str | None = Field(
        default=None, description="Identifier of the lock (data.fs_thresholds.THRESHOLDS_LOCK_ID)."
    )
    closed_subject_entities: list[str] = Field(
        default_factory=list, description="The closed list of subject entity ids (H-2)."
    )
    construction_stage: Literal["pilot", "full"] | None = Field(
        default=None,
        description="'pilot' (D-15, pilot protocol): a 3-entity slice measured against the gating criteria; 'full' "
        "is the 10-entity dataset. A pilot is never frozen.",
    )
    pilot_entity_ids: list[str] = Field(
        default_factory=list, description="The subject entities of the pilot (pilot protocol 2)."
    )
    chunk_count_exceptions: list[str] = Field(
        default_factory=list,
        description="Document ids on the documented exception list for the minimum of two chunks (27.0.1).",
    )
    pre_registration: dict[
        Literal["slot_matrix", "external_protocol", "pilot_protocol", "annotation_guidelines", "agreement_protocol"], GateRecord
    ] = Field(
        default_factory=dict,
        description="Approval records of gates A, B and D (specification 27.3).",
    )

    @field_validator("id_patterns")
    @classmethod
    def _id_patterns_are_valid(cls, value: dict[str, str]) -> dict[str, str]:
        missing = set(DEFAULT_ID_PATTERNS) - set(value)
        if missing:
            raise ValueError(f"id_patterns is missing entries for: {sorted(missing)}")
        for key, pattern in value.items():
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"id_patterns[{key!r}] is not a valid regex: {exc}") from exc
        return value

    @property
    def ref(self) -> str:
        """Canonical, unambiguous dataset reference: ``dataset_id@version``."""
        return f"{self.dataset_id}@{self.version}"

    @property
    def relative_dir(self) -> str:
        return f"{self.domain}/v{self.version}"

    @property
    def is_financial_services_profile(self) -> bool:
        """True when the manifest declares the type <-> class matrix (specification 24.8), i.e. when
        the Financial Services rules of ``data.fs_rules`` apply. v0.3.2 declares none."""
        return bool(self.document_type_rules)

    def slot_needs(self) -> dict[str, list[str]]:
        """``slot -> needs it serves``, derived from the slot's document type and the type <-> need matrix
        of specification 9 (15, rule 3: "a slot whose ``document_type`` serves n"). Nothing is invented:
        both inputs are manifest data."""
        return {
            slot.slot: list(self.document_type_rules[slot.document_type].needs)
            for slot in self.required_document_slots
            if slot.document_type in self.document_type_rules
        }

    def provenance_for(self, layer: str) -> AnnotationBasis:
        """Declared provenance of a layer. ``evidence_annotations`` reads
        ``annotation_basis``; anything not declared is ``not_recorded``."""
        if layer == "evidence_annotations":
            return self.annotation_basis or "not_recorded"
        return self.record_provenance.get(layer, "not_recorded")  # type: ignore[call-overload]

    def compiled_id_patterns(self) -> dict[str, re.Pattern[str]]:
        return {k: re.compile(v) for k, v in self.id_patterns.items()}

    def dimension_sets(self) -> dict[str, set[str]]:
        return {need_id: set(dims) for need_id, dims in self.dimensions_by_need.items()}


def load_manifest(path: Path) -> DatasetManifest:
    if not path.exists():
        raise FileNotFoundError(f"Dataset manifest not found: {path}")
    return DatasetManifest.model_validate(json.loads(path.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Hash manifest (integrity of frozen datasets)
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def _dataset_files(dataset_dir: Path) -> list[Path]:
    return sorted(
        (p for p in dataset_dir.rglob("*") if p.is_file() and p.name != HASH_MANIFEST_NAME),
        key=lambda p: p.relative_to(dataset_dir).as_posix(),
    )


def compute_hashes(dataset_dir: Path) -> dict[str, str]:
    """``{relative posix path: sha256}`` for every file in the dataset directory
    (the hash manifest itself excluded)."""
    return {p.relative_to(dataset_dir).as_posix(): sha256_file(p) for p in _dataset_files(dataset_dir)}


def read_hash_manifest(dataset_dir: Path) -> dict[str, str]:
    path = dataset_dir / HASH_MANIFEST_NAME
    if not path.exists():
        raise FileNotFoundError(f"Hash manifest not found: {path}")
    entries: dict[str, str] = {}
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw.strip():
            continue
        digest, sep, rel = raw.partition("  ")
        if not sep or not re.fullmatch(r"[0-9a-f]{64}", digest) or not rel:
            raise ValueError(f"{HASH_MANIFEST_NAME}:{line_number}: malformed line {raw!r}")
        entries[rel] = digest
    return entries


def write_hash_manifest(dataset_dir: Path) -> dict[str, str]:
    hashes = compute_hashes(dataset_dir)
    body = "".join(f"{digest}  {rel}\n" for rel, digest in hashes.items())
    with (dataset_dir / HASH_MANIFEST_NAME).open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    return hashes


def verify_hash_manifest(dataset_dir: Path) -> list[str]:
    """Return a list of problems (empty == the dataset is byte-identical to
    what the manifest recorded): missing files, changed files, unlisted files."""
    recorded = read_hash_manifest(dataset_dir)
    actual = compute_hashes(dataset_dir)
    problems: list[str] = []
    for rel, digest in recorded.items():
        if rel not in actual:
            problems.append(f"missing file: {rel}")
        elif actual[rel] != digest:
            problems.append(f"hash mismatch: {rel}")
    for rel in actual:
        if rel not in recorded:
            problems.append(f"unlisted file: {rel}")
    return problems
