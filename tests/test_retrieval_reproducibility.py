"""Reproducibility (specification 16, 17, 19.1): Configuration Manifest, Run Record, environment snapshot, determinism check and the
synthetic building blocks of a verification run.

Everything runs on synthetic in-memory data: no evaluation run is executed, no retriever runs on a real dataset, and nothing is written to
``results/``. (The pre-registration and the evaluation guard are in ``test_retrieval_preregistration.py``.)
"""
from __future__ import annotations

import json
import unicodedata

import pytest

from data.derivation import DerivedRelevance
from retrieval import dense, harness, lex, rrf
from retrieval.corpus import corpus_texts
from retrieval.environment import Env1Violation, snapshot, utc_now
from retrieval.metrics import InvalidK
from retrieval.model_selection import VERIFIED_CANDIDATES, apply_msr1
from retrieval.neutrality import QueryNotNeutral, check_query_strings
from retrieval.runrecord import (
    RunRecord, RunRecordIncomplete, canonical_json, compare_runs, configuration_hash, den1_manifest, hyb1_manifest, input_entry,
    instrument_section, lex1_manifest, output_entry, write_run_record,
)
from tests.prereg_support import LOCK, decision_materialised
from tests.retrieval_support import DH, M7, N1, ann, chunk, dataset, doc, entity, m5_ok, need, query, ranking_of

E5B = VERIFIED_CANDIDATES[1]


# --- Configuration Manifest and hash ---------------------------------------------------------------------------------


def test_canonical_json_is_sorted_compact_utf8() -> None:
    assert canonical_json({"b": 1, "a": "ñ"}) == '{"a":"ñ","b":1}'
    with pytest.raises(ValueError):
        canonical_json({"x": float("nan")})


def test_the_configuration_hash_is_stable_and_changes_with_any_parameter() -> None:
    base = lex1_manifest()
    assert configuration_hash(base) == configuration_hash(dict(reversed(list(base.items()))))
    assert configuration_hash(base) != configuration_hash({**base, "k1": 1.3})
    assert len(configuration_hash(base)) == 64


def test_manifests_state_every_parameter_explicitly() -> None:
    m = lex1_manifest()
    assert (m["k1"], m["b"], m["preprocessing"], m["stopwords"], m["stemming"]) == (1.2, 0.75, "PRE-1", "none", "none")
    assert "ascending lexicographic" in m["query_terms"] and m["tie_breaking"] == "TIE-1" and m["ranking_depth"] == "N"
    cfg = dense.DenseConfig.from_candidate(E5B)
    d = den1_manifest(cfg, "tokenizer", {E5B.weight_file: E5B.weight_sha256})
    assert (d["pooling"], d["query_prefix"], d["passage_prefix"], d["truncation"], d["dtype"], d["batch_size"]) == (
        "mean", "query: ", "passage: ", "none", "float32", 1)
    assert d["revision"] == E5B.revision and d["weight_sha256"] == {E5B.weight_file: E5B.weight_sha256}
    h = hyb1_manifest()
    assert h["rrf_constant"] == 60 and h["weights"] == "constants 1 (not parameters)" and h["inputs"] == ["LEX-1", "DEN-1"]


def test_the_manifest_hash_of_each_retriever_binds_its_model_and_parameters() -> None:
    a = harness.retriever_manifests(["DEN-1"], decision_materialised())["DEN-1"]
    assert a["model"] == "intfloat/multilingual-e5-base" and a["revision"] == E5B.revision
    large = VERIFIED_CANDIDATES[2]
    other = apply_msr1([large], {large.repo_id: 100}, m7=M7, m5_evidence={large.repo_id: m5_ok(large.repo_id)})
    assert configuration_hash(harness.retriever_manifests(["DEN-1"], other)["DEN-1"]) != configuration_hash(a)


# --- Run Record ------------------------------------------------------------------------------------------------------


def _env() -> dict:
    env = snapshot(4)
    env["timestamp_utc_end"] = utc_now()
    return env


