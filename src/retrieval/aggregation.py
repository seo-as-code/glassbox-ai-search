"""Aggregation and reference values (Controlled Retrieval Specification 11.3, appendix C).

1. Per-query values are always kept.
2. **Per need** = the mean over the need's *defined* variant values.
3. **Overall** = the macro-mean over needs, reported **with and without** the control need(s). Never only the macro-mean:
   per-need and per-``variation_type`` tables are mandatory.
4. Every aggregate reports ``n_defined`` and ``n_excluded`` (``retrieval.undefined.Aggregate``); an undefined value is
   excluded, never counted as 0.
5. **The unit of replication is the Information Need**, not the query: the three variants of a need share one relevant set and
   are not independent. This module computes descriptive means only; it makes no inferential claim.
6. Reference values accompany every table: the analytic **chance** values below and the Recall ceiling (``metrics.recall_ceiling``).

Which needs are *control* needs, and the ``variation_type`` of each query, are **inputs** (pre-registered by the study): the data
model does not yet carry ``need_class`` or ``variation_type`` (Financial Services 24.5, 24.6), and this module does not guess them.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping
from math import comb

from retrieval.undefined import NO_RELEVANT_EVIDENCE, Aggregate, Metric, Undefined, aggregate


def per_need(values_by_query: Mapping[str, Metric], need_of_query: Mapping[str, str]) -> dict[str, Aggregate]:
    """Mean over each need's defined query values (``need_of_query`` maps a query id to its need id)."""
    grouped: dict[str, list[Metric]] = defaultdict(list)
    for query_id, value in values_by_query.items():
        grouped[need_of_query[query_id]].append(value)
    return {need_id: aggregate(values) for need_id, values in sorted(grouped.items())}


def overall(per_need_values: Mapping[str, Aggregate], control_need_ids: Collection[str]) -> dict[str, Aggregate]:
    """Macro-mean over needs, **with** and **without** the control need(s). A need whose mean is undefined is excluded."""
    return {
        "with_control": aggregate(a.mean for a in per_need_values.values()),
        "without_control": aggregate(a.mean for n, a in per_need_values.items() if n not in set(control_need_ids)),
    }


def by_group(values_by_query: Mapping[str, Metric], group_of_query: Mapping[str, str]) -> dict[str, Aggregate]:
    """Per-group table (for example per ``variation_type``): mean over each group's defined query values."""
    grouped: dict[str, list[Metric]] = defaultdict(list)
    for query_id, value in values_by_query.items():
        grouped[group_of_query[query_id]].append(value)
    return {group: aggregate(values) for group, values in sorted(grouped.items())}


# -- analytic chance values (appendix C): no random retriever is run ---------------------------------------------------


def chance_precision(n_relevant: int, n_chunks: int) -> Metric:
    """``E[Precision@K] = m / N``."""
    if n_relevant == 0:
        return Undefined(NO_RELEVANT_EVIDENCE)
    return n_relevant / n_chunks


def chance_recall(k: int, n_chunks: int) -> Metric:
    """``E[Recall@K] = K / N``."""
    return k / n_chunks


def chance_hit_rate(n_relevant: int, n_chunks: int, k: int) -> Metric:
    """``E[Hit@K] = 1 - C(N - m, K) / C(N, K)``."""
    if n_relevant == 0:
        return Undefined(NO_RELEVANT_EVIDENCE)
    return 1 - comb(n_chunks - n_relevant, k) / comb(n_chunks, k)
