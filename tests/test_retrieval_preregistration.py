"""Pre-registration (specification 20; owner decision C-10) and the evaluation guard (fail closed), plus the run index (C-13).

The record is a TYPED structure: free strings are refused where a collection is required; a missing or unknown field, a wrong type, an
unknown id, a wrong hash and a forbidden empty collection all fail closed. Nothing here executes an evaluation run: the guard tests check
refusals, and the one test that goes past every precondition stops the run (by patching the ranking function) before any ranking exists.
"""
from __future__ import annotations

import inspect
import shutil

import pytest

from config.settings import DATASETS_ROOT
from retrieval import harness, lex, rrf
from retrieval.corpus import CorpusNotEligible, check_corpus_eligibility, dataset_hash
from retrieval.harness import ConfigurationNotRegistered, EvaluationNotAllowed
from retrieval.metrics import REPORTED_K, THRESHOLDS
from retrieval.model_selection import VERIFIED_CANDIDATES, apply_msr1
from retrieval.preregistration import (
    HASH_CATEGORIES, STAGE1_FIELDS, STAGE2_DENSE_FIELDS, STAGE2_FIELDS, PreregistrationIncomplete, PreregistrationMismatch,
    check_run_matches, record_hash, reporting_entities, require_complete, validate_against_dataset, validate_structure,
)
from retrieval.runindex import RunIdReused, append_event, read_index, register_start
from retrieval.runrecord import configuration_hash, lex1_manifest
from tests.prereg_support import ALL, E5B, LOCK, decision_materialised, mutate, valid_record
from tests.retrieval_support import M7, m5_ok

HOSPITALITY_DIR = DATASETS_ROOT / "hospitality" / "v0.3.2"


@pytest.fixture(scope="module")
def eligibility():
    """The frozen Hospitality dataset, loaded and validated (never retrieved from)."""
    return check_corpus_eligibility(HOSPITALITY_DIR)


@pytest.fixture(scope="module")
def lex_record(eligibility) -> dict:
    return valid_record(eligibility.dataset, eligibility.identity, ("LEX-1",))


@pytest.fixture(scope="module")
def dense_record(eligibility) -> dict:
    return valid_record(eligibility.dataset, eligibility.identity, ALL)


def _problems(record) -> str:
    return " | ".join(validate_structure(record))


# --- the record is valid when it is complete and typed ------------------------------------------------------------------------------------


def test_a_complete_typed_record_is_valid(lex_record, dense_record, eligibility) -> None:
    assert validate_structure(lex_record) == [] and validate_structure(dense_record) == []
    assert validate_against_dataset(lex_record, eligibility.dataset) == []
    assert validate_against_dataset(dense_record, eligibility.dataset) == []
    assert require_complete(lex_record) == record_hash(lex_record)
    assert reporting_entities(lex_record) == lex_record["stage1"]["entity_ids"]


def test_the_required_fields_include_what_the_owner_listed() -> None:
    for name in ("dataset", "queries", "retrievers", "models", "parameters", "environment", "k_set", "thresholds", "competitive_position",
                 "peer_sets", "evidence_recall_variant", "c2_evidence_recall_variant", "need_class", "variation_type", "entity_ids",
                 "undefined_case_treatment", "additional_configurations"):
        assert name in STAGE1_FIELDS, name
    for name in ("lockfile_hash", "artifact_sha256", "configuration_hashes", "unicodedata_version", "thread_count", "env1_conformance"):
        assert name in STAGE2_FIELDS, name
    assert set(STAGE2_DENSE_FIELDS) == {"m5_evidence", "m7_attestation"}


# --- fail closed: absent field, wrong type, unknown id, wrong hash, forbidden empty collection ----------------------------------------------


@pytest.mark.parametrize("field", ["record_id", "date", "dataset", "queries", "retrievers", "models", "parameters", "environment", "k_set",
                                   "primary_k", "thresholds", "metrics", "competitive_position", "peer_sets", "need_class",
                                   "variation_type", "entity_ids", "seeds_repetitions", "comparison_protocol", "git_tag"])
