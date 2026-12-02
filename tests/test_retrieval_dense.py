"""DEN-1 infrastructure and the model selection rule MSR-1 (specification 8.4; owner decisions BD-1a, BD-1b, D-E).

No model weight is downloaded and no machine-learning library is imported: the encoder is a deterministic stand-in written for
the test, and the selection rule runs on the facts verified against the primary model files on 2026-10-05.
"""
from __future__ import annotations

import dataclasses
import hashlib
import sys
import unicodedata

import pytest

from retrieval import dense
from retrieval.environment import MAX_THREADS, Env1Violation, check_threads
from retrieval.model_selection import (
    DENSE_UNAVAILABLE_MESSAGE,
    VERIFIED_CANDIDATES,
    apply_msr1,
    materialise_longest_input,
)
from tests.retrieval_support import DH, M7, m5_ok

BGE, E5B, E5L = VERIFIED_CANDIDATES
assert (BGE.repo_id, E5B.repo_id, E5L.repo_id) == ("BAAI/bge-m3", "intfloat/multilingual-e5-base", "intfloat/multilingual-e5-large")


# --- MSR-1 ---------------------------------------------------------------------------------------------------


def test_the_literal_application_of_m2_excludes_bge_m3_and_gives_e5_base_provisionally() -> None:
    decision = apply_msr1(m7=M7)
    by_id = {c.repo_id: c for c in decision.criteria}
    assert by_id[BGE.repo_id].m2 is False and by_id[E5B.repo_id].m2 is True and by_id[E5L.repo_id].m2 is True
    assert all(c.m1 and c.m3 and c.m6 and c.m7 for c in decision.criteria)
    assert all(c.m4 is None for c in decision.criteria)                         # M4 pending: no corpus
    assert all(c.m5 is None for c in decision.criteria)                         # M5 NOT MATERIALIZED: a file size is no evidence
    assert all(c.m5_sanity for c in decision.criteria)                          # ... the 8 GB weight-size check is only a sanity check
    assert decision.status == "provisional" and decision.selected == E5B
    assert decision.dense_available and not decision.hybrid_available            # not yet materialised


def test_the_tie_break_is_the_largest_input_then_the_alphabetical_repository_id() -> None:
    assert E5B.max_input_tokens == E5L.max_input_tokens == 512 and E5B.repo_id < E5L.repo_id
    assert apply_msr1([E5L, E5B], m7=M7).selected == E5B                                  # independent of the order of the pool
    # were bge-m3 to satisfy M2 (it does not), the longer input would decide: the rule is applied as written
    hypothetical = dataclasses.replace(BGE, spanish_on_card=True)
    assert apply_msr1([E5B, E5L, hypothetical], m7=M7).selected == hypothetical


def test_m4_is_evaluated_on_the_frozen_corpus_and_materialises_the_decision() -> None:
    decision = apply_msr1(longest_input_tokens={BGE.repo_id: 500, E5B.repo_id: 500, E5L.repo_id: 500}, m7=M7)
    # M4 materialised, M5 NOT MATERIALIZED: the model has not run under ENV-1, so DEN-1/HYB-1 still cannot run
    assert decision.status == "m4_materialised" and decision.selected == E5B and not decision.hybrid_available
    assert {c.repo_id: c.m4 for c in decision.criteria} == {BGE.repo_id: True, E5B.repo_id: True, E5L.repo_id: True}
    assert decision.to_record()["m5_status"] == "NOT MATERIALIZED"


def test_if_no_candidate_satisfies_m4_dense_and_hybrid_are_unavailable_without_a_replacement() -> None:
    # 513 tokens exceeds both e5 models (512); bge-m3 would hold it but fails M2 and is NOT substituted afterwards
    decision = apply_msr1(longest_input_tokens={BGE.repo_id: 513, E5B.repo_id: 513, E5L.repo_id: 513}, m7=M7)
    assert decision.status == "unavailable" and decision.selected is None
    assert decision.message == DENSE_UNAVAILABLE_MESSAGE == "Dense retrieval unavailable under the preregistered model-selection protocol"
    assert not decision.dense_available and not decision.hybrid_available
    assert {c.repo_id: c.m4 for c in decision.criteria}[BGE.repo_id] is True       # bge-m3 could hold it ... and is still not selected


