"""Undefined metrics (Controlled Retrieval Specification 13).

A zero denominator -- or a metric that would be 0 only because the corpus contains nothing
relevant -- is **never** converted to 0 %. It is ``Undefined`` with a reason code. Aggregates
are means over the *defined* items only and report ``n_defined`` and ``n_excluded``; an
aggregate with ``n_defined = 0`` is itself undefined.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from retrieval.numeric import sequential_sum

# Reason codes of section 13 (and the product-level codes of 12.4.1).
NO_RELEVANT_EVIDENCE = "no_relevant_evidence"  # U1
NO_GRADED_EVIDENCE = "no_graded_evidence"  # U2
NO_EVIDENCE_CELLS = "no_evidence_cells"  # U3
NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS = "no_affirmative_evidence_in_corpus"  # U4 (S1)
ABSENT_STATED_ONLY = "absent_stated_only"  # U5 (S2)
CAPTURE_FAILED = "capture_failed"  # U6 (S3)
CAPTURE_INCOMPLETE = "capture_incomplete"  # U7 (flag on a defined value)
WEAK_SUPPORT_ONLY = "weak_support_only"  # U8
STALE_ONLY = "stale_only"  # U10
INVALID_K = "invalid_k"  # U11
FEWER_THAN_TWO_PEERS = "fewer_than_two_peers"  # U12
PRODUCT_LABEL_UNAVAILABLE = "product_label_unavailable"  # U13
NO_PRODUCT_CELLS = "no_product_cells"  # U14
NO_DEFINED_VALUES = "no_defined_values"  # aggregate with n_defined = 0


@dataclass(frozen=True)
class Undefined:
    """A metric that cannot be computed, with the reason. Never a number."""

    reason: str

    def __bool__(self) -> bool:  # an Undefined must never be used as a truthy/zero value by accident
        raise TypeError(f"Undefined({self.reason!r}) has no truth value; test it with is_defined().")


Metric = float | Undefined


def is_defined(value: object) -> bool:
    return not isinstance(value, Undefined)


@dataclass(frozen=True)
class Aggregate:
    """Mean over the defined values, with how many were defined and excluded."""

    mean: Metric
    n_defined: int
    n_excluded: int


def aggregate(values: Iterable[Metric]) -> Aggregate:
    items = list(values)
    defined = [v for v in items if is_defined(v)]
    excluded = len(items) - len(defined)
    if not defined:
        return Aggregate(Undefined(NO_DEFINED_VALUES), 0, excluded)
    return Aggregate(sequential_sum(defined) / len(defined), len(defined), excluded)  # type: ignore[arg-type]