def _record(**overrides) -> RunRecord:
    ranking = ranking_of(["a", "b", "c"], "LEX-1")
    parts = dict(
        identity={"run_id": "r1", "dataset_id": "x", "dataset_version": "0.0.1", "dataset_hash": DH,
                  "dataset_identity": f"x@0.0.1#{DH}", "preregistration_id": "PR-1", "preregistration_hash": "b" * 64},
        instrument=instrument_section(lex1_manifest(), seeds={}, lockfile_hash=LOCK),
        inputs=[input_entry("Q_1", "cuenta", "cuenta")],
        environment=_env(),
        outputs=[output_entry("Q_1", ranking)],
        determinism={"runs": 2, "identical": True, "differences": []},
    )
    parts.update(overrides)
    return RunRecord(**parts)


def test_the_run_record_carries_the_required_groups_and_verifies_its_integrity() -> None:
    record = _record().finalize()
    body = record.to_dict()
    assert set(body) == {"identity", "instrument", "inputs", "environment", "outputs", "output_summary", "determinism", "integrity"}
    assert body["inputs"][0]["query_sha256"] and body["outputs"][0]["ranked_chunk_ids"] == ["a", "b", "c"]
    assert body["outputs"][0]["n_score_positive"] == 3                                  # computed for every retriever, never null
    assert body["instrument"]["k_set"] == [1, 3, 5, 10, 20] and body["instrument"]["thresholds"] == [2, 3]
    assert record.verify_integrity()
    record.outputs[0]["ranked_chunk_ids"] = ["c", "b", "a"]          # tampering is detected
    assert not record.verify_integrity()


def test_a_run_cannot_be_registered_without_the_required_fields() -> None:
    assert _record().missing_fields() == []
    for section, key in [("identity", "dataset_hash"), ("identity", "preregistration_hash"), ("identity", "preregistration_id"),
                         ("instrument", "configuration_hash"), ("instrument", "lockfile_hash"), ("instrument", "k_set"),
                         ("environment", "unicodedata_version"), ("environment", "threads"), ("environment", "cpu_model"),
                         ("environment", "timestamp_utc_end"), ("environment", "python"), ("environment", "packages"),
                         ("environment", "architecture"), ("environment", "relevant_versions"), ("environment", "python_implementation")]:
        record = _record()
        getattr(record, section).pop(key)
        assert f"{section}.{key}" in record.missing_fields(), (section, key)
        with pytest.raises(RunRecordIncomplete):
            record.finalize()
    blank_lock = _record()
    blank_lock.instrument["lockfile_hash"] = None
    with pytest.raises(RunRecordIncomplete, match="lockfile_hash"):
        blank_lock.finalize()


def test_the_run_record_distinguishes_declared_from_verified_for_the_network() -> None:
    """C-12: ``network: disabled`` is a configuration declaration; the code never claims to have measured it."""
    record = _record()
    assert record.environment["network"] == {"declared": "disabled", "verified": False}
    for bad in ("disabled", {"declared": "disabled"}, {"declared": "disabled", "verified": "yes"}):
        record.environment["network"] = bad
        assert any("declared from verified" in m for m in record.missing_fields())


def test_the_environment_records_the_platform_and_the_relevant_versions() -> None:
    """C-9: Python, OS, architecture and the versions that matter; ``math.log``/``math.log2`` are the platform's own."""
    env = snapshot(4)
    assert env["python_implementation"] == "CPython" and env["architecture"] and env["os"]
    assert set(env["relevant_versions"]) >= {"pydantic", "torch", "transformers", "tokenizers", "sentencepiece", "numpy", "safetensors"}
    assert env["relevant_versions"]["torch"] == "not_installed"          # recorded as such, never inferred


