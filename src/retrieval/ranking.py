"""A ranked list ``L(q, r)``: a total order over **all** ``N`` chunks (specification 9).

Depth is ``N``; ``K`` is only a cut-off applied at evaluation. Scores are internal to a retriever
and are not comparable across retrievers; only ranks are. A rank in this system is never the
ranking of an Answer Engine.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ranking:
    """``order[i]`` is the chunk at rank ``i + 1``."""

    retriever_id: str
    order: tuple[str, ...]
    scores: Mapping[str, float]
    _rank: dict[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if len(set(self.order)) != len(self.order):
            raise ValueError("a ranking must contain each chunk exactly once")
        if set(self.scores) != set(self.order):
            raise ValueError("a ranking must carry a score for every ranked chunk")
        if not all(math.isfinite(s) for s in self.scores.values()):
            raise ValueError("a ranking cannot carry a non-finite score (NaN/inf would make the order undefined)")
        object.__setattr__(self, "_rank", {cid: i + 1 for i, cid in enumerate(self.order)})

    @property
    def n(self) -> int:
        return len(self.order)

    def rank(self, chunk_id: str) -> int:
        """1-based rank of ``chunk_id``."""
        return self._rank[chunk_id]

    def top(self, k: int) -> Sequence[str]:
        return self.order[:k]

    def tie_straddles(self, k: int) -> bool:
        """True when equal scores sit at ranks ``K`` and ``K + 1``: there the metric depends on
        ``TIE-1`` (specification 18, reporting). False when ``K = N``."""
        if k >= self.n:
            return False
        return self.scores[self.order[k - 1]] == self.scores[self.order[k]]
