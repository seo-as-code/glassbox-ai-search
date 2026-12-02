"""HYB-1: Reciprocal Rank Fusion of LEX-1 and DEN-1 (Controlled Retrieval Specification 8.5).

``score_RRF(c) = 1 / (60 + rank_LEX-1(c)) + 1 / (60 + rank_DEN-1(c))``, ranks 1-based over **all** ``N`` chunks.

* The inputs are the total orders produced by LEX-1 and DEN-1 **after** ``TIE-1``: every chunk appears in both
  lists, so there is no "chunk missing from a list" case.
* The two weights are the constants 1 of the formula. They are not parameters; there is no weight argument.
* The constant 60 is the value of the original RRF proposal (Cormack, Clarke and Buettcher, 2009) and is not tuned.
* The terms are added in the fixed order ``LEX-1 term + DEN-1 term``, with IEEE-754 binary64 division.
* Chunks with a LEX-1 score of 0 keep the rank ``TIE-1`` gives them, and that rank enters the sum. It is
  deterministic and unrelated to relevance; ``zero_lex_in_top_k`` reports whether it reaches a top-``K``.
* Equal fused scores are resolved by ``TIE-1``.
"""
from __future__ import annotations

from retrieval.ranking import Ranking
from retrieval.tie import order_ids

RETRIEVER_ID = "HYB-1"
SPEC_VERSION = "0.1.0"
RRF_K = 60


def fuse(lex: Ranking, den: Ranking, dataset_hash: str) -> Ranking:
    if set(lex.order) != set(den.order):
        raise ValueError("HYB-1 needs two rankings over exactly the same chunks")
    scores = {cid: 1.0 / (RRF_K + lex.rank(cid)) + 1.0 / (RRF_K + den.rank(cid)) for cid in lex.order}
    return Ranking(RETRIEVER_ID, tuple(order_ids(scores, dataset_hash)), scores)


def zero_lex_in_top_k(hybrid: Ranking, lex: Ranking, k: int) -> bool:
    """True when some HYB-1 top-``K`` chunk has a LEX-1 score of 0 (reported per query, 8.5)."""
    return any(lex.scores[cid] == 0.0 for cid in hybrid.top(k))
