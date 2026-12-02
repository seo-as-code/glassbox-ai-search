"""Builders of a complete, typed, VALID Pre-registration Record for the guard tests.

The record is built for a frozen dataset that is only **loaded and validated** (never retrieved from), from the dataset's own queries,
needs and Ground Truth. It is a test fixture: it pre-registers nothing, and no evaluation run is executed with it.
"""
from __future__ import annotations

import copy
import hashlib
from collections.abc import Sequence

from data.derivation import DerivedRelevance
from retrieval import harness
from retrieval.model_selection import (
    VERIFIED_CANDIDATES, M5Evidence, ModelDecision, apply_msr1,
)
from retrieval.position import peer_set
from retrieval.preregistration import VARIATION_TYPES
from retrieval.runrecord import configuration_hash
from tests.retrieval_support import M7, m5_ok

LOCK = "a" * 64
ALL = ["LEX-1", "DEN-1", "HYB-1"]
E5B = VERIFIED_CANDIDATES[1]
TOKENS = {c.repo_id: 100 for c in VERIFIED_CANDIDATES}


def decision_materialised(m5: M5Evidence | None = None) -> ModelDecision:
    """e5-base with M4 evaluated (100 tokens) and (synthetic) M5 evidence: the only status from which DEN-1/HYB-1 can run."""
    return apply_msr1(longest_input_tokens=TOKENS, m7=M7, m5_evidence={E5B.repo_id: m5 or m5_ok()})


def valid_record(dataset, identity: str, retrievers: Sequence[str] = ("LEX-1",), decision: ModelDecision | None = None,
                 lockfile: str = LOCK, threads: int = 4) -> dict:
    dense_used = bool({"DEN-1", "HYB-1"} & set(retrievers))
    decision = decision if decision is not None else (decision_materialised() if dense_used else None)
    derived = DerivedRelevance(dataset)
    needs = [n.id for n in dataset.information_needs]
    subjects = [e.id for e in dataset.entities if e.role == "subject"]
    manifests = harness.retriever_manifests(retrievers, decision) if retrievers else {}
    parameters = {}
    if "LEX-1" in retrievers:
        parameters["LEX-1"] = {"k1": 1.2, "b": 0.75, "preprocessing": "PRE-1", "stopwords": "none", "stemming": "none"}
    if "DEN-1" in retrievers:
        parameters["DEN-1"] = {"dtype": "float32", "batch_size": 1, "truncation": "none", "pooling": E5B.pooling,
                               "query_prefix": E5B.query_prefix, "passage_prefix": E5B.passage_prefix,
                               "max_input_tokens": E5B.max_input_tokens, "dimension": E5B.dimension}
    if "HYB-1" in retrievers:
        parameters["HYB-1"] = {"rrf_constant": 60}
    stage1 = {
        "record_id": "PR-TEST-1", "date": "2026-10-06", "author": "tests", "owner_approval_reference": "test fixture",
        "dataset": identity, "as_of": "2026-10-05",
        "queries": {q.id: hashlib.sha256(q.text.encode("utf-8")).hexdigest() for q in dataset.queries},
        "retrievers": list(retrievers),
        "models": ({"status": "m4_materialised", "repo_id": E5B.repo_id, "revision": E5B.revision, "longest_input_tokens": 100,
                    "m5": "NOT MATERIALIZED"} if dense_used else {"status": "not_used"}),
        "parameters": parameters,
        "environment": {"policy": "ENV-1", "threads": threads, "ram_target_gb": 8, "dtype": "float32", "batch_size": 1, "gpu": "none",
                        "network": {"declared": "disabled", "verified": False}},
        "k_set": [1, 3, 5, 10, 20], "primary_k": 10, "thresholds": [2, 3],
        "metrics": {"gain_primary": "linear", "gain_sensitivity": "exponential",
                    "strata": ["conditional", "absent_only", "source_class", "essential", "product_level"]},
        "undefined_case_treatment": "specification section 13, revision 2",
        "competitive_position": {"form": "PeerPct", "pi": 0.5, "variant_aggregation": "competitive in at least 2 of the 3 variants",
                                 "peer_set_rule": "S(e,n) >= t from the frozen Ground Truth"},
        "peer_sets": {str(t): {n: peer_set(derived, dataset.entities, n, t) for n in needs} for t in (2, 3)},
        "evidence_recall_variant": "entity_level_overall", "c2_evidence_recall_variant": "entity_level_per_subject_affirmative",
        "need_class": {n: "standard" for n in needs},
        "variation_type": {q.id: VARIATION_TYPES[i % 3] for i, q in enumerate(dataset.queries)},
        "entity_ids": subjects, "tie_breaking": "TIE-1",
        "seeds_repetitions": {"seed": 0, "primary_runs": 2, "nondeterminism_repetitions": 10},
        "comparison_protocol": {"paired": True, "with_and_without_control": True, "control_need_ids": []},
        "black_box_gap_link": {"used": False}, "additional_configurations": [], "git_tag": "preregistration-stage1-test",
    }
    stage2 = {
        "libraries": [{"name": "pydantic", "version": "2"}], "lockfile_hash": lockfile, "unicodedata_version": "15.1.0",
        "artifact_sha256": {E5B.weight_file: E5B.weight_sha256} if dense_used else {},
        "configuration_hashes": {r: configuration_hash(m) for r, m in manifests.items() if r in retrievers},
        "thread_count": threads,
        "hardware": {"cpu_model": "test cpu", "cpu_count": 8, "ram_total_bytes": 8 * 1024**3},
        "env1_conformance": {"network": {"declared": "disabled", "verified": False}, "threads_fixed": True, "gpu": "none"},
        "verification_run_report": {"synthetic_only": True, "test_vectors_passed": True, "n_tests": 1},
        "deviations_log": [], "git_tag": "preregistration-stage2-test",
    }
    if dense_used:
        stage2["m5_evidence"] = m5_ok(threads=threads).to_record()
        stage2["m7_attestation"] = M7.to_record()
    return {"stage1": stage1, "stage2": stage2}


def mutate(record: dict, path: str, value) -> dict:
    """A deep copy of ``record`` with ``stage1.field.sub`` set to ``value`` (or deleted when ``value`` is the string ``'<DELETE>'``)."""
    new = copy.deepcopy(record)
    parts = path.split(".")
    node = new
    for part in parts[:-1]:
        node = node[part]
    if value == "<DELETE>":
        del node[parts[-1]]
    else:
        node[parts[-1]] = value
    return new