def test_an_absent_stage1_field_is_refused(lex_record, field) -> None:
    assert f"stage1.{field}: missing" in _problems(mutate(lex_record, f"stage1.{field}", "<DELETE>"))


@pytest.mark.parametrize("field", ["libraries", "lockfile_hash", "unicodedata_version", "artifact_sha256", "configuration_hashes",
                                   "thread_count", "hardware", "env1_conformance", "verification_run_report", "deviations_log", "git_tag"])
def test_an_absent_stage2_field_is_refused(lex_record, field) -> None:
    assert f"stage2.{field}" in _problems(mutate(lex_record, f"stage2.{field}", "<DELETE>"))


def test_unknown_fields_and_sections_are_refused(lex_record) -> None:
    assert "unknown field" in _problems(mutate(lex_record, "stage1.free_note", "anything"))
    assert "unknown field" in _problems(mutate(lex_record, "stage2.free_note", "anything"))
    assert "unknown section" in _problems({**lex_record, "stage3": {}})
    assert "(only a dense retriever needs it)" in _problems(mutate(lex_record, "stage2.m5_evidence", {}))


@pytest.mark.parametrize(("path", "bad"), [
    ("stage1.retrievers", "LEX-1"), ("stage1.retrievers", "LEX-1,DEN-1"), ("stage1.retrievers", {"LEX-1": True}),
    ("stage1.queries", "Q_001,Q_002"), ("stage1.queries", ["Q_001"]), ("stage1.peer_sets", "none"), ("stage1.need_class", "standard"),
    ("stage1.variation_type", ["formal_question"]), ("stage1.entity_ids", "HOTEL_001"), ("stage1.k_set", "1,3,5,10,20"),
    ("stage1.k_set", [1, 3, 5, 10, 50]), ("stage1.primary_k", "10"), ("stage1.primary_k", 5), ("stage1.thresholds", [1, 2]),
    ("stage1.models", "intfloat/multilingual-e5-base"), ("stage1.parameters", "k1=1.2"), ("stage1.environment", "ENV-1"),
    ("stage1.metrics", "linear"), ("stage1.competitive_position", "PeerPct"), ("stage1.seeds_repetitions", "0"),
    ("stage1.comparison_protocol", "paired"), ("stage1.black_box_gap_link", "no"), ("stage1.additional_configurations", "none"),
    ("stage1.date", "tomorrow"), ("stage1.dataset", "hospitality_es_hotels"), ("stage1.tie_breaking", "by id"),
    ("stage2.libraries", "pydantic 2"), ("stage2.lockfile_hash", "not-a-hash"), ("stage2.lockfile_hash", "A" * 64),
    ("stage2.configuration_hashes", "LEX-1:abc"), ("stage2.thread_count", "4"), ("stage2.thread_count", 16),
    ("stage2.hardware", "8 cores"), ("stage2.deviations_log", "none"), ("stage2.env1_conformance", "ok"),
    ("stage2.verification_run_report", "passed"), ("stage2.artifact_sha256", "abc"),
])
def test_a_free_string_or_wrong_type_is_refused_where_a_structure_is_required(lex_record, path, bad) -> None:
    assert path.split(".", 1)[1] in _problems(mutate(lex_record, path, bad)), path


