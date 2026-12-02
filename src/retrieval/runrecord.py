"""Run Record and Configuration Manifest (Controlled Retrieval Specification 10, 16, 17).

A retrieval run must be reconstructible from its Run Record. Metrics are computed by a **separate evaluator** from the
stored rankings and the frozen Ground Truth only; every reported number must be recomputable from the Run Record and the
dataset. A Run Record is **write-once**: a correction is a new run.

Groups: Identity (run id; dataset id, version and hash; pre-registration id and hash), Instrument (retriever id,
specification version, configuration hash, model, revision, weight hashes, tokenizer, preprocessing id, parameters, seeds,
``K`` set, thresholds, tie-breaking rule id), Inputs (per query: id, string, SHA-256, string actually passed to the
retriever), Environment (``retrieval.environment.snapshot``, lockfile hash), Outputs (per query the full ranked list with
scores, the number of chunks with ``score > 0``, the embedding-matrix hash) and Integrity (SHA-256 of the whole record).
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
import re
from dataclasses import dataclass, field
from pathlib import Path

from retrieval import dense, lex, rrf
from retrieval.metrics import REPORTED_K, THRESHOLDS

_HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: Fields without which a run cannot be reconstructed (specification 16). ``RunRecord.finalize`` refuses a record that lacks them.
REQUIRED_IDENTITY = ("run_id", "dataset_id", "dataset_version", "dataset_hash", "dataset_identity", "preregistration_id", "preregistration_hash")
REQUIRED_INSTRUMENT = ("configuration", "configuration_hash", "k_set", "thresholds", "tie_breaking", "seeds", "lockfile_hash")
REQUIRED_DENSE_CONFIGURATION = ("model", "revision", "weight_sha256", "tokenizer", "preprocessing", "pooling", "normalisation",
                                "query_prefix", "passage_prefix", "dimension", "max_input_tokens", "dtype", "batch_size")
REQUIRED_ENVIRONMENT = ("python", "python_implementation", "os", "architecture", "unicodedata_version", "packages",
                        "relevant_versions", "threads", "cpu_model", "cpu_count", "ram_total_bytes", "gpu", "network", "dtype",
                        "batch_size", "timestamp_utc_start", "timestamp_utc_end")
#: A dense run keeps how its model was selected: the criteria, the M4 token lengths, the M5 evidence and the M7 attestation (C-2, C-3).
REQUIRED_MODEL_SELECTION = ("status", "selected", "criteria", "longest_input_tokens", "m5_status", "m5_evidence", "m7_attestation")
REQUIRED_M7_ATTESTATION = ("attested_by", "attested_at", "artifacts", "result")
REQUIRED_INPUT = ("query_id", "query_string", "query_sha256", "string_passed_to_retriever")
REQUIRED_OUTPUT = ("query_id", "ranked_chunk_ids", "scores", "n_score_positive")

TIE_BREAKING_ID = "TIE-1"
PREPROCESSING_LEX = "PRE-1"
PREPROCESSING_DEN = "NFC+model-prefix"
RUN_RECORD_NAME = "run_record.json"


def canonical_json(obj: object) -> str:
    """Canonical JSON: sorted keys, UTF-8, no insignificant whitespace, no NaN/Infinity."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def configuration_hash(manifest: Mapping) -> str:
    """The configuration hash of a retriever: SHA-256 of its canonical Configuration Manifest."""
    return sha256_text(canonical_json(manifest))


def lex1_manifest() -> dict:
    return {
        "retriever_id": lex.RETRIEVER_ID,
        "specification_version": lex.SPEC_VERSION,
        "implementation": "pure-python reference of the normative formula",
        "preprocessing": PREPROCESSING_LEX,
        "stopwords": "none",
        "stemming": "none",
        "k1": lex.K1,
        "b": lex.B,
        "idf": "lucene: ln(1 + (N - n_w + 0.5) / (n_w + 0.5))",
        "query_terms": "distinct tokens, summed in ascending lexicographic order",
        "avgdl": "integer total of token counts / N",
        "arithmetic": "IEEE-754 binary64",
        "text_used": "Chunk.text",
        "ranking_depth": "N",
        "tie_breaking": TIE_BREAKING_ID,
    }


