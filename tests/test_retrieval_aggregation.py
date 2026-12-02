"""Aggregation (specification 11.3) and analytic chance values (appendix C), on invented numbers."""
from __future__ import annotations

import pytest

from retrieval import aggregation as agg
from retrieval.undefined import NO_DEFINED_VALUES, NO_RELEVANT_EVIDENCE, Undefined

NEED_OF = {"Q_1": "N1", "Q_2": "N1", "Q_3": "N1", "Q_4": "N2", "Q_5": "N2", "Q_6": "N2", "Q_7": "N3", "Q_8": "N3", "Q_9": "N3"}


def test_per_need_means_are_over_defined_values_only() -> None:
    values = {"Q_1": 1.0, "Q_2": 0.0, "Q_3": 0.5, "Q_4": 1.0, "Q_5": Undefined("x"), "Q_6": Undefined("x"),
              "Q_7": Undefined("a"), "Q_8": Undefined("a"), "Q_9": Undefined("a")}
    result = agg.per_need(values, NEED_OF)
    assert result["N1"].mean == 0.5 and (result["N1"].n_defined, result["N1"].n_excluded) == (3, 0)
    assert result["N2"].mean == 1.0 and (result["N2"].n_defined, result["N2"].n_excluded) == (1, 2)   # excluded, not zero
    assert result["N3"].mean == Undefined(NO_DEFINED_VALUES) and result["N3"].n_defined == 0


def test_overall_is_reported_with_and_without_the_control_need() -> None:
    per_need = agg.per_need({"Q_1": 1.0, "Q_2": 1.0, "Q_3": 1.0, "Q_4": 0.0, "Q_5": 0.0, "Q_6": 0.0, "Q_7": 0.5, "Q_8": 0.5, "Q_9": 0.5}, NEED_OF)
    result = agg.overall(per_need, control_need_ids={"N3"})
    assert result["with_control"].mean == pytest.approx(0.5) and result["with_control"].n_defined == 3
    assert result["without_control"].mean == pytest.approx(0.5) and result["without_control"].n_defined == 2
    no_control = agg.overall(per_need, control_need_ids=set())
    assert no_control["with_control"].mean == no_control["without_control"].mean


def test_an_undefined_need_is_excluded_from_the_macro_mean_not_counted_as_zero() -> None:
    per_need = agg.per_need({**{f"Q_{i}": 1.0 for i in range(1, 7)}, "Q_7": Undefined("u"), "Q_8": Undefined("u"), "Q_9": Undefined("u")}, NEED_OF)
    overall = agg.overall(per_need, set())["with_control"]
    assert overall.mean == 1.0 and (overall.n_defined, overall.n_excluded) == (2, 1)


def test_the_group_table_per_variation_type() -> None:
    groups = {"Q_1": "formal", "Q_2": "colloquial", "Q_3": "keyword", "Q_4": "formal", "Q_5": "colloquial", "Q_6": "keyword"}
    result = agg.by_group({"Q_1": 1.0, "Q_2": 0.0, "Q_3": Undefined("u"), "Q_4": 0.0, "Q_5": 0.0, "Q_6": Undefined("u")}, groups)
    assert result["formal"].mean == 0.5 and result["colloquial"].mean == 0.0 and result["keyword"].mean == Undefined(NO_DEFINED_VALUES)
    assert result["keyword"].n_excluded == 2


def test_chance_values() -> None:
    assert agg.chance_precision(3, 20) == 0.15 and agg.chance_recall(10, 20) == 0.5
    assert agg.chance_hit_rate(3, 20, 10) == pytest.approx(1 - (17 * 16 * 15 * 14 * 13 * 12 * 11 * 10 * 9 * 8) / (20 * 19 * 18 * 17 * 16 * 15 * 14 * 13 * 12 * 11))
    assert agg.chance_hit_rate(1, 20, 20) == 1.0
    assert agg.chance_precision(0, 20) == Undefined(NO_RELEVANT_EVIDENCE) and agg.chance_hit_rate(0, 20, 10) == Undefined(NO_RELEVANT_EVIDENCE)
