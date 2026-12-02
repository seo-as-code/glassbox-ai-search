"""DEN-1: dense retrieval infrastructure (Controlled Retrieval Specification 8.4).

A bi-encoder maps a query string and each chunk text to vectors; the score is the **cosine similarity**, computed
**exactly** over every chunk (brute force; no approximate index):

* text encoded: ``Chunk.text`` with Unicode **NFC only** (no case folding, no accent removal) plus the model's passage
  prefix; the query is ``Query.text`` (NFC) plus the model's query prefix; the prefixes are part of the configuration;
* **no truncation**: an input longer than the model's maximum under its tokenizer (special tokens and prefix included)
  makes the configuration invalid (``InputTooLong``); a model that cannot hold the longest input of the frozen corpus
  does not satisfy M4 and is not eligible (``model_selection``);
* both vectors are L2-normalised in binary64 and the score is their dot product in binary64;
* the model runs under ENV-1: CPU only, float32, batch size 1 (no padding), evaluation mode, deterministic algorithms,
  a fixed number of threads (at most 8), local files only, offline, weights verified by SHA-256.

This module is importable without any machine-learning library. ``TransformersEncoder`` imports ``torch`` and
``transformers`` lazily, only when instantiated. **In this implementation phase no weight file has been downloaded and
``TransformersEncoder`` has never been run against a real model**: it is the infrastructure for the decision that is
materialised when the frozen Financial Services corpus exists (M4). Everything else here is pure Python and is tested
with an injected encoder.
"""
from __future__ import annotations

import hashlib
import math
import struct
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from retrieval.environment import BATCH_SIZE, DTYPE, Env1Violation, apply_offline_environment, check_threads, peak_rss_bytes
from retrieval.model_selection import CandidateFacts, M5Evidence
from retrieval.numeric import sequential_sum
from retrieval.ranking import Ranking
from retrieval.tie import order_ids

RETRIEVER_ID = "DEN-1"
SPEC_VERSION = "0.1.0"
#: Recorded for completeness (inference is deterministic; the seed has no effect on it).
SEED = 0
#: Definition of the embedding-matrix hash of the Run Record: SHA-256 over the raw model output of every chunk, in the
#: order of the frozen chunk file, each vector as little-endian IEEE-754 binary64 (the exact value of each float32
#: component) before L2 normalisation.
EMBEDDING_HASH_DEFINITION = "sha256 of concatenated little-endian float64 raw (pre-normalisation) vectors, chunk-file order"


class InputTooLong(ValueError):
    """An input exceeds the model's maximum input length: truncation is not allowed (invalid configuration)."""


class ArtifactMismatch(ValueError):
    """A downloaded file does not match its pre-registered SHA-256."""


@dataclass(frozen=True)
class DenseConfig:
    """The explicit part of the DEN-1 Configuration Manifest (specification 8.4, 10)."""

    repo_id: str
    revision: str
    dimension: int
    pooling: str
    normalisation: str
    query_prefix: str
    passage_prefix: str
    max_input_tokens: int
    dtype: str = DTYPE
    batch_size: int = BATCH_SIZE
    seed: int = SEED

    def __post_init__(self) -> None:
        # ENV-1 and the closed DEN-1 definition: these are fixed by the specification, not free parameters. The defaults
        # above equal the fixed values; any other value is refused instead of being recorded as if it had been run.
        if self.dtype != DTYPE or self.batch_size != BATCH_SIZE:
            raise Env1Violation(f"ENV-1 fixes dtype={DTYPE!r} and batch_size={BATCH_SIZE}, got {self.dtype!r}/{self.batch_size!r}")
        if self.seed != SEED:
            raise ValueError(f"the recorded seed of DEN-1 is {SEED}")
        if self.pooling not in {"mean", "cls"} or self.normalisation != "l2":
            raise ValueError("DEN-1 supports pooling 'mean' or 'cls' and L2 normalisation only")
        if self.dimension < 1 or self.max_input_tokens < 1:
            raise ValueError("dimension and max_input_tokens must be positive")

    @classmethod
    def from_candidate(cls, candidate: CandidateFacts) -> "DenseConfig":
        return cls(
            repo_id=candidate.repo_id,
            revision=candidate.revision,
            dimension=candidate.dimension,
            pooling=candidate.pooling,
            normalisation=candidate.normalisation,
            query_prefix=candidate.query_prefix,
            passage_prefix=candidate.passage_prefix,
            max_input_tokens=candidate.max_input_tokens,
        )


