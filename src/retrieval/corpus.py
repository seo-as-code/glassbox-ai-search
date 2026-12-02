"""Controlled Corpus eligibility (Controlled Retrieval Specification 6.1).

A run MUST be refused unless **all** of the following hold:

* C-1 the dataset manifest has ``status = frozen``;
* C-2 the hash manifest verifies: every file is byte-identical to ``MANIFEST.sha256``;
* C-3 the dataset validates with **zero** issues;
* C-4 identity is ``dataset_id@version#hash`` where ``hash`` is the lowercase SHA-256 of the bytes of ``MANIFEST.sha256``.

The corpus is the whole frozen ``chunks`` file; the indexed text of a chunk is ``Chunk.text`` only (R-1, R-2). Nothing in
this module reads or writes the Ground Truth.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from config.settings import Settings
from data.loader import Dataset, load_dataset
from data.manifest import HASH_MANIFEST_NAME, load_manifest, verify_hash_manifest
from data.validation import validate_dataset


class CorpusNotEligible(ValueError):
    """The dataset does not satisfy C-1 to C-4: the run is refused."""


@dataclass(frozen=True)
class Eligibility:
    dataset: Dataset
    dataset_id: str
    version: str
    dataset_hash: str

    @property
    def identity(self) -> str:
        return f"{self.dataset_id}@{self.version}#{self.dataset_hash}"


def dataset_hash(dataset_dir: Path) -> str:
    """C-4: lowercase SHA-256 of the bytes of ``MANIFEST.sha256`` (which hashes every data file and ``dataset.json``)."""
    return hashlib.sha256((dataset_dir / HASH_MANIFEST_NAME).read_bytes()).hexdigest()


def check_corpus_eligibility(dataset_dir: Path) -> Eligibility:
    manifest = load_manifest(dataset_dir / "dataset.json")
    problems: list[str] = []
    if manifest.status != "frozen":  # C-1
        problems.append(f"C-1: manifest status is {manifest.status!r}, not 'frozen'")
    if not (dataset_dir / HASH_MANIFEST_NAME).exists():
        problems.append(f"C-2: {HASH_MANIFEST_NAME} is missing")
    else:
        problems.extend(f"C-2: {p}" for p in verify_hash_manifest(dataset_dir))
    if problems:
        raise CorpusNotEligible("; ".join(problems))
    dataset = load_dataset(Settings(data_dir=dataset_dir))
    issues = validate_dataset(dataset)
    if issues:  # C-3
        raise CorpusNotEligible(f"C-3: the dataset has {len(issues)} validation issue(s), e.g. {issues[0]}")
    return Eligibility(dataset, manifest.dataset_id, manifest.version, dataset_hash(dataset_dir))  # C-4


def corpus_texts(dataset: Dataset) -> dict[str, str]:
    """``chunk id -> Chunk.text``, in the order of the frozen chunk file, verbatim (R-1, R-2)."""
    return {c.id: c.text for c in dataset.chunks}
