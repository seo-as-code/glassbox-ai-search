"""Synthetic integration test (implementation audit, item 20).

Information Need -> Query -> synthetic corpus -> Ground Truth -> LEX-1 -> synthetic dense vectors -> HYB-1 -> ranking -> metrics ->
Evidence Recall -> Run Record. Everything is invented (``tests/synthetic_pipeline.py``): no Financial Services, no Hospitality, no Answer
Engine, no web, no real model. The aim is to show that the modules communicate without altering the semantics.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from data.validation import validate_dataset
from retrieval import harness
from retrieval.runrecord import RunRecord, input_entry, instrument_section, lex1_manifest, output_entry, write_run_record
from retrieval.environment import snapshot, utc_now
from tests import synthetic_pipeline as sp

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def pipeline() -> dict:
    return sp.run()


def test_the_synthetic_dataset_is_a_valid_dataset_with_derived_relevance() -> None:
    ds = sp.build_dataset()
    assert validate_dataset(ds, ds.manifest) == []
    assert len(ds.chunks) == 24 and len(ds.queries) == 3


def test_every_retriever_ranks_every_chunk_of_every_query(pipeline) -> None:
    for retriever, per_query in pipeline["rankings"].items():
        assert set(per_query) == {"Q_001", "Q_002", "Q_003"}
        for order in per_query.values():
            assert len(order) == 24 and set(order) == set(sp.TEXTS)


def test_hybrid_is_the_rrf_of_the_two_stored_lists(pipeline) -> None:
    from retrieval import rrf
    from tests.retrieval_support import ranking_of

    for qid in ("Q_001", "Q_002", "Q_003"):
        lex_r = ranking_of(pipeline["rankings"]["LEX-1"][qid], "LEX-1")
        den_r = ranking_of(pipeline["rankings"]["DEN-1"][qid], "DEN-1")
        assert list(rrf.fuse(lex_r, den_r, sp.DATASET_HASH).order) == pipeline["rankings"]["HYB-1"][qid]


def test_the_ground_truth_semantics_survive_the_whole_pipeline(pipeline) -> None:
    m = pipeline["metrics"]["LEX-1"]["Q_001"]["by_threshold"]
    # relevant at t = 2: the superseded chunk (004) and the claim (007) are NOT in R; the two `absent` chunks (003, 006) ARE
    at2 = m[2]
    assert at2["n_relevant"] == 7 and at2["n_cells"] == 4
    # 4 entity-level cells: (fee, WEB_001), (fee, WEB_002), (requirements, WEB_001: a stated absence), (requirements, no subject)
    assert at2["evidence_recall"][20] == 1.0 and at2["evidence_recall"][1] == 0.25   # the top chunk (CHUNK_002) covers one of the four cells
    # the stratum has its own denominator: two products of WEB_001 (the stale label "cuenta   nómina" does not count)
    assert at2["strata"]["product_level"][20] == 1.0
    assert set(at2["strata"]["conditional"]) == {1, 3, 5, 10, 20}
    # entity level: WEB_001 and WEB_002 have affirmative evidence; WEB_003 (a claim only) is weak support, never 0
    entities = at2["entities"]
    assert entities["WEB_003"]["er_aff"][10] == {"undefined": "weak_support_only"}
    assert entities["WEB_001"]["er_aff"][20] == 1.0 and isinstance(entities["WEB_002"]["peer_pct"], float)
    assert pipeline["metrics"]["LEX-1"]["Q_001"]["by_threshold"][3]["n_relevant"] >= 1


def test_no_undefined_is_ever_a_number(pipeline) -> None:
    """Every metric of every ranking is either a float in [0, 1] or an {"undefined": reason} object -- never a bare 0 standing for 'undefined'."""
    def walk(node):
        if isinstance(node, dict):
            if set(node) == {"undefined"}:
                assert isinstance(node["undefined"], str) and node["undefined"]
            else:
                for value in node.values():
                    walk(value)
        elif isinstance(node, float):
            assert 0.0 <= node <= 1.0 + 1e-12

    for per_query in pipeline["metrics"].values():
        for result in per_query.values():
            for key in ("ndcg", "by_threshold"):
                walk(result[key])


def test_the_three_variants_of_a_need_share_one_relevant_set(pipeline) -> None:
    sets = {tuple(sorted((t, v["n_relevant"], v["n_cells"]) for t, v in per["by_threshold"].items())) for per in pipeline["metrics"]["LEX-1"].values()}
    assert len(sets) == 1


def test_the_run_record_round_trip_and_the_evaluator_recomputes_the_same_numbers(pipeline, tmp_path) -> None:
    from data.derivation import DerivedRelevance

    ds = sp.build_dataset()
    rec = pipeline["records"]["LEX-1"]
    env = snapshot(4)
    env["timestamp_utc_end"] = utc_now()
    record = RunRecord(
        identity={"run_id": "synthetic-1", "dataset_id": "synthetic_pipeline", "dataset_version": "0.0.1", "dataset_hash": sp.DATASET_HASH,
                  "dataset_identity": f"synthetic_pipeline@0.0.1#{sp.DATASET_HASH}", "preregistration_id": "none-synthetic",
                  "preregistration_hash": "0" * 64},
        instrument=instrument_section(lex1_manifest(), seeds={}, lockfile_hash="a" * 64),
        inputs=rec["inputs"], environment=env, outputs=rec["outputs"], determinism=rec["determinism"],
    ).finalize()
    path = write_run_record(record, tmp_path / "synthetic-1" / "LEX-1")
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["determinism"]["identical"] is True and stored["integrity"]["sha256"]
    derived = DerivedRelevance(ds)
    for entry in stored["outputs"]:
        rebuilt = harness.ranking_from_output("LEX-1", entry)
        again = harness.evaluate_ranking(ds, derived, rebuilt, sp.NEED, capture_attempts=[])
        assert json.loads(json.dumps(again)) == json.loads(json.dumps(pipeline["metrics"]["LEX-1"][entry["query_id"]]))   # recomputable from the record


def test_the_pipeline_is_deterministic_in_process_and_across_hash_seeds() -> None:
    first = sp.digest()
    assert sp.digest() == first
    digests = set()
    for seed in ("0", "1", "7", "random"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}
        out = subprocess.run([sys.executable, "-c", "from tests.synthetic_pipeline import digest; print(digest())"],
                             cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        digests.add(out.stdout.strip())
    assert digests == {first}                                       # rankings, scores and every metric are identical


def test_the_context_of_a_query_does_not_reach_any_retriever() -> None:
    ds = sp.build_dataset()
    base = sp.run(ds)
    for q in ds.queries:
        q.context = "completely different context"
    assert sp.run(ds)["rankings"] == base["rankings"]
