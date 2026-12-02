"""LEX-1: lexical retrieval, BM25 in the Lucene formulation (Controlled Retrieval Specification 8.3).

The formula is normative, not a library name::

    score(q,c) = sum over w in Q of  IDF(w) * ( tf(w,c) * (k1 + 1) ) / ( tf(w,c) + k1 * (1 - b + b * len(c) / avgdl) )
    IDF(w)     = ln( 1 + (N - n_w + 0.5) / (n_w + 0.5) )

``Q`` is the set of **distinct** ``PRE-1`` query tokens; ``N`` is the number of chunks; ``n_w`` the number of
chunks containing ``w``; ``len(c)`` the token count of ``c``; ``avgdl`` the mean token count over the corpus;
terms with ``n_w = 0`` contribute 0. ``k1 = 1.2`` and ``b = 0.75`` are fixed a priori and not tuned.

Arithmetic and order (specification 8.3, for bit-reproducibility): IEEE-754 binary64; ``avgdl`` is the integer
total of token counts divided by ``N``; ``IDF`` is ``math.log(1.0 + (N - n_w + 0.5) / (n_w + 0.5))``; the sum
over ``Q`` is evaluated in **ascending lexicographic order of the token** (floating-point addition is not
associative and the iteration order of a set of strings differs between processes). Each term is evaluated
left to right exactly as the printed formula (``idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl))``).

No stopword list, no stemming, no lemmatisation, no query expansion, no synonyms. Text indexed: ``Chunk.text``
only. Chunks with ``score = 0`` stay in the ranking, ordered by ``TIE-1`` (``rank`` also returns how many chunks
have ``score > 0``, which every report must state).
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping

from data.textnorm import pre1_tokens
from retrieval.ranking import Ranking
from retrieval.tie import order_ids

RETRIEVER_ID = "LEX-1"
SPEC_VERSION = "0.1.0"
K1 = 1.2
B = 0.75


class LexIndex:
    """BM25 statistics over one frozen corpus. ``texts`` maps ``chunk_id -> Chunk.text``."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        if not texts:
            raise ValueError("LEX-1 needs a non-empty corpus")
        self._tf: dict[str, Counter[str]] = {}
        self._len: dict[str, int] = {}
        df: Counter[str] = Counter()
        total = 0
        for chunk_id, text in texts.items():
            tokens = pre1_tokens(text)
            counts = Counter(tokens)
            self._tf[chunk_id] = counts
            self._len[chunk_id] = len(tokens)
            total += len(tokens)
            df.update(counts.keys())
        self.n = len(texts)
        self.avgdl = total / self.n
        self._df = dict(df)
        self.chunk_ids = tuple(texts)

    def idf(self, token: str) -> float | None:
        """``IDF(w)``, or ``None`` when ``n_w = 0`` (the term contributes 0)."""
        n_w = self._df.get(token, 0)
        if n_w == 0:
            return None
        return math.log(1.0 + (self.n - n_w + 0.5) / (n_w + 0.5))

    def scores(self, query_text: str) -> dict[str, float]:
        """BM25 score of every chunk for ``query_text`` (the exact ``Query.text``)."""
        # ascending lexicographic order of the distinct tokens: the normative summation order
        terms: list[tuple[str, float]] = []
        for token in sorted(set(pre1_tokens(query_text))):
            idf = self.idf(token)
            if idf is not None:
                terms.append((token, idf))
        result: dict[str, float] = {}
        for chunk_id in self.chunk_ids:
            tf_map = self._tf[chunk_id]
            dl = self._len[chunk_id]
            score = 0.0
            for token, idf in terms:
                tf = tf_map.get(token, 0)
                if tf == 0:
                    continue
                score += idf * (tf * (K1 + 1)) / (tf + K1 * (1 - B + B * dl / self.avgdl))
            result[chunk_id] = score
        return result

    def rank(self, query_text: str, dataset_hash: str) -> tuple[Ranking, int]:
        """``(L(q, LEX-1), number of chunks with score > 0)``."""
        scores = self.scores(query_text)
        positive = sum(1 for s in scores.values() if s > 0.0)
        return Ranking(RETRIEVER_ID, tuple(order_ids(scores, dataset_hash)), scores), positive