def test_the_pool_is_closed_and_unknown_facts_are_not_invented() -> None:
    assert len(VERIFIED_CANDIDATES) == 3
    assert all(c.licence == "mit" for c in VERIFIED_CANDIDATES)
    assert apply_msr1([], m7=M7).status == "unavailable"


def test_the_verified_provisional_manifest_values() -> None:
    assert E5B.revision == "d128750597153bb5987e10b1c3493a34e5a4502a"
    assert E5B.weight_file == "model.safetensors"
    assert E5B.weight_sha256 == "a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7"
    assert (E5B.pooling, E5B.normalisation, E5B.dimension, E5B.max_input_tokens) == ("mean", "l2", 768, 512)
    assert (E5B.query_prefix, E5B.passage_prefix) == ("query: ", "passage: ")


def test_m4_counts_the_prefix_and_uses_the_exact_string_passed_to_the_model() -> None:
    seen: list[str] = []

    def counter(text: str) -> int:
        seen.append(text)
        return len(text)

    longest = materialise_longest_input(E5B, ["café " + "x" * 10], ["una consulta"], counter)
    assert "passage: " + unicodedata.normalize("NFC", "café " + "x" * 10) in seen and "query: una consulta" in seen
    assert longest == len("passage: ") + len("café ") + 10
    assert materialise_longest_input(BGE, ["abc"], ["q"], counter) == 3                 # bge-m3 has no prefixes


# --- DEN-1 construction ----------------------------------------------------------------------------------------------


def test_inputs_are_nfc_plus_the_prefix_and_nothing_else() -> None:
    cfg = dense.DenseConfig.from_candidate(E5B)
    decomposed = "café Ñ"                                        # NFD input
    assert dense.passage_input(cfg, decomposed) == "passage: " + unicodedata.normalize("NFC", decomposed)
    assert dense.query_input(cfg, "Cuenta Sin Comisión") == "query: Cuenta Sin Comisión"     # no case folding, no accent removal
    assert cfg.dtype == "float32" and cfg.batch_size == 1 and cfg.seed == 0


class FakeEncoder:
    """Deterministic stand-in: a vector derived from the SHA-256 of the string; token count = number of words + 2."""

    def __init__(self, dimension: int = 8) -> None:
        self.dimension = dimension
        self.calls = 0

    def encode(self, text: str) -> list[float]:
        self.calls += 1
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [(digest[i] - 127.5) / 127.5 for i in range(self.dimension)]

    def token_count(self, text: str) -> int:
        return len(text.split()) + 2


def _cfg(dimension: int = 8, max_tokens: int = 512, prefix: str = "") -> dense.DenseConfig:
    return dense.DenseConfig("fake/model", "rev", dimension, "mean", "l2", prefix, prefix, max_tokens)


TEXTS = {"c1": "cuenta sin comisión", "c2": "hipoteca fija", "c3": "tarjeta de crédito"}


def test_cosine_scores_are_exact_dot_products_of_binary64_unit_vectors() -> None:
    index = dense.DenseIndex(FakeEncoder(), _cfg(), TEXTS)
    scores = index.scores("cuenta sin comisión")
    for cid, text in TEXTS.items():
        a = dense.l2_normalise(FakeEncoder().encode(text))
        q = dense.l2_normalise(FakeEncoder().encode("cuenta sin comisión"))
        assert scores[cid] == dense.dot(q, a)
    assert scores["c1"] == pytest.approx(1.0) and all(-1.0 <= s <= 1.0 + 1e-12 for s in scores.values())