def test_a_run_record_needs_inputs_outputs_and_a_matching_query_hash_and_an_identical_second_run() -> None:
    with pytest.raises(RunRecordIncomplete, match="inputs"):
        _record(inputs=[]).finalize()
    with pytest.raises(RunRecordIncomplete, match="outputs"):
        _record(outputs=[]).finalize()
    bad = input_entry("Q_1", "cuenta", "cuenta")
    bad["query_sha256"] = "0" * 64
    with pytest.raises(RunRecordIncomplete, match="does not hash"):
        _record(inputs=[bad]).finalize()
    with pytest.raises(RunRecordIncomplete, match="determinism"):
        _record(determinism={"runs": 2, "identical": False, "differences": ["x"]}).finalize()


def _dense_record(decision=None, **overrides) -> RunRecord:
    decision = decision or decision_materialised()
    manifest = harness.retriever_manifests(["DEN-1"], decision)["DEN-1"]
    instrument = {**instrument_section(manifest, seeds={"DEN-1": 0}, lockfile_hash=LOCK), "model_selection": decision.to_record()}
    parts = dict(instrument=instrument, output_summary={"embedding_matrix_sha256": "c" * 64})
    parts.update(overrides)
    return _record(**parts)


def test_a_dense_run_record_needs_the_model_identity_the_embedding_hash_and_the_selection_evidence() -> None:
    assert _dense_record().missing_fields() == []
    assert "output_summary.embedding_matrix_sha256" in _dense_record(output_summary={}).missing_fields()
    manifest = harness.retriever_manifests(["DEN-1"], decision_materialised())["DEN-1"]
    for key in ("model", "revision", "weight_sha256", "pooling", "query_prefix"):
        record = _record(instrument={**instrument_section({**manifest, key: ""}, seeds={"DEN-1": 0}, lockfile_hash=LOCK),
                                      "model_selection": decision_materialised().to_record()},
                         output_summary={"embedding_matrix_sha256": "c" * 64})
        assert f"instrument.configuration.{key}" in record.missing_fields()


def test_c3_the_run_record_keeps_who_when_what_and_the_result_of_the_m7_attestation() -> None:
    record = _dense_record()
    attestation = record.instrument["model_selection"]["m7_attestation"]
    assert attestation == M7.to_record() and set(attestation) == {"attested_by", "attested_at", "artifacts", "result"}
    for key in ("attested_by", "attested_at", "artifacts"):
        broken = _dense_record()
        broken.instrument["model_selection"]["m7_attestation"][key] = ""
        assert f"instrument.model_selection.m7_attestation.{key}" in broken.missing_fields()
    false_attestation = _dense_record()
    false_attestation.instrument["model_selection"]["m7_attestation"]["result"] = False
    assert any("result (must be True)" in m for m in false_attestation.missing_fields())


def test_c2_a_dense_record_is_refused_unless_m5_was_materialised_by_real_evidence() -> None:
    pending = apply_msr1(longest_input_tokens={c.repo_id: 100 for c in VERIFIED_CANDIDATES}, m7=M7)   # M5 NOT MATERIALIZED
    record = _dense_record(pending)
    missing = " ".join(record.missing_fields())
    assert "model_selection.status" in missing and "m5_evidence.within_budget" in missing
    with pytest.raises(RunRecordIncomplete):
        record.finalize()


def test_an_unfinalised_record_cannot_be_serialised() -> None:
    with pytest.raises(ValueError):
        _record().to_dict()


def test_a_run_record_is_write_once(tmp_path) -> None:
    path = write_run_record(_record().finalize(), tmp_path / "run1")
    assert json.loads(path.read_text(encoding="utf-8"))["integrity"]["sha256"]
    with pytest.raises(FileExistsError):
        write_run_record(_record().finalize(), tmp_path / "run1")


def test_the_environment_snapshot_records_the_required_fields() -> None:
    env = snapshot(8)
    assert env["unicodedata_version"] == unicodedata.unidata_version and env["threads"] == 8
    assert env["gpu"] == "none" and env["dtype"] == "float32" and env["batch_size"] == 1
    assert env["python"] and env["os"] and env["cpu_model"] and env["timestamp_utc_start"].endswith("+00:00")
    assert any(p["name"].lower() == "pydantic" for p in env["packages"])
    with pytest.raises(Env1Violation):
        snapshot(9)