class Encoder(Protocol):
    """Anything that turns the **exact string passed to the model** into a raw (pre-normalisation) vector."""

    def encode(self, text: str) -> Sequence[float]: ...

    def token_count(self, text: str) -> int: ...


def passage_input(config: DenseConfig, chunk_text: str) -> str:
    """NFC ``Chunk.text`` plus the passage prefix."""
    return config.passage_prefix + unicodedata.normalize("NFC", chunk_text)


def query_input(config: DenseConfig, query_text: str) -> str:
    """NFC ``Query.text`` plus the query prefix (the string the neutrality gate must also check)."""
    return config.query_prefix + unicodedata.normalize("NFC", query_text)


def l2_normalise(vector: Iterable[float]) -> list[float]:
    """L2-normalise in binary64. A zero vector has no direction and is refused."""
    values = [float(x) for x in vector]
    norm = math.sqrt(sequential_sum(x * x for x in values))
    if norm == 0.0:
        raise ValueError("cannot L2-normalise a zero vector")
    return [x / norm for x in values]


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must have the same dimension")
    return sequential_sum(x * y for x, y in zip(a, b))  # fixed left-to-right binary64 order, in every Python version


def embedding_matrix_sha256(raw_vectors: Iterable[Sequence[float]]) -> str:
    digest = hashlib.sha256()
    for vector in raw_vectors:
        digest.update(struct.pack(f"<{len(vector)}d", *vector))
    return digest.hexdigest()


def verify_artifacts(model_dir: Path, expected_sha256: Mapping[str, str]) -> None:
    """ENV-1: every weight and tokenizer file must match its pre-registered SHA-256 before the model is loaded.

    Fails closed: an empty mapping verifies nothing and is refused (it would otherwise let any file pass)."""
    if not expected_sha256:
        raise ArtifactMismatch("no pre-registered SHA-256 supplied: nothing would be verified")
    for name, expected in sorted(expected_sha256.items()):
        path = model_dir / name
        if not path.is_file():
            raise ArtifactMismatch(f"missing artefact: {name}")
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise ArtifactMismatch(f"SHA-256 mismatch for {name}")


def materialise_m5(
    encoder: "Encoder", config: DenseConfig, texts: Mapping[str, str], threads: int
) -> M5Evidence:
    """Real M5 evidence (owner decision C-2): encode **every chunk of the frozen corpus** under ENV-1 and record whether it
    completed, on how many threads, and the **measured** peak resident memory of the process.

    It encodes passages only: no query, no ranking, no score and no metric is produced, so it is a materialisation of the
    model-selection protocol and not a retrieval run. A failure (an exception, memory exhausted, unreadable memory) is recorded as
    evidence that M5 is not met and makes the decision ``unavailable``: the budget, dtype, batch size, thread count and model are
    never changed to make it pass. Not executed in the implementation phase (no weights, no frozen corpus)."""
    check_threads(threads)
    encoded = 0
    completed = True
    try:
        for text in texts.values():
            string = passage_input(config, text)
            if encoder.token_count(string) > config.max_input_tokens:
                raise InputTooLong("input exceeds the model's maximum length")
            encoder.encode(string)
            encoded += 1
    except (InputTooLong, MemoryError):
        completed = False
    return M5Evidence(
        repo_id=config.repo_id,
        completed=completed,
        peak_rss_bytes=peak_rss_bytes(),
        threads=threads,
        dtype=config.dtype,
        batch_size=config.batch_size,
        cpu_only=True,
        chunks_encoded=encoded,
    )