@pytest.mark.parametrize(("path", "bad", "needle"), [
    ("stage1.retrievers", ["LEX-1", "BM25-TUNED"], "unknown retriever ids"),
    ("stage1.retrievers", ["LEX-1", "LEX-1"], "non-empty list of unique"),
    ("stage1.retrievers", [], "non-empty list"),
    ("stage1.retrievers", ["HYB-1"], "both must be registered"),
    ("stage1.queries", {}, "non-empty mapping"),
    ("stage1.entity_ids", [], "non-empty list"),
    ("stage1.metrics", {"gain_primary": "exponential", "gain_sensitivity": "linear", "strata": ["product_level"]}, "gain_primary"),
    ("stage1.metrics", {"gain_primary": "linear", "gain_sensitivity": "exponential", "strata": []}, "strata"),
    ("stage1.metrics", {"gain_primary": "linear", "gain_sensitivity": "exponential", "strata": ["magic"]}, "strata"),
    ("stage1.evidence_recall_variant", "product_level", "entity-level"),
    ("stage1.c2_evidence_recall_variant", "chunk_recall", "one of"),
    ("stage1.competitive_position", {"form": "PeerPct", "pi": 1.5, "variant_aggregation": "x", "peer_set_rule": "y"}, "pi must be"),
    ("stage1.competitive_position", {"form": "Percentile", "pi": 0.5, "variant_aggregation": "x", "peer_set_rule": "y"}, "form"),
    ("stage1.environment", {"policy": "ENV-1", "threads": 9, "ram_target_gb": 8, "dtype": "float32", "batch_size": 1, "gpu": "none",
                            "network": {"declared": "disabled", "verified": False}}, "threads"),
    ("stage1.environment", {"policy": "ENV-1", "threads": 4, "ram_target_gb": 16, "dtype": "float32", "batch_size": 1, "gpu": "none",
                            "network": {"declared": "disabled", "verified": False}}, "ram_target_gb"),
    ("stage1.environment", {"policy": "ENV-1", "threads": 4, "ram_target_gb": 8, "dtype": "float32", "batch_size": 1, "gpu": "none",
                            "network": "disabled"}, "network"),
    ("stage1.parameters", {"LEX-1": {"k1": 1.5, "b": 0.75, "preprocessing": "PRE-1", "stopwords": "none", "stemming": "none"}}, "k1"),
    ("stage1.parameters", {"BM25": {"k1": 1.2}}, "unknown retriever"),
    ("stage1.seeds_repetitions", {"seed": 1, "primary_runs": 2, "nondeterminism_repetitions": 10}, "seed"),
    ("stage1.comparison_protocol", {"paired": False, "with_and_without_control": True, "control_need_ids": []}, "paired"),
    ("stage1.black_box_gap_link", {"used": True}, "c2_threshold"),
    ("stage1.need_class", {"IN_001": "easy"}, "values must be in"),
    ("stage1.variation_type", {"Q_001": "slang"}, "values must be in"),
    ("stage1.dataset", "hospitality_es_hotels@0.3.2#" + "G" * 64, "dataset_id@version#"),
    ("stage1.queries", {"Q_001": "not-a-hash"}, "64 lowercase hex"),
    ("stage1.peer_sets", {"2": {}}, "exactly the thresholds"),
    ("stage1.peer_sets", {"2": {"IN_001": "HOTEL_001"}, "3": {}}, "must be a list"),
    ("stage2.configuration_hashes", {"LEX-1": "abc"}, "64 hex"),
    ("stage2.verification_run_report", {"synthetic_only": False, "test_vectors_passed": True, "n_tests": 1}, "synthetic_only"),
    ("stage2.env1_conformance", {"network": {"declared": "disabled", "verified": "yes"}, "threads_fixed": True, "gpu": "none"}, "network"),
    ("stage2.hardware", {"cpu_model": "x", "cpu_count": 0, "ram_total_bytes": 1}, "cpu_count"),
])
def test_a_wrong_value_a_forbidden_empty_collection_or_a_free_string_is_refused(lex_record, path, bad, needle) -> None:
    assert needle in _problems(mutate(lex_record, path, bad)), (path, _problems(mutate(lex_record, path, bad)))


def test_only_three_collections_may_be_empty(lex_record) -> None:
    assert validate_structure(mutate(lex_record, "stage1.additional_configurations", [])) == []
    assert validate_structure(mutate(lex_record, "stage1.comparison_protocol.control_need_ids", [])) == []
    assert validate_structure(mutate(lex_record, "stage2.deviations_log", [])) == []
    assert "stage2.artifact_sha256" not in _problems(mutate(lex_record, "stage2.artifact_sha256", {}))   # no dense retriever: allowed
    assert "non-empty list" in _problems(mutate(lex_record, "stage1.entity_ids", []))


