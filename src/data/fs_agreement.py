"""Inter-annotator agreement for the double-annotation sample (specification 19.6, 27.2 Q-Annotation
consistency): Cohen's kappa for ``evidence_type``, ``evidence_scope``, ``evidence_polarity`` and weighted
kappa for the derived grade.

Pure functions over two equally long label sequences (the same items, annotated twice). They compute and
return a number; they never lower a threshold, never drop a disagreement and never decide anything: the
locked bound is ``min_cohen_kappa = min_weighted_kappa = 0.70`` (``data.fs_thresholds``) and a kappa below
it is resolved by revising the guidelines and re-annotating the sample (27.2), never by changing the bound.

A kappa that is **undefined** (both annotators used a single, identical category, so the expected agreement
is 1) is returned as ``None``: it is neither 0 nor 1 and is reported as undefined.

``weighted_kappa`` takes the weighting scheme as a **required** argument. The specification fixes "weighted
kappa for the derived grade" but not whether the weights are linear or quadratic; that is a choice the
pre-registered pilot report must state (it is flagged to the owner, not defaulted here).
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Sequence
from typing import Literal


def _check(a: Sequence, b: Sequence) -> None:
    if len(a) != len(b):
        raise ValueError(f"the two annotation passes must cover the same items ({len(a)} != {len(b)})")
    if not a:
        raise ValueError("an empty sample has no agreement")


def agreement_rate(a: Sequence[Hashable], b: Sequence[Hashable]) -> float:
    """Observed agreement (proportion of identical labels)."""
    _check(a, b)
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def cohens_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Cohen's kappa ``(po - pe) / (1 - pe)``; ``None`` when ``pe = 1`` (undefined)."""
    _check(a, b)
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe == 1:
        return None
    return (po - pe) / (1 - pe)


def weighted_kappa(
    a: Sequence[int], b: Sequence[int], categories: Sequence[int], *, weights: Literal["linear", "quadratic"]
) -> float | None:
    """Weighted kappa over an ordinal scale ``categories`` (the derived grade 0..3): ``1 - sum(w O) / sum(w E)``
    with disagreement weights ``|i-j|/(k-1)`` (linear) or its square (quadratic). ``None`` when undefined."""
    _check(a, b)
    if weights not in {"linear", "quadratic"}:
        raise ValueError("weights must be 'linear' or 'quadratic'")
    cats = sorted(categories)
    if len(cats) < 2:
        raise ValueError("an ordinal scale needs at least two categories")
    if not set(a) <= set(cats) or not set(b) <= set(cats):
        raise ValueError("a label is outside the declared categories")
    index = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    n = len(a)

    def weight(i: int, j: int) -> float:
        d = abs(i - j) / (k - 1)
        return d if weights == "linear" else d * d

    observed = Counter((index[x], index[y]) for x, y in zip(a, b))
    row = Counter(index[x] for x in a)
    col = Counter(index[y] for y in b)
    obs = sum(weight(i, j) * observed[(i, j)] / n for i in range(k) for j in range(k))
    exp = sum(weight(i, j) * (row[i] / n) * (col[j] / n) for i in range(k) for j in range(k))
    if exp == 0:
        return None
    return 1 - obs / exp