class DenseIndex:
    """Exact cosine retrieval over a frozen corpus with an injected ``Encoder``."""

    def __init__(self, encoder: Encoder, config: DenseConfig, texts: Mapping[str, str]) -> None:
        if not texts:
            raise ValueError("DEN-1 needs a non-empty corpus")
        self._encoder = encoder
        self.config = config
        self.chunk_ids = tuple(texts)
        raw: list[Sequence[float]] = []
        for text in texts.values():
            string = passage_input(config, text)
            self._check_length(string)
            raw.append(self._checked(encoder.encode(string)))
        self.raw_vectors = raw
        self.embedding_hash = embedding_matrix_sha256(raw)
        self._normalised = [l2_normalise(v) for v in raw]

    def _check_length(self, string: str) -> None:
        if self._encoder.token_count(string) > self.config.max_input_tokens:
            raise InputTooLong(
                f"an input exceeds {self.config.max_input_tokens} tokens: truncation is not allowed (invalid configuration)"
            )

    def _checked(self, vector: Sequence[float]) -> Sequence[float]:
        if len(vector) != self.config.dimension:
            raise ValueError(f"expected dimension {self.config.dimension}, got {len(vector)}")
        return vector

    def scores(self, query_text: str) -> dict[str, float]:
        string = query_input(self.config, query_text)
        self._check_length(string)
        query = l2_normalise(self._checked(self._encoder.encode(string)))
        return {cid: dot(query, vec) for cid, vec in zip(self.chunk_ids, self._normalised)}

    def rank(self, query_text: str, dataset_hash: str) -> Ranking:
        scores = self.scores(query_text)
        return Ranking(RETRIEVER_ID, tuple(order_ids(scores, dataset_hash)), scores)


class TransformersEncoder:
    """The reference encoder: the model card's own code path (``transformers``, PyTorch CPU).

    Not run in the implementation phase (no weights downloaded). Instantiating it requires the optional dependency group
    ``retrieval-dense`` and a model directory whose files match their pre-registered SHA-256.
    """

    def __init__(
        self,
        config: DenseConfig,
        model_dir: Path,
        expected_sha256: Mapping[str, str],
        threads: int,
    ) -> None:
        check_threads(threads)
        apply_offline_environment()
        verify_artifacts(model_dir, expected_sha256)
        import torch  # noqa: PLC0415 -- lazy by design: the optional dense stack
        from transformers import AutoModel, AutoTokenizer  # noqa: PLC0415

        torch.set_num_threads(threads)
        torch.use_deterministic_algorithms(True)
        torch.manual_seed(config.seed)
        self._torch = torch
        self.config = config
        self._tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
        self._model = AutoModel.from_pretrained(str(model_dir), local_files_only=True, torch_dtype=torch.float32).eval()

    def token_count(self, text: str) -> int:
        return len(self._tokenizer(text, truncation=False)["input_ids"])  # special tokens included

    def encode(self, text: str) -> list[float]:
        torch = self._torch
        batch = self._tokenizer(text, truncation=False, return_tensors="pt")  # batch size 1: no padding
        if batch["input_ids"].shape[1] > self.config.max_input_tokens:
            raise InputTooLong("input exceeds the model's maximum length; truncation is not allowed")
        with torch.no_grad():
            hidden = self._model(**batch).last_hidden_state  # [1, n, d], float32
        if self.config.pooling == "mean":
            mask = batch["attention_mask"].unsqueeze(-1).to(hidden.dtype)
            pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1)
        elif self.config.pooling == "cls":
            pooled = hidden[:, 0]
        else:
            raise ValueError(f"unknown pooling {self.config.pooling!r}")
        return [float(x) for x in pooled[0].tolist()]  # float32 -> python float is exact