def test_the_determinism_check_detects_any_difference() -> None:
    a = [output_entry("Q_1", ranking_of(["a", "b"]))]
    assert compare_runs(a, [output_entry("Q_1", ranking_of(["a", "b"]))], "h", "h")["identical"] is True
    swapped = compare_runs(a, [output_entry("Q_1", ranking_of(["b", "a"]))], "h", "h")
    assert swapped["identical"] is False and "ranked lists differ" in swapped["differences"][0]
    assert compare_runs(a, a, "h1", "h2")["differences"] == ["embedding-matrix hashes differ"]
    assert compare_runs(a, [], None, None)["identical"] is False


# --- C-1: the embedding-matrix hash ---------------------------------------------------------------------------------------------


def test_c1_the_embedding_hash_is_the_documented_procedure() -> None:
    """N x dimension matrix, RAW output (before normalisation), float64 derived from the float32 values, little-endian, chunk-file
    order, concatenated with no header or separator, SHA-256 of the bytes; the queries are not part of it."""
    import hashlib
    import struct

    from tests.test_retrieval_dense import FakeEncoder, _cfg

    texts = {"c1": "uno dos", "c2": "tres cuatro", "c3": "cinco seis"}
    encoder = FakeEncoder()
    index = dense.DenseIndex(encoder, _cfg(), texts)
    raw = [encoder.encode(dense.passage_input(_cfg(), t)) for t in texts.values()]          # chunk-file order, before normalisation
    expected = hashlib.sha256(b"".join(struct.pack("<8d", *v) for v in raw)).hexdigest()   # little-endian float64, no separators
    assert index.embedding_hash == expected
    assert len(b"".join(struct.pack("<8d", *v) for v in raw)) == len(texts) * 8 * 8          # N * dimension * 8 bytes
    before = index.embedding_hash
    index.scores("una consulta cualquiera")                                                  # queries are not part of the hash
    assert index.embedding_hash == before
    reordered = dense.DenseIndex(encoder, _cfg(), dict(reversed(list(texts.items()))))
    assert reordered.embedding_hash != before                                                # the chunk-file order is part of the identity
    assert "float64" in dense.EMBEDDING_HASH_DEFINITION and "little-endian" in dense.EMBEDDING_HASH_DEFINITION
    assert "pre-normalisation" in dense.EMBEDDING_HASH_DEFINITION and "chunk-file order" in dense.EMBEDDING_HASH_DEFINITION


def test_c1_the_embedding_hash_is_an_identifier_never_a_metric_or_a_ranking_input() -> None:
    """It is read only to compare two runs and to be stored: no metric, ranking, tie-break or selection reads it."""
    import ast
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src" / "retrieval"
    readers = set()
    for path in src.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "embedding_hash" or isinstance(node, ast.Constant) and node.value == "embedding_matrix_sha256":
                readers.add(path.name)
    assert readers <= {"dense.py", "harness.py", "runrecord.py", "preregistration.py"}, readers
    assert not readers & {"metrics.py", "evidence.py", "position.py", "ranking.py", "tie.py", "rrf.py", "lex.py", "aggregation.py"}


# --- neutrality gate ----------------------------------------------------------------------------------------------------


def test_the_run_time_neutrality_gate_aborts_on_one_hit_including_the_model_prefix() -> None:
    ds = dataset([entity("E1", name="Banco Alfa"), entity("E2", name="NOVA")], [], [])
    ds.entities[1].aliases.append("NOVA Direct")
    check_query_strings(ds, {"Q_1/LEX-1": ["cuenta sin comisiones", "mis novedades"]})              # whole tokens only: no hit
    with pytest.raises(QueryNotNeutral, match="Q_2/DEN-1"):
        check_query_strings(ds, {"Q_1/LEX-1": ["cuenta"], "Q_2/DEN-1": ["query: abrir cuenta NOVA Direct"]})
    with pytest.raises(QueryNotNeutral):
        check_query_strings(ds, {"Q_3": ["hipoteca del banco alfa"]})