def test_the_ranking_is_total_deterministic_and_uses_tie_1_for_equal_scores() -> None:
    index = dense.DenseIndex(FakeEncoder(), _cfg(), {"a": "same text", "b": "same text", "c": "other"})
    ranking = index.rank("same text", DH)
    assert ranking.n == 3 and ranking.scores["a"] == ranking.scores["b"]                # exact duplicates tie exactly
    assert ranking.order[:2] == tuple(sorted(("a", "b"), key=lambda c: __import__("retrieval.tie", fromlist=["tie_key"]).tie_key(DH, c)))
    again = dense.DenseIndex(FakeEncoder(), _cfg(), {"c": "other", "b": "same text", "a": "same text"}).rank("same text", DH)
    assert again.order == ranking.order                                                  # independent of corpus order
    assert dense.DenseIndex(FakeEncoder(), _cfg(), TEXTS).embedding_hash == dense.DenseIndex(FakeEncoder(), _cfg(), TEXTS).embedding_hash


def test_truncation_is_not_allowed() -> None:
    with pytest.raises(dense.InputTooLong):
        dense.DenseIndex(FakeEncoder(), _cfg(max_tokens=3), {"c": "uno dos tres cuatro"})
    index = dense.DenseIndex(FakeEncoder(), _cfg(max_tokens=6), {"c": "uno dos"})
    with pytest.raises(dense.InputTooLong):
        index.scores("uno dos tres cuatro cinco")


def test_the_dimension_must_match_the_configuration() -> None:
    with pytest.raises(ValueError, match="dimension"):
        dense.DenseIndex(FakeEncoder(dimension=4), _cfg(dimension=8), TEXTS)


def test_zero_vectors_have_no_direction_and_are_refused() -> None:
    with pytest.raises(ValueError):
        dense.l2_normalise([0.0, 0.0])
    assert dense.l2_normalise([3.0, 4.0]) == [0.6, 0.8]


# --- artefacts and ENV-1 --------------------------------------------------------------------------------------------------


def test_artifacts_must_match_their_sha256(tmp_path) -> None:
    (tmp_path / "w.bin").write_bytes(b"weights")
    good = hashlib.sha256(b"weights").hexdigest()
    dense.verify_artifacts(tmp_path, {"w.bin": good})
    with pytest.raises(dense.ArtifactMismatch, match="mismatch"):
        dense.verify_artifacts(tmp_path, {"w.bin": "0" * 64})
    with pytest.raises(dense.ArtifactMismatch, match="missing"):
        dense.verify_artifacts(tmp_path, {"absent.bin": good})


def test_threads_are_fixed_and_at_most_eight() -> None:
    assert MAX_THREADS == 8 and check_threads(1) == 1 and check_threads(8) == 8
    for bad in (0, 9, -1, True, 2.0):
        with pytest.raises(Env1Violation):
            check_threads(bad)  # type: ignore[arg-type]


def test_the_dense_module_imports_no_machine_learning_library() -> None:
    assert "torch" not in sys.modules and "transformers" not in sys.modules


def test_the_reference_encoder_verifies_artefacts_before_loading_any_library(tmp_path, monkeypatch) -> None:
    from retrieval.environment import OFFLINE_ENV

    for name in OFFLINE_ENV:  # the constructor sets these for the process; restore the environment afterwards
        monkeypatch.setenv(name, "restore-me")
    cfg = dense.DenseConfig.from_candidate(E5B)
    with pytest.raises(dense.ArtifactMismatch):
        dense.TransformersEncoder(cfg, tmp_path, {"model.safetensors": E5B.weight_sha256}, threads=4)
    with pytest.raises(Env1Violation):
        dense.TransformersEncoder(cfg, tmp_path, {}, threads=9)
    assert "torch" not in sys.modules


# --- C-2 (M5) and C-3 (M7) ---------------------------------------------------------------------------------------------------


_TOKENS = {c.repo_id: 100 for c in VERIFIED_CANDIDATES}


def test_c2_the_weight_size_is_never_a_pass_for_m5() -> None:
    decision = apply_msr1(longest_input_tokens=_TOKENS, m7=M7)
    selected = next(c for c in decision.criteria if c.repo_id == E5B.repo_id)
    assert selected.m5 is None and selected.m5_sanity is True                      # NOT MATERIALIZED, not True
    assert decision.status == "m4_materialised" and not decision.hybrid_available
    assert decision.to_record()["m5_status"] == "NOT MATERIALIZED" and decision.to_record()["m5_evidence"] is None