def den1_manifest(config: dense.DenseConfig, tokenizer: str, weight_sha256: Mapping[str, str]) -> dict:
    return {
        "retriever_id": dense.RETRIEVER_ID,
        "specification_version": dense.SPEC_VERSION,
        "model": config.repo_id,
        "revision": config.revision,
        "weight_sha256": dict(sorted(weight_sha256.items())),
        "tokenizer": tokenizer,
        "preprocessing": PREPROCESSING_DEN,
        "pooling": config.pooling,
        "normalisation": config.normalisation,
        "query_prefix": config.query_prefix,
        "passage_prefix": config.passage_prefix,
        "dimension": config.dimension,
        "max_input_tokens": config.max_input_tokens,
        "truncation": "none",
        "similarity": "cosine; both vectors L2-normalised in binary64; dot product in binary64",
        "search": "exact",
        "dtype": config.dtype,
        "batch_size": config.batch_size,
        "seed": config.seed,
        "text_used": "Chunk.text",
        "ranking_depth": "N",
        "tie_breaking": TIE_BREAKING_ID,
    }


def hyb1_manifest() -> dict:
    return {
        "retriever_id": rrf.RETRIEVER_ID,
        "specification_version": rrf.SPEC_VERSION,
        "method": "reciprocal rank fusion",
        "rrf_constant": rrf.RRF_K,
        "weights": "constants 1 (not parameters)",
        "inputs": [lex.RETRIEVER_ID, dense.RETRIEVER_ID],
        "list_form": "total order over all N chunks after TIE-1",
        "term_order": "LEX-1 term + DEN-1 term",
        "ranking_depth": "N",
        "tie_breaking": TIE_BREAKING_ID,
    }


class RunRecordIncomplete(ValueError):
    """A run cannot be registered without the fields that make it reconstructible (specification 16)."""


@dataclass
class RunRecord:
    """The record as plain, JSON-able sections. Build it, then ``finalize`` and ``write``."""

    identity: dict
    instrument: dict
    inputs: list
    environment: dict
    outputs: list
    determinism: dict
    #: per-run output facts that are not per-query (the embedding-matrix hash of DEN-1)
    output_summary: dict = field(default_factory=dict)
    integrity: dict | None = None

    def body(self) -> dict:
        return {
            "identity": self.identity,
            "instrument": self.instrument,
            "inputs": self.inputs,
            "environment": self.environment,
            "outputs": self.outputs,
            "output_summary": self.output_summary,
            "determinism": self.determinism,
        }

    def missing_fields(self) -> list[str]:
        """Required fields (specification 16) that are absent or empty. ``lockfile_hash`` and every environment field must
        be present: a value that cannot be read is recorded as ``not_available``, never omitted and never ``None``."""

        def blank(value: object) -> bool:
            return value is None or value == "" or value == [] or value == {}

        missing: list[str] = []
        for section, names in (
            ("identity", REQUIRED_IDENTITY), ("instrument", REQUIRED_INSTRUMENT), ("environment", REQUIRED_ENVIRONMENT)
        ):
            data = getattr(self, section)
            # an empty seeds mapping is a legitimate value (LEX-1 and HYB-1 have no randomness); the key must still exist
            missing += [f"{section}.{n}" for n in names if (n not in data if n == "seeds" else blank(data.get(n)))]
        network = self.environment.get("network")
        if not (isinstance(network, dict) and set(network) >= {"declared", "verified"} and isinstance(network["verified"], bool)):
            missing.append("environment.network (must distinguish declared from verified)")
        retriever = (self.instrument.get("configuration") or {}).get("retriever_id")
        if retriever in {"DEN-1", "HYB-1"}:
            selection = self.instrument.get("model_selection") or {}
            missing += [f"instrument.model_selection.{n}" for n in REQUIRED_MODEL_SELECTION if blank(selection.get(n))]
            attestation = selection.get("m7_attestation") or {}
            missing += [f"instrument.model_selection.m7_attestation.{n}" for n in REQUIRED_M7_ATTESTATION if blank(attestation.get(n)) and n != "result"]
            if attestation.get("result") is not True:
                missing.append("instrument.model_selection.m7_attestation.result (must be True)")
            if selection.get("status") != "materialised":
                missing.append("instrument.model_selection.status (DEN-1/HYB-1 are recorded only from 'materialised')")
            if (selection.get("m5_evidence") or {}).get("within_budget") is not True:
                missing.append("instrument.model_selection.m5_evidence.within_budget (M5 must be materialised)")
        if retriever == "DEN-1":
            configuration = self.instrument["configuration"]
            missing += [f"instrument.configuration.{n}" for n in REQUIRED_DENSE_CONFIGURATION if blank(configuration.get(n))]
        if retriever in {"DEN-1", "HYB-1"} and not _HEX64.match(str(self.output_summary.get("embedding_matrix_sha256", ""))):
            missing.append("output_summary.embedding_matrix_sha256")
        if not self.inputs:
            missing.append("inputs")
        for entry in self.inputs:
            missing += [f"inputs[{entry.get('query_id')}].{n}" for n in REQUIRED_INPUT if blank(entry.get(n))]
            if entry.get("query_sha256") != sha256_text(str(entry.get("query_string"))):
                missing.append(f"inputs[{entry.get('query_id')}].query_sha256 (does not hash query_string)")
        if not self.outputs:
            missing.append("outputs")
        for entry in self.outputs:
            missing += [f"outputs[{entry.get('query_id')}].{n}" for n in REQUIRED_OUTPUT if entry.get(n) is None]
            if len(entry.get("ranked_chunk_ids") or []) != len(entry.get("scores") or []):
                missing.append(f"outputs[{entry.get('query_id')}] (ranked list and scores differ in length)")
        if self.determinism.get("runs") != 2 or self.determinism.get("identical") is not True:
            missing.append("determinism (a record exists only for a run whose two executions were identical)")
        return missing

    def finalize(self) -> "RunRecord":
        missing = self.missing_fields()
        if missing:
            raise RunRecordIncomplete("the Run Record cannot be registered: " + "; ".join(missing))
        self.integrity = {"sha256": sha256_text(canonical_json(self.body())), "scope": "identity..determinism"}
        return self

    def to_dict(self) -> dict:
        if self.integrity is None:
            raise ValueError("finalize() the record before serialising it")
        return {**self.body(), "integrity": self.integrity}

    def verify_integrity(self) -> bool:
        return self.integrity is not None and self.integrity["sha256"] == sha256_text(canonical_json(self.body()))


