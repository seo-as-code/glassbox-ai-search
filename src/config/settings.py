"""Minimal configuration management for the AI Search Diagnostic Lab.

The lab holds several versioned datasets side by side, each in its own
directory ``data/<domain>/v<version>/`` with a ``dataset.json`` manifest
(see data/manifest.py). There is deliberately NO single global dataset
version any more: a dataset is identified by ``dataset_id@version`` and
that identity — not a constant in this file — is what experiments must
cite. See docs/methodology.md, "Dataset registry and versioning".

Retrieval / context / generation settings are declared here as inert
placeholders so later phases can extend this object without changing how
it is constructed or consumed by code that already exists — but nothing
reads them yet.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATASETS_ROOT = REPO_ROOT / "data"

#: The dataset that code uses when no dataset is named explicitly: the
#: frozen Hospitality baseline. Kept as the default so everything written
#: before the multi-dataset layout (tests, scripts) keeps meaning exactly
#: what it meant at v0.3.2. New code should name its dataset explicitly.
DEFAULT_DATASET_REF = "hospitality_es_hotels@0.3.2"
DEFAULT_DATASET_DIR = DATASETS_ROOT / "hospitality" / "v0.3.2"


def discover_dataset_dirs(root: Path = DATASETS_ROOT) -> dict[str, Path]:
    """Map ``dataset_id@version`` -> dataset directory, from the dataset.json
    manifests found under ``data/<domain>/v<version>/``."""
    found: dict[str, Path] = {}
    for manifest_path in sorted(root.glob("*/*/dataset.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        found[f"{manifest['dataset_id']}@{manifest['version']}"] = manifest_path.parent
    return found


@dataclass(frozen=True)
class RetrievalConfig:
    """Placeholder for Phase 2 (Retrieval). Not read by any code yet."""

    top_k: int = 10


@dataclass(frozen=True)
class ContextConfig:
    """Placeholder for Phase 5 (Context Construction). Not read yet."""

    max_chunks: int = 5


@dataclass(frozen=True)
class ModelConfig:
    """Placeholder for Phase 6 (Generation). Not read yet."""

    provider: str = "not_configured"
    name: str = "not_configured"


@dataclass(frozen=True)
class Settings:
    """Single source of truth for "where things are" for ONE dataset
    (its directory and the paths inside it). Which dataset it is, and
    which version, is declared by that directory's dataset.json — not
    here. Everything else is a placeholder for a later phase.
    """

    data_dir: Path = DEFAULT_DATASET_DIR

    manifest_path: Path = field(init=False)
    entities_path: Path = field(init=False)
    documents_path: Path = field(init=False)
    chunks_path: Path = field(init=False)
    information_needs_path: Path = field(init=False)
    queries_path: Path = field(init=False)
    relevance_labels_path: Path = field(init=False)
    evidence_annotations_path: Path = field(init=False)
    #: Optional layer (Financial Services 24.3): absent in datasets that do not use it.
    capture_attempts_path: Path = field(init=False)
    #: Optional Financial Services layers (specification 24.10, 19.7, 18.3): absent in datasets that do not use them.
    source_conflicts_path: Path = field(init=False)
    review_log_path: Path = field(init=False)
    candidates_path: Path = field(init=False)

    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    context: ContextConfig = field(default_factory=ContextConfig)
    model: ModelConfig = field(default_factory=ModelConfig)

    def __post_init__(self) -> None:
        object.__setattr__(self, "manifest_path", self.data_dir / "dataset.json")
        object.__setattr__(self, "entities_path", self.data_dir / "entities" / "entities.jsonl")
        object.__setattr__(self, "documents_path", self.data_dir / "documents" / "documents.jsonl")
        object.__setattr__(self, "chunks_path", self.data_dir / "chunks" / "chunks.jsonl")
        object.__setattr__(
            self, "information_needs_path", self.data_dir / "information_needs" / "information_needs.jsonl"
        )
        object.__setattr__(self, "queries_path", self.data_dir / "queries" / "queries.jsonl")
        object.__setattr__(
            self, "relevance_labels_path", self.data_dir / "relevance_labels" / "relevance_labels.jsonl"
        )
        object.__setattr__(
            self, "evidence_annotations_path", self.data_dir / "evidence_annotations" / "evidence_annotations.jsonl"
        )
        object.__setattr__(
            self, "capture_attempts_path", self.data_dir / "capture_attempts" / "capture_attempts.jsonl"
        )
        object.__setattr__(
            self, "source_conflicts_path", self.data_dir / "source_conflicts" / "source_conflicts.jsonl"
        )
        object.__setattr__(self, "review_log_path", self.data_dir / "review_log" / "review_log.jsonl")
        object.__setattr__(self, "candidates_path", self.data_dir / "candidates" / "candidates.jsonl")


#: Import this for the common case ("use the repo's own dataset").
#: Tests and future experiments can still build their own Settings(...)
#: pointing at a different data_dir.
DEFAULT_SETTINGS = Settings()


def settings_for(dataset_ref: str) -> Settings:
    """Settings for a registered dataset, by ``dataset_id@version``."""
    dirs = discover_dataset_dirs()
    if dataset_ref not in dirs:
        raise KeyError(f"Unknown dataset {dataset_ref!r}; known datasets: {sorted(dirs)}")
    return Settings(data_dir=dirs[dataset_ref])