def test_the_pi_is_a_number_or_null_only_when_no_black_box_study_uses_it(lex_record) -> None:
    ok = mutate(lex_record, "stage1.competitive_position.pi", None)
    assert validate_structure(ok) == []
    gap = mutate(ok, "stage1.black_box_gap_link", {"used": True, "c2_threshold": 0.5, "comparator": "pre-registered comparator"})
    assert "pi must be pre-registered" in _problems(gap)


# --- dense: models, M5 evidence, M7, artefact hashes -----------------------------------------------------------------------------------------


def test_a_dense_record_needs_the_model_identity_the_m5_evidence_the_m7_attestation_and_the_weight_hash(dense_record) -> None:
    assert validate_structure(dense_record) == []
    for path, needle in [("stage1.models.repo_id", "unknown model id"), ("stage1.models.revision", "revision does not match"),
                         ("stage1.models.longest_input_tokens", "longest_input_tokens"), ("stage1.models.m5", "NOT MATERIALIZED"),
                         ("stage1.models.status", "M5 is evidenced only in stage 2")]:
        bad = {"stage1.models.repo_id": "someone/else", "stage1.models.revision": "0" * 40, "stage1.models.longest_input_tokens": 513,
               "stage1.models.m5": "materialised", "stage1.models.status": "provisional"}[path]
        assert needle in _problems(mutate(dense_record, path, bad)), path
    assert "m5_evidence" in _problems(mutate(dense_record, "stage2.m5_evidence", "<DELETE>"))
    assert "m7_attestation" in _problems(mutate(dense_record, "stage2.m7_attestation", "<DELETE>"))
    assert "m5_evidence" in _problems(mutate(dense_record, "stage2.m5_evidence.within_budget", False))
    assert "m5_evidence" in _problems(mutate(dense_record, "stage2.m5_evidence.peak_rss_bytes", None))
    assert "m5_evidence" in _problems(mutate(dense_record, "stage2.m5_evidence.threads", 8))        # not the registered threads
    assert "m7_attestation" in _problems(mutate(dense_record, "stage2.m7_attestation.result", False))
    assert "m7_attestation" in _problems(mutate(dense_record, "stage2.m7_attestation.attested_by", ""))
    assert f"{E5B.weight_file} must equal the verified weight hash" in _problems(mutate(dense_record, "stage2.artifact_sha256", {E5B.weight_file: "0" * 64}))
    assert "non-empty when a dense retriever" in _problems(mutate(dense_record, "stage2.artifact_sha256", {}))


def test_the_model_status_must_agree_with_the_registered_retrievers(lex_record, dense_record) -> None:
    assert "no dense retriever is registered" in _problems(mutate(lex_record, "stage1.models", dense_record["stage1"]["models"]))
    assert "model decision is not 'm4_materialised'" in _problems(mutate(dense_record, "stage1.models", {"status": "not_used"}))
    unavailable = {"status": "unavailable", "message": "Dense retrieval unavailable under the preregistered model-selection protocol"}
    assert validate_structure(mutate(lex_record, "stage1.models", unavailable)) == []
    assert "exact message" in _problems(mutate(lex_record, "stage1.models", {"status": "unavailable", "message": "no GPU"}))
    assert "model decision is not 'm4_materialised'" in _problems(mutate(dense_record, "stage1.models", unavailable))


def test_configuration_hashes_must_be_exactly_the_registered_retrievers(dense_record) -> None:
    assert "exactly the registered retrievers" in _problems(mutate(dense_record, "stage2.configuration_hashes", {"LEX-1": "a" * 64}))
    assert "exactly the registered retrievers" in _problems(mutate(dense_record, "stage2.configuration_hashes", {**dense_record["stage2"]["configuration_hashes"], "X": "a" * 64}))


def test_stage_two_threads_equal_stage_one_threads(lex_record) -> None:
    assert "must equal stage1.environment.threads" in _problems(mutate(lex_record, "stage2.thread_count", 2))


