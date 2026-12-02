"""Chunk-level metrics of Controlled Retrieval (specification 11).

All of them are metrics of **our** controlled ranking against the Ground Truth. They are never
reported as metrics of an Answer Engine.

For a query ``q`` of need ``n``, ranked list ``L``, threshold ``t`` in {2, 3}, ``R = R_t(n)`` (the chunks with
``g >= t``) and ``g_i = g(c_i, n)``:

* Hit Rate@K -- 1 if one of the first K chunks has ``g >= t``, else 0; undefined if ``R`` is empty (U1).
* Precision@K -- ``count(i <= K : g_i >= t) / K``; the denominator is **K**, never the number "retrieved";
  undefined if ``R`` is empty (U1).
* Recall@K -- ``count(c in R : rank(c) <= K) / count(R)``; undefined if ``R`` is empty (U1). Its ceiling
  ``min(1, K / count(R))`` is a reference value, not a metric.
* MRR -- ``1 / i*`` with ``i*`` the smallest ``i`` with ``g_i >= t`` over the **full** list; undefined if ``R`` is empty.
* nDCG@K -- ``DCG@K / IDCG@K`` with ``DCG@K = sum_{i<=K} G(g_i) / log2(i + 1)``; ``IDCG@K`` is the same sum over the
  grades of **all** chunks for the need sorted in non-increasing order; undefined if ``IDCG@K = 0`` (U2).

Threshold-based metrics use only the **order** of the grades (``g >= t``). nDCG is the only metric that needs the
spacing between the ordinal grades, so it needs a gain function ``G``: linear ``G(g) = g`` (primary) and
exponential ``G(g) = 2^g - 1`` (registered sensitivity). Neither is neutral and none is a property of the Ground
Truth (specification 11.2). ``K`` must satisfy ``1 <= K <= N`` (U11); an invalid ``K`` is refused, not scored.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Collection, Mapping

from retrieval.numeric import sequential_sum
from retrieval.ranking import Ranking
from retrieval.undefined import NO_GRADED_EVIDENCE, NO_RELEVANT_EVIDENCE, Metric, Undefined

#: The reported cut-offs and the thresholds of the specification (10, 11). Fixed; not parameters of a run.
REPORTED_K = (1, 3, 5, 10, 20)
PRIMARY_K = 10
THRESHOLDS = (2, 3)
PRIMARY_THRESHOLD = 2


class InvalidK(ValueError):
    """``K`` outside ``1 <= K <= N``: an invalid configuration, refused before execution (U11)."""


def check_k(k: int, n: int) -> int:
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= n:
        raise InvalidK(f"invalid_k: K={k!r} must satisfy 1 <= K <= N (N={n})")
    return k


def gain_linear(grade: int) -> float:
    return float(grade)


def gain_exponential(grade: int) -> float:
    return float(2**grade - 1)


Gain = Callable[[int], float]


def hit_rate_at_k(ranking: Ranking, relevant: Collection[str], k: int) -> Metric:
    check_k(k, ranking.n)
    if not relevant:
        return Undefined(NO_RELEVANT_EVIDENCE)
    rel = set(relevant)
    return 1.0 if any(cid in rel for cid in ranking.top(k)) else 0.0


def precision_at_k(ranking: Ranking, relevant: Collection[str], k: int) -> Metric:
    check_k(k, ranking.n)
    if not relevant:
        return Undefined(NO_RELEVANT_EVIDENCE)
    rel = set(relevant)
    return sum(1 for cid in ranking.top(k) if cid in rel) / k


def recall_at_k(ranking: Ranking, relevant: Collection[str], k: int) -> Metric:
    check_k(k, ranking.n)
    if not relevant:
        return Undefined(NO_RELEVANT_EVIDENCE)
    rel = set(relevant)
    return sum(1 for cid in rel if ranking.rank(cid) <= k) / len(rel)


def recall_ceiling(n_relevant: int, k: int) -> Metric:
    """``min(1, K / count(R))``: what ``Recall@K`` can reach at most (specification 11.1)."""
    if n_relevant == 0:
        return Undefined(NO_RELEVANT_EVIDENCE)
    return min(1.0, k / n_relevant)


def reciprocal_rank(ranking: Ranking, relevant: Collection[str]) -> Metric:
    """``RR(q) = 1 / i*`` over the full ranked list (no cut-off)."""
    if not relevant:
        return Undefined(NO_RELEVANT_EVIDENCE)
    rel = set(relevant)
    for position, cid in enumerate(ranking.order, start=1):
        if cid in rel:
            return 1.0 / position
    raise AssertionError("a ranking covers every chunk, so a non-empty relevant set must be found")


def ndcg_at_k(ranking: Ranking, grades: Mapping[str, int], k: int, gain: Gain) -> Metric:
    """``grades`` maps **every** chunk of the corpus to ``g(c, n)`` (0 for unannotated chunks)."""
    check_k(k, ranking.n)
    # fixed-order binary64 sums (retrieval.numeric): the built-in sum() is version-dependent for floats
    dcg = sequential_sum(gain(grades[cid]) / math.log2(i + 1) for i, cid in enumerate(ranking.top(k), start=1))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sequential_sum(gain(g) / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    if idcg == 0:
        return Undefined(NO_GRADED_EVIDENCE)
    return dcg / idcg