def test_c2_real_evidence_materialises_the_decision() -> None:
    decision = apply_msr1(longest_input_tokens=_TOKENS, m7=M7, m5_evidence={E5B.repo_id: m5_ok()})
    assert decision.status == "materialised" and decision.selected == E5B and decision.hybrid_available
    record = decision.to_record()
    assert record["m5_status"] == "materialised" and record["m5_evidence"]["within_budget"] is True
    assert record["m7_attestation"] == M7.to_record() and record["selected"] == E5B.repo_id


@pytest.mark.parametrize("overrides", [
    dict(completed=False), dict(peak_rss_bytes=None), dict(peak_rss_bytes=9 * 1024**3), dict(threads=9), dict(threads=0),
    dict(cpu_only=False), dict(batch_size=8), dict(dtype="float64"),
])
def test_c2_evidence_that_fails_makes_dense_unavailable_without_changing_anything_or_the_model(overrides) -> None:
    decision = apply_msr1(longest_input_tokens=_TOKENS, m7=M7, m5_evidence={E5B.repo_id: m5_ok(**overrides)})
    assert decision.status == "unavailable" and decision.selected is None and not decision.hybrid_available
    assert decision.message == DENSE_UNAVAILABLE_MESSAGE                       # and e5-large is NOT promoted after the fact
    assert next(c for c in decision.criteria if c.repo_id == E5L.repo_id).m5 is None


def test_c2_an_unmeasured_peak_is_not_a_pass() -> None:
    assert m5_ok(peak_rss_bytes=None).within_budget is False
    assert m5_ok().within_budget is True


def test_c2_a_model_whose_float32_weights_alone_exceed_the_budget_is_an_impossibility() -> None:
    huge = dataclasses.replace(E5B, weight_bytes=9 * 1024**3)
    decision = apply_msr1([huge], {huge.repo_id: 100}, m7=M7)
    assert decision.status == "unavailable" and decision.criteria[0].m5 is False and decision.criteria[0].m5_sanity is False


def test_c2_the_peak_memory_is_measured_by_the_operating_system_or_unavailable() -> None:
    from retrieval.environment import peak_rss_bytes

    peak = peak_rss_bytes()
    assert peak is None or peak > 0                                              # never estimated


def test_c2_materialise_m5_encodes_the_corpus_and_produces_no_ranking_or_metric() -> None:
    cfg = _cfg(max_tokens=512)
    evidence = dense.materialise_m5(FakeEncoder(), cfg, TEXTS, threads=4)
    assert evidence.completed and evidence.chunks_encoded == 3 and evidence.cpu_only and evidence.threads == 4
    assert evidence.dtype == "float32" and evidence.batch_size == 1
    assert evidence.peak_rss_bytes is None or evidence.peak_rss_bytes > 0
    assert not hasattr(evidence, "ranking") and not hasattr(evidence, "scores")
    with pytest.raises(Env1Violation):
        dense.materialise_m5(FakeEncoder(), cfg, TEXTS, threads=9)                # the budget is never raised silently
    too_long = dense.materialise_m5(FakeEncoder(), _cfg(max_tokens=3), {"c": "uno dos tres cuatro"}, threads=4)
    assert too_long.completed is False and too_long.within_budget is False


def test_c3_the_m7_attestation_is_explicit_and_complete() -> None:
    from retrieval.model_selection import M7Attestation

    assert M7.to_record() == {"attested_by": "tests (synthetic fixture)", "attested_at": "2026-10-06", "artifacts": ["synthetic-fixture"], "result": True}
    for bad in (dict(attested_by=" "), dict(attested_at="yesterday"), dict(artifacts=()), dict(artifacts=("",)), dict(result="yes")):
        fields = dict(attested_by="x", attested_at="2026-10-06", artifacts=("a",), result=True)
        fields.update(bad)
        with pytest.raises(ValueError):
            M7Attestation(**fields)                                              # type: ignore[arg-type]
    failing = apply_msr1(m7=M7Attestation("x", "2026-10-06T10:00:00", ("a",), False))
    assert failing.status == "unavailable" and not any(c.m7 for c in failing.criteria)
