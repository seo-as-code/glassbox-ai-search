"""JSONL loaders for the Phase 1 dataset.

Kept deliberately separate from validation.py: loading answers "can
this file be parsed into typed records?"; validation answers "is this
a coherent dataset?" (unique IDs, valid references, minimum content).
A file can load cleanly here and still fail validation — e.g. a
Document that parses fine but points at an entity_id that doesn't
exist anywhere in entities.jsonl.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from config.settings import DEFAULT_SETTINGS, Settings
from data.manifest import DatasetManifest, load_manifest
from data.models import (
    CandidateRecord,
    CaptureAttempt,
    Chunk,
    Document,
    Entity,
    EvidenceAnnotation,
    InformationNeed,
    Query,
    RelevanceLabel,
    ReviewLogEntry,
    SourceConflict,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


def _load_jsonl(path: Path, model: type[ModelT]) -> list[ModelT]:
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")
    records: list[ModelT] = []
    with path.open("r", encoding="utf-8") as fh:
        for line_number, raw_line in enumerate(fh, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path.name}:{line_number}: invalid JSON — {exc}") from exc
            records.append(model.model_validate(raw))
    return records


def load_entities(settings: Settings = DEFAULT_SETTINGS) -> list[Entity]:
    return _load_jsonl(settings.entities_path, Entity)


def load_documents(settings: Settings = DEFAULT_SETTINGS) -> list[Document]:
    return _load_jsonl(settings.documents_path, Document)


def load_chunks(settings: Settings = DEFAULT_SETTINGS) -> list[Chunk]:
    return _load_jsonl(settings.chunks_path, Chunk)


def load_information_needs(settings: Settings = DEFAULT_SETTINGS) -> list[InformationNeed]:
    return _load_jsonl(settings.information_needs_path, InformationNeed)


def load_queries(settings: Settings = DEFAULT_SETTINGS) -> list[Query]:
    return _load_jsonl(settings.queries_path, Query)


def load_relevance_labels(settings: Settings = DEFAULT_SETTINGS) -> list[RelevanceLabel]:
    return _load_jsonl(settings.relevance_labels_path, RelevanceLabel)


def load_evidence_annotations(settings: Settings = DEFAULT_SETTINGS) -> list[EvidenceAnnotation]:
    return _load_jsonl(settings.evidence_annotations_path, EvidenceAnnotation)


def load_capture_attempts(settings: Settings = DEFAULT_SETTINGS) -> list[CaptureAttempt]:
    """CaptureAttempt records (Financial Services 24.3). The layer is optional: a dataset
    directory without ``capture_attempts/capture_attempts.jsonl`` simply has none. This is
    *not* a statement that no capture failed; the absence of the layer is never read as a
    number (specification 13, U6/U7)."""
    if not settings.capture_attempts_path.exists():
        return []
    return _load_jsonl(settings.capture_attempts_path, CaptureAttempt)


def _load_optional(path: Path, model: type[ModelT]) -> list[ModelT]:
    """An optional layer: a missing file means the dataset has none of it. This is never read as
    "none exists in the world" nor as a number (see ``load_capture_attempts``)."""
    return _load_jsonl(path, model) if path.exists() else []


def load_source_conflicts(settings: Settings = DEFAULT_SETTINGS) -> list[SourceConflict]:
    """SourceConflict records (Financial Services 24.10). Optional layer."""
    return _load_optional(settings.source_conflicts_path, SourceConflict)


def load_review_log(settings: Settings = DEFAULT_SETTINGS) -> list[ReviewLogEntry]:
    """Review-log entries (Financial Services 19.7, H-8). Optional layer."""
    return _load_optional(settings.review_log_path, ReviewLogEntry)


def load_candidates(settings: Settings = DEFAULT_SETTINGS) -> list[CandidateRecord]:
    """Candidate log, rejections included (Financial Services 18.3, 18.6). Optional layer."""
    return _load_optional(settings.candidates_path, CandidateRecord)


@dataclass
class Dataset:
    """A fully loaded, in-memory view of the Phase 1 dataset. Plain
    dataclass on purpose — every item inside it is already a validated
    Pydantic model; this container just groups them for convenience.
    """

    entities: list[Entity]
    documents: list[Document]
    chunks: list[Chunk]
    information_needs: list[InformationNeed]
    queries: list[Query]
    relevance_labels: list[RelevanceLabel]
    evidence_annotations: list[EvidenceAnnotation]
    #: The dataset's own manifest (identity, status, thresholds, vocabularies).
    #: Always set by ``load_dataset``; ``None`` only for in-memory datasets built
    #: by hand (tests), for which ``data.validation`` falls back to the default
    #: (historical Hospitality) manifest — see ``data.validation.resolve_manifest``.
    manifest: DatasetManifest | None = None
    #: Failed or successful captures of pre-registered slots (optional layer).
    capture_attempts: list[CaptureAttempt] = field(default_factory=list)
    #: Stored source conflicts, review log and candidate log (optional Financial Services layers).
    source_conflicts: list[SourceConflict] = field(default_factory=list)
    review_log: list[ReviewLogEntry] = field(default_factory=list)
    candidates: list[CandidateRecord] = field(default_factory=list)


def load_dataset(settings: Settings = DEFAULT_SETTINGS) -> Dataset:
    """Load every dataset file and return them as one Dataset object.

    This does NOT validate cross-record integrity — call
    ``data.validation.validate_dataset`` on the result for that.
    A ``dataset.json`` manifest is required in the dataset directory.
    """
    manifest = load_manifest(settings.manifest_path)
    # A dataset whose entity x need relevance is DERIVED ships no relevance_labels.jsonl (D-6): the layer is
    # optional there and only there; every other dataset must provide it (a missing file stays an error).
    labels = (
        _load_optional(settings.relevance_labels_path, RelevanceLabel)
        if manifest.entity_level_relevance == "derived"
        else load_relevance_labels(settings)
    )
    return Dataset(
        manifest=manifest,
        entities=load_entities(settings),
        documents=load_documents(settings),
        chunks=load_chunks(settings),
        information_needs=load_information_needs(settings),
        queries=load_queries(settings),
        relevance_labels=labels,
        evidence_annotations=load_evidence_annotations(settings),
        capture_attempts=load_capture_attempts(settings),
        source_conflicts=load_source_conflicts(settings),
        review_log=load_review_log(settings),
        candidates=load_candidates(settings),
    )
