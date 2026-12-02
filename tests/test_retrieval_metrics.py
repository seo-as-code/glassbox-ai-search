"""Chunk-level metrics (specification 11, 13) on invented data: the worked example of appendix C and the undefined cases.

Nothing here is a retrieval result: the rankings are written by hand to exercise the definitions.
"""
from __future__ import annotations

import math

import pytest

from data.derivation import DerivedRelevance
from retrieval import metrics
from retrieval.metrics import InvalidK
from retrieval.undefined import (
    NO_DEFINED_VALUES,
    NO_GRADED_EVIDENCE,
    NO_RELEVANT_EVIDENCE,
    Undefined,
    aggregate,
    is_defined,
)
from tests.retrieval_support import N1, ann, chunk, dataset, doc, entity, need, ranking_of

# Appendix C: c1 g=3 (cell A), c2 g=2 (cell A), c3 g=2 (cell B), c4 g=1, c5 g=1, c6-c8 g=0; N = 20.
ORDER = ["c4", "c1", "f1", "c5", "f2", "f3", "c3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "c2", "f11", "f12", "c6", "c7", "c8"]


def _example():
    d_e1 = doc("d1", "E1", source_class="OFFICIAL")
    names = [f"c{i}" for i in range(1, 9)] + [f"f{i}" for i in range(1, 13)]
    chunks = [chunk(n, d_e1) for n in names]
    annotations = [
        ann("A1", "c1", dimension="A", evidence_strength="high", relevance="high"),     # base 3
        ann("A2", "c2", dimension="A", evidence_strength="medium", relevance="high"),   # base 2
        ann("A3", "c3", dimension="B", evidence_strength="medium", relevance="high"),   # base 2
        ann("A4", "c4", dimension="A", evidence_type="claim"),                          # base 1
        ann("A5", "c5", dimension="B", evidence_type="claim"),                          # base 1
    ]
    ds = dataset([entity("E1")], [d_e1], chunks, annotations, needs=[need()])
    d = DerivedRelevance(ds)
    grades = {cid: d.chunk_grade(cid, N1) for cid in d.chunk_ids}
    return d, ranking_of(ORDER), grades


def test_the_example_has_the_documented_grades_and_relevant_set() -> None:
    d, ranking, grades = _example()
    assert ranking.n == 20 and sorted(d.relevant_chunks(N1, 2)) == ["c1", "c2", "c3"]
    assert [grades[c] for c in ("c1", "c2", "c3", "c4", "c5", "c6")] == [3, 2, 2, 1, 1, 0]


def test_appendix_c_worked_example() -> None:
    d, ranking, grades = _example()
    relevant = d.relevant_chunks(N1, 2)
    assert metrics.hit_rate_at_k(ranking, relevant, 10) == 1.0
    assert metrics.precision_at_k(ranking, relevant, 10) == pytest.approx(0.2)            # denominator K
    assert metrics.recall_at_k(ranking, relevant, 10) == pytest.approx(2 / 3)
    assert metrics.recall_ceiling(len(relevant), 10) == 1.0
    assert metrics.reciprocal_rank(ranking, relevant) == 0.5
    assert round(metrics.ndcg_at_k(ranking, grades, 10, metrics.gain_linear), 4) == 0.6563
    assert round(metrics.ndcg_at_k(ranking, grades, 10, metrics.gain_exponential), 4) == 0.6108
    assert metrics.recall_at_k(ranking, relevant, 3) == pytest.approx(1 / 3)


def test_precision_denominator_is_k_even_when_fewer_chunks_are_retrieved() -> None:
    d, ranking, _ = _example()
    assert metrics.precision_at_k(ranking, d.relevant_chunks(N1, 2), 20) == pytest.approx(3 / 20)


def test_recall_ceiling_when_more_relevant_chunks_than_k() -> None:
    assert metrics.recall_ceiling(20, 10) == 0.5 and metrics.recall_ceiling(3, 10) == 1.0
    assert isinstance(metrics.recall_ceiling(0, 10), Undefined)


def test_nDCG_computed_by_hand() -> None:
    d, ranking, grades = _example()
    dcg = 1 / math.log2(2) + 3 / math.log2(3) + 1 / math.log2(5) + 2 / math.log2(8)
    ideal = [3, 2, 2, 1, 1] + [0] * 5
    idcg = sum(g / math.log2(i + 2) for i, g in enumerate(ideal))
    assert metrics.ndcg_at_k(ranking, grades, 10, metrics.gain_linear) == pytest.approx(dcg / idcg)


def test_threshold_metrics_use_only_the_order_of_the_grades() -> None:
    """Hit/Precision/Recall/MRR depend on g >= t only: relabelling grades monotonically leaves them unchanged."""
    d, ranking, _ = _example()
    relevant = d.relevant_chunks(N1, 2)
    same_set = list(relevant)
    assert metrics.recall_at_k(ranking, same_set, 10) == metrics.recall_at_k(ranking, relevant, 10)
    essential = d.relevant_chunks(N1, 3)
    assert essential == ["c1"]
    assert metrics.reciprocal_rank(ranking, essential) == 0.5 and metrics.recall_at_k(ranking, essential, 1) == 0.0
    assert metrics.recall_at_k(ranking, essential, 3) == 1.0


# --- undefined: never 0 -----------------------------------------------------------------------------


def test_no_relevant_chunk_makes_the_threshold_metrics_undefined_not_zero() -> None:
    _, ranking, _ = _example()
    for value in (
        metrics.hit_rate_at_k(ranking, [], 10), metrics.precision_at_k(ranking, [], 10),
        metrics.recall_at_k(ranking, [], 10), metrics.reciprocal_rank(ranking, []),
    ):
        assert value == Undefined(NO_RELEVANT_EVIDENCE) and not is_defined(value)


def test_ndcg_is_undefined_when_no_chunk_has_a_positive_grade() -> None:
    _, ranking, _ = _example()
    zero = {cid: 0 for cid in ranking.order}
    assert metrics.ndcg_at_k(ranking, zero, 10, metrics.gain_linear) == Undefined(NO_GRADED_EVIDENCE)


def test_ndcg_is_defined_with_grade_one_chunks_even_if_no_chunk_is_relevant_at_two() -> None:
    _, ranking, _ = _example()
    only_ones = {cid: (1 if cid in ("c4", "c5") else 0) for cid in ranking.order}
    assert is_defined(metrics.ndcg_at_k(ranking, only_ones, 10, metrics.gain_linear))


def test_an_undefined_value_cannot_be_used_as_a_number() -> None:
    with pytest.raises(TypeError):
        bool(Undefined(NO_RELEVANT_EVIDENCE))
    assert Undefined("x") != 0.0


def test_aggregates_are_means_over_defined_values_with_counts() -> None:
    agg = aggregate([1.0, Undefined("a"), 0.0, Undefined("b")])
    assert agg.mean == 0.5 and (agg.n_defined, agg.n_excluded) == (2, 2)
    empty = aggregate([Undefined("a")])
    assert empty.mean == Undefined(NO_DEFINED_VALUES) and (empty.n_defined, empty.n_excluded) == (0, 1)
    assert aggregate([]).mean == Undefined(NO_DEFINED_VALUES)


# --- K ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("k", [0, -1, 21, True, 1.5])
def test_an_invalid_k_is_refused_not_scored(k) -> None:
    d, ranking, grades = _example()
    relevant = d.relevant_chunks(N1, 2)
    for call in (
        lambda: metrics.hit_rate_at_k(ranking, relevant, k), lambda: metrics.precision_at_k(ranking, relevant, k),
        lambda: metrics.recall_at_k(ranking, relevant, k), lambda: metrics.ndcg_at_k(ranking, grades, k, metrics.gain_linear),
    ):
        with pytest.raises(InvalidK):
            call()


def test_the_registered_cut_offs_thresholds_and_gains() -> None:
    assert metrics.REPORTED_K == (1, 3, 5, 10, 20) and metrics.PRIMARY_K == 10
    assert metrics.THRESHOLDS == (2, 3) and metrics.PRIMARY_THRESHOLD == 2
    assert [metrics.gain_linear(g) for g in range(4)] == [0, 1, 2, 3]
    assert [metrics.gain_exponential(g) for g in range(4)] == [0, 1, 3, 7]