def test_c11_the_three_kinds_of_hash_are_distinguished_and_none_is_invented() -> None:
    assert len(HASH_CATEGORIES) == 3
    mandatory, execution, optional = HASH_CATEGORIES.values()
    assert "dataset hash (C-4)" in mandatory and "lockfile hash" in mandatory and "configuration hash of every retriever" in mandatory
    assert any("embedding-matrix" in h for h in execution) and any("pre-registration record hash" in h for h in execution)
    assert len(optional) == 1 and "tokenizer" in optional[0]


# --- against the frozen dataset: unknown id, wrong hash, peer sets recomputed from the Ground Truth ------------------------------------------------


def _dataset_problems(record, dataset) -> str:
    return " | ".join(validate_against_dataset(record, dataset))


def test_an_unknown_or_missing_id_and_a_wrong_hash_are_refused_against_the_dataset(lex_record, eligibility) -> None:
    ds = eligibility.dataset
    first_query = ds.queries[0].id
    first_need = ds.information_needs[0].id
    assert "not the SHA-256" in _dataset_problems(mutate(lex_record, f"stage1.queries.{first_query}", "0" * 64), ds)
    assert "unknown" in _dataset_problems(mutate(lex_record, "stage1.queries.Q_999", "0" * 64), ds)
    missing = {k: v for k, v in lex_record["stage1"]["queries"].items() if k != first_query}
    assert "missing" in _dataset_problems(mutate(lex_record, "stage1.queries", missing), ds)
    assert "need_class: keys must be exactly" in _dataset_problems(mutate(lex_record, "stage1.need_class", {first_need: "standard"}), ds)
    assert "variation_type: keys must be exactly" in _dataset_problems(mutate(lex_record, "stage1.variation_type", {first_query: "formal_question"}), ds)
    assert "not subject entities" in _dataset_problems(mutate(lex_record, "stage1.entity_ids", ["NOBODY_001"]), ds)


def test_control_needs_must_agree_with_need_class(lex_record, eligibility) -> None:
    ds = eligibility.dataset
    first_need = ds.information_needs[0].id
    flagged = mutate(lex_record, f"stage1.need_class.{first_need}", "control_low_discrimination")
    assert "control_need_ids" in _dataset_problems(flagged, ds)
    consistent = mutate(flagged, "stage1.comparison_protocol.control_need_ids", [first_need])
    assert validate_against_dataset(consistent, ds) == []


def test_the_peer_sets_are_recomputed_from_the_ground_truth_and_must_match(lex_record, eligibility) -> None:
    ds = eligibility.dataset
    need_id = ds.information_needs[0].id
    registered = lex_record["stage1"]["peer_sets"]["2"][need_id]
    assert registered, "the frozen Hospitality baseline has supported entities for its first need"
    tampered = mutate(lex_record, f"stage1.peer_sets.2.{need_id}", registered[:-1])
    assert "differs from the peer set of the frozen Ground Truth" in _dataset_problems(tampered, ds)
    wrong_need = mutate(lex_record, "stage1.peer_sets.3", {"IN_999": []})
    assert "cover exactly the dataset's needs" in _dataset_problems(wrong_need, ds)


def test_the_validator_fails_closed_through_the_guard_on_each_defect(lex_record, eligibility, tmp_path) -> None:
    ds = eligibility.dataset
    first_query = ds.queries[0].id
    for bad, needle in [
        (mutate(lex_record, f"stage1.queries.{first_query}", "0" * 64), "not the SHA-256"),
        (mutate(lex_record, "stage1.entity_ids", ["NOBODY_001"]), "not subject entities"),
        (mutate(lex_record, "stage1.peer_sets.2", {n.id: [] for n in ds.information_needs}), "peer set"),
    ]:
        _refused(needle, dataset_dir=HOSPITALITY_DIR, preregistration=bad, output_root=tmp_path)
    assert list(tmp_path.iterdir()) == []


# --- the run must match what was registered -------------------------------------------------------------------------------------------------


def _matches(record, **overrides):
    kwargs = dict(retrievers={"LEX-1"}, configuration_hashes={"LEX-1": configuration_hash(lex1_manifest())}, lockfile_hash=LOCK,
                  threads=4, k_set=REPORTED_K, primary_k=10, thresholds=THRESHOLDS, tie_breaking="TIE-1")
    kwargs.update(overrides)
    check_run_matches(record, **kwargs)