def instrument_section(retriever_manifest: Mapping, *, seeds: Mapping[str, int], lockfile_hash: str) -> dict:
    return {
        "configuration": dict(retriever_manifest),
        "configuration_hash": configuration_hash(retriever_manifest),
        "k_set": list(REPORTED_K),
        "thresholds": list(THRESHOLDS),
        "tie_breaking": TIE_BREAKING_ID,
        "seeds": dict(seeds),
        "lockfile_hash": lockfile_hash,
    }


def input_entry(query_id: str, query_text: str, passed_to_retriever: str) -> dict:
    return {
        "query_id": query_id,
        "query_string": query_text,
        "query_sha256": sha256_text(query_text),
        "string_passed_to_retriever": passed_to_retriever,
    }


def output_entry(query_id: str, ranking, extra: Mapping | None = None) -> dict:
    """The full ranked list (all ``N`` chunk ids) with scores, and the number of chunks with ``score > 0``, per query."""
    entry = {
        "query_id": query_id,
        "ranked_chunk_ids": list(ranking.order),
        "scores": [ranking.scores[cid] for cid in ranking.order],
        "n_score_positive": sum(1 for cid in ranking.order if ranking.scores[cid] > 0.0),
    }
    if extra:
        entry.update(extra)
    return entry


def compare_runs(outputs_a: list, outputs_b: list, embedding_hash_a: str | None = None, embedding_hash_b: str | None = None) -> dict:
    """The determinism check (specification 17): two runs in the same environment must give identical ranked lists and
    embedding hashes. Any difference invalidates the run. Returns the ``determinism`` section of the record."""
    differences: list[str] = []
    by_id_b = {o["query_id"]: o for o in outputs_b}
    if {o["query_id"] for o in outputs_a} != set(by_id_b):
        differences.append("the two runs cover different queries")
    for o in outputs_a:
        other = by_id_b.get(o["query_id"])
        if other is None:
            continue
        if o["ranked_chunk_ids"] != other["ranked_chunk_ids"]:
            differences.append(f"{o['query_id']}: ranked lists differ")
        elif o["scores"] != other["scores"]:
            differences.append(f"{o['query_id']}: scores differ")
    if embedding_hash_a != embedding_hash_b:
        differences.append("embedding-matrix hashes differ")
    return {"runs": 2, "identical": not differences, "differences": differences}


def write_run_record(record: RunRecord, directory: Path) -> Path:
    """Write-once: refuses to overwrite an existing record (a correction is a new run)."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / RUN_RECORD_NAME
    with path.open("x", encoding="utf-8", newline="\n") as fh:  # 'x' fails if the file exists
        fh.write(canonical_json(record.to_dict()))
    return path