# --- a verification run on synthetic data: building blocks, no real dataset ------------------------------------------------------


def _synthetic():
    d1, d2 = doc("d1", "E1", source_class="OFFICIAL"), doc("d2", "E2", source_class="OFFICIAL")
    chunks = [
        chunk("c1", d1, "La cuenta nómina no tiene comisión si domicilias la nómina"),
        chunk("c2", d1, "La hipoteca exige novedades estables"),
        chunk("c3", d2, "Abrir una cuenta online es sencillo"),
        chunk("c4", d2, "La tarjeta de crédito tiene una cuota anual"),
    ]
    annotations = [ann("A1", "c1", dimension="fee"), ann("A2", "c3", dimension="open", evidence_strength="medium")]
    queries = [query("Q_1", "cuenta sin comisión", context="uno"), query("Q_2", "cuenta sin comisión", context="muy distinto")]
    return dataset([entity("E1"), entity("E2")], [d1, d2], chunks, annotations, queries, [need()])


def test_the_string_passed_to_a_retriever_is_query_text_only_never_the_context() -> None:
    ds = _synthetic()
    rankings, positives = harness.rank_queries(ds, DH, "LEX-1")
    assert rankings["Q_1"].order == rankings["Q_2"].order and rankings["Q_1"].scores == rankings["Q_2"].scores
    assert positives["Q_1"] == 2 and all(r.n == 4 for r in rankings.values())                  # ranks over all N chunks


def test_the_registry_is_closed() -> None:
    with pytest.raises(ValueError, match="registry is closed"):
        harness.rank_queries(_synthetic(), DH, "BM25-PLUS")


def test_hybrid_on_synthetic_data_with_a_stand_in_encoder_and_the_separate_evaluator() -> None:
    from tests.test_retrieval_dense import FakeEncoder, _cfg

    ds = _synthetic()
    index = dense.DenseIndex(FakeEncoder(), _cfg(), corpus_texts(ds))
    lex_r, _ = harness.rank_queries(ds, DH, "LEX-1")
    den_r, _ = harness.rank_queries(ds, DH, "DEN-1", index)
    hyb_r, _ = harness.rank_queries(ds, DH, "HYB-1", index)
    assert hyb_r["Q_1"].order == rrf.fuse(lex_r["Q_1"], den_r["Q_1"], DH).order
    entry = output_entry("Q_1", lex_r["Q_1"])
    rebuilt = harness.ranking_from_output("LEX-1", entry)                                      # the evaluator reads stored rankings only
    assert rebuilt.order == lex_r["Q_1"].order and rebuilt.scores == lex_r["Q_1"].scores
    result = harness.evaluate_ranking(ds, DerivedRelevance(ds), rebuilt, N1, ks=(1, 3))
    assert set(result["by_threshold"]) == {2, 3} and result["by_threshold"][2]["n_relevant"] == 2
    assert result["by_threshold"][3]["n_relevant"] == 1
    with pytest.raises(InvalidK, match="invalid_k"):                                           # K = 5 > N = 4: refused, not scored
        harness.evaluate_ranking(ds, DerivedRelevance(ds), rebuilt, N1)
    at2, at3 = result["by_threshold"][2]["entities"], result["by_threshold"][3]["entities"]
    assert isinstance(at2["E1"]["peer_pct"], float) and isinstance(at2["E2"]["peer_pct"], float)   # two peers at t = 2
    assert at3["E1"]["peer_pct"] == {"undefined": "fewer_than_two_peers"}                             # one peer at t = 3
    assert at3["E2"]["peer_pct"] == {"undefined": "weak_support_only"} and at3["E2"]["er_aff"][1] == {"undefined": "weak_support_only"}
    json.dumps(result)


def test_serialisation_of_undefined_never_yields_a_number() -> None:
    from retrieval.undefined import Undefined

    assert harness.serialise(Undefined("no_relevant_evidence")) == {"undefined": "no_relevant_evidence"}
    assert harness.serialise(0.0) == 0.0