def test_a_run_must_match_its_preregistration_exactly(lex_record) -> None:
    _matches(lex_record)                                                        # the pre-registered run passes
    for change, expected in [
        (dict(retrievers={"BM25-TUNED"}), "not pre-registered"),
        (dict(configuration_hashes={"LEX-1": "0" * 64}), "configuration hash"),
        (dict(lockfile_hash="b" * 64), "lockfile"), (dict(threads=8), "thread count"),
        (dict(k_set=(1, 3, 5, 10, 50)), "K set"), (dict(primary_k=5), "K set"),
        (dict(thresholds=(1, 2)), "thresholds"), (dict(tie_breaking="TIE-2"), "tie-breaking"),
    ]:
        with pytest.raises(PreregistrationMismatch, match=expected):
            _matches(lex_record, **change)
    not_a_list = mutate(lex_record, "stage1.retrievers", "LEX-1")
    with pytest.raises(PreregistrationMismatch, match="list"):
        _matches(not_a_list)


# --- the evaluation guard fails closed ---------------------------------------------------------------------------------------------------------


def _refused(match: str, **kwargs) -> None:
    base = dict(retrievers=["LEX-1"], threads=4, run_id="r", lockfile_hash=LOCK)
    base.update(kwargs)
    with pytest.raises(EvaluationNotAllowed, match=match):
        harness.run_evaluation(**base)


def test_refuses_without_a_preregistration_record(tmp_path) -> None:
    _refused("no Pre-registration Record", dataset_dir=HOSPITALITY_DIR, preregistration=None, output_root=tmp_path)


def test_refuses_an_incomplete_or_untyped_preregistration_record(lex_record, tmp_path) -> None:
    incomplete = mutate(lex_record, "stage2.lockfile_hash", "<DELETE>")
    _refused("incomplete or invalid.*lockfile_hash", dataset_dir=HOSPITALITY_DIR, preregistration=incomplete, output_root=tmp_path)
    free_text = mutate(lex_record, "stage1.retrievers", "LEX-1")
    _refused("incomplete or invalid.*retrievers", dataset_dir=HOSPITALITY_DIR, preregistration=free_text, output_root=tmp_path)
    assert list(tmp_path.iterdir()) == []                                                      # nothing was written


def test_refuses_a_dataset_that_is_not_frozen(lex_record, tmp_path) -> None:
    draft = tmp_path / "draft"
    shutil.copytree(HOSPITALITY_DIR, draft)
    manifest = draft / "dataset.json"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace('"status": "frozen"', '"status": "draft"'), encoding="utf-8")
    _refused("not eligible.*frozen", dataset_dir=draft, preregistration=lex_record, output_root=tmp_path / "out")
    with pytest.raises(CorpusNotEligible):
        check_corpus_eligibility(draft)


def test_refuses_a_dataset_that_is_not_eligible(lex_record, tmp_path) -> None:
    copy = tmp_path / "copy"
    shutil.copytree(HOSPITALITY_DIR, copy)
    target = next(copy.rglob("chunks.jsonl"))
    target.write_bytes(target.read_bytes() + b" ")                                           # one byte changes: C-2 fails
    _refused("not eligible.*C-2", dataset_dir=copy, preregistration=lex_record, output_root=tmp_path / "out")


def test_refuses_when_the_record_names_a_different_dataset_identity(eligibility, tmp_path) -> None:
    assert eligibility.identity == f"hospitality_es_hotels@0.3.2#{dataset_hash(HOSPITALITY_DIR)}"
    other = valid_record(eligibility.dataset, "other_dataset@1.0.0#" + "1" * 64, ("LEX-1",))
    _refused("names dataset", dataset_dir=HOSPITALITY_DIR, preregistration=other, output_root=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_refuses_a_retriever_that_is_not_in_the_registry_or_not_preregistered(lex_record, eligibility, tmp_path) -> None:
    _refused("registry is closed", dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, output_root=tmp_path, retrievers=["BM25-TUNED"])
    _refused("no retriever requested", dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, output_root=tmp_path, retrievers=[])
    only_dense = valid_record(eligibility.dataset, eligibility.identity, ("LEX-1", "DEN-1"))
    _refused("materialised", dataset_dir=HOSPITALITY_DIR, preregistration=only_dense, output_root=tmp_path, retrievers=["HYB-1"])
    assert list(tmp_path.iterdir()) == []


def test_refuses_dense_without_a_materialised_decision_and_hybrid_without_dense(dense_record, tmp_path) -> None:
    tokens = {c.repo_id: 100 for c in VERIFIED_CANDIDATES}
    m4_only = apply_msr1(longest_input_tokens=tokens, m7=M7)                                  # M5 NOT MATERIALIZED
    provisional = apply_msr1(m7=M7)                                                           # M4 not evaluated
    for decision in (m4_only, provisional):
        _refused("materialised", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path,
                 retrievers=["DEN-1"], model_decision=decision, encoder_factory=lambda: None)
    unavailable = apply_msr1(longest_input_tokens={c.repo_id: 10_000 for c in VERIFIED_CANDIDATES}, m7=M7)
    _refused("Dense retrieval unavailable", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path,
             retrievers=["HYB-1"], model_decision=unavailable, encoder_factory=lambda: None)
    _refused("materialised", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path, retrievers=["HYB-1"])
    _refused("encoder", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path, retrievers=["DEN-1"],
             model_decision=decision_materialised(), encoder_factory=None)
    assert list(tmp_path.iterdir()) == []


def test_refuses_a_configuration_that_differs_from_the_preregistered_one(lex_record, eligibility, dense_record, tmp_path) -> None:
    wrong_hash = mutate(lex_record, "stage2.configuration_hashes.LEX-1", "0" * 64)
    _refused("configuration hash", dataset_dir=HOSPITALITY_DIR, preregistration=wrong_hash, output_root=tmp_path)
    _refused("lockfile", dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, output_root=tmp_path, lockfile_hash="b" * 64)
    _refused("thread count", dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, output_root=tmp_path, threads=2)
    large = VERIFIED_CANDIDATES[2]
    other = apply_msr1([large], {large.repo_id: 100}, m7=M7, m5_evidence={large.repo_id: m5_ok(large.repo_id)})
    _refused("model decision differs|configuration hash of DEN-1", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record,
             output_root=tmp_path, retrievers=["DEN-1"], model_decision=other, encoder_factory=lambda: None)
    wrong_m4 = apply_msr1(longest_input_tokens={c.repo_id: 200 for c in VERIFIED_CANDIDATES}, m7=M7, m5_evidence={E5B.repo_id: m5_ok()})
    _refused("differs from the pre-registered model", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path,
             retrievers=["DEN-1"], model_decision=wrong_m4, encoder_factory=lambda: None)
    assert list(tmp_path.iterdir()) == []


def test_refuses_an_encoder_that_is_not_the_preregistered_reference_encoder(dense_record, tmp_path) -> None:
    from tests.test_retrieval_dense import FakeEncoder

    _refused("encoder is not the pre-registered one", dataset_dir=HOSPITALITY_DIR, preregistration=dense_record, output_root=tmp_path,
             retrievers=["DEN-1"], model_decision=decision_materialised(), encoder_factory=lambda: FakeEncoder(768))
    assert [p.name for p in tmp_path.iterdir()] == ["RUN_INDEX.jsonl"]        # the start was recorded; no ranking, no Run Record
    assert [e["event"] for e in read_index(tmp_path)] == ["started", "invalid"]  # ... and the refusal is kept too


def test_there_is_no_input_through_which_a_result_or_a_parameter_could_enter() -> None:
    """Item 10 of the audit: the evaluation run accepts only the pre-registered configuration."""
    params = set(inspect.signature(harness.run_evaluation).parameters)
    assert params == {"dataset_dir", "preregistration", "run_id", "output_root", "retrievers", "threads", "lockfile_hash",
                      "model_decision", "encoder_factory"}
    assert not {"k", "ks", "thresholds", "threshold", "weights", "k1", "b", "pi", "model", "peer_set", "gain", "results", "entity_ids"} & params
    assert lex.K1 == 1.2 and lex.B == 0.75 and rrf.RRF_K == 60                                 # constants, not arguments


def test_evaluate_ranking_refuses_an_unregistered_cut_off_or_threshold() -> None:
    from data.derivation import DerivedRelevance
    from tests.test_retrieval_reproducibility import _synthetic
    from tests.retrieval_support import DH, N1, ranking_of

    ds = _synthetic()
    d = DerivedRelevance(ds)
    ranking = harness.rank_queries(ds, DH, "LEX-1")[0]["Q_1"]
    with pytest.raises(ConfigurationNotRegistered):
        harness.evaluate_ranking(ds, d, ranking, N1, ks=(2,))
    with pytest.raises(ConfigurationNotRegistered):
        harness.evaluate_ranking(ds, d, ranking, N1, ks=(1,), thresholds=(1,))
    with pytest.raises(ValueError, match="exactly the chunks"):
        harness.evaluate_ranking(ds, d, ranking_of(["c1", "c2"]), N1, ks=(1,))


# --- C-13: multiplicity: every run is kept ---------------------------------------------------------------------------------------------------------


def test_c13_a_run_is_recorded_in_the_index_before_any_ranking_exists(lex_record, tmp_path, monkeypatch) -> None:
    """Every precondition holds; the run is stopped by patching the ranking function, so NO retriever runs on Hospitality."""
    calls = []

    def stop(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("stopped before any ranking")

    monkeypatch.setattr(harness, "rank_queries", stop)
    with pytest.raises(RuntimeError, match="stopped before any ranking"):
        harness.run_evaluation(dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, run_id="run-1", output_root=tmp_path,
                               retrievers=["LEX-1"], threads=4, lockfile_hash=LOCK)
    index = read_index(tmp_path)
    assert calls == [1] and [e["event"] for e in index] == ["started"] and index[0]["run_id"] == "run-1"
    assert index[0]["retrievers"] == ["LEX-1"] and index[0]["preregistration_hash"] == record_hash(lex_record)
    assert index[0]["additional_configurations"] == []
    assert not (tmp_path / "run-1").exists()                                                  # no Run Record was written
    with pytest.raises(RunIdReused):                                                          # the same id cannot be used again
        harness.run_evaluation(dataset_dir=HOSPITALITY_DIR, preregistration=lex_record, run_id="run-1", output_root=tmp_path,
                               retrievers=["LEX-1"], threads=4, lockfile_hash=LOCK)
    assert [e["event"] for e in read_index(tmp_path)] == ["started"]


def test_c13_the_index_is_append_only_and_never_rewrites_an_entry(tmp_path) -> None:
    register_start(tmp_path, "a", {"x": 1})
    append_event(tmp_path, "completed", {"run_id": "a"})
    register_start(tmp_path, "b", {"x": 2})
    append_event(tmp_path, "invalid", {"run_id": "b", "reason": "non-determinism"})
    assert [(e["event"], e["run_id"]) for e in read_index(tmp_path)] == [("started", "a"), ("completed", "a"), ("started", "b"), ("invalid", "b")]
    first = (tmp_path / "RUN_INDEX.jsonl").read_text(encoding="utf-8")
    register_start(tmp_path, "c", {})
    assert (tmp_path / "RUN_INDEX.jsonl").read_text(encoding="utf-8").startswith(first)       # earlier lines untouched
    with pytest.raises(ValueError):
        append_event(tmp_path, "deleted", {"run_id": "a"})


def test_c13_the_reported_entities_are_the_preregistered_ones(lex_record, eligibility) -> None:
    assert reporting_entities(lex_record) == [e.id for e in eligibility.dataset.entities if e.role == "subject"]
    with pytest.raises(KeyError):
        reporting_entities({"stage1": {}})
    assert "entity_ids" in STAGE1_FIELDS and "additional_configurations" in STAGE1_FIELDS
