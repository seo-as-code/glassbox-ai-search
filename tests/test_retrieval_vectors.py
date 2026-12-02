"""Closed test vectors of the Controlled Retrieval Specification (appendix C) and the properties they stand for.

TV-LEX-1 (LEX-1), TV-HYB-1 (RRF, k = 60), TV-TIE-1 (the tie key), PRE-1. All data are invented; nothing here is a retrieval
result on any dataset (specification 19.1, verification run).
"""
from __future__ import annotations

import inspect
import os
import subprocess
import sys
from pathlib import Path

import pytest

from data.textnorm import pre1_tokens
from data.validation import _entity_tokens
from retrieval import lex, rrf
from retrieval.lex import LexIndex
from retrieval.ranking import Ranking
from retrieval.tie import check_dataset_hash, order_ids, tie_key
from tests.retrieval_support import DH, ranking_of

TV_LEX_CORPUS = {
    "T1": "Cuenta sin comisión si domicilias la nómina",
    "T2": "La hipoteca exige novedades estables y documentación",
    "T3": "Abrir una cuenta online es sencillo y la cuenta no tiene comisión",
}
TV_LEX_QUERY = "cuenta sin comisiones nómina"


# --- PRE-1 --------------------------------------------------------------------------------------


def test_pre1_definition() -> None:
    assert pre1_tokens("Cuenta sin comisión, si domicilias la nómina") == ["cuenta", "sin", "comision", "si", "domicilias", "la", "nomina"]
    assert pre1_tokens("2,5 %  TAE (€)") == ["2", "5", "tae"]           # symbols and decimal commas are separators
    assert pre1_tokens("Ñandú") == ["nandu"]                            # accents folded, ñ -> n
    assert pre1_tokens("STRASSE straße") == ["strasse", "strasse"]      # casefold
    assert pre1_tokens("ﬁnanciación") == ["financiacion"]               # NFKD ligature
    assert pre1_tokens("") == [] and pre1_tokens("€ % ()") == []


def test_pre1_equals_the_entity_mention_tokenizer() -> None:
    for text in ["Cuenta Nómina", "NOVA Direct", "ACME's", "mañana; ¿qué?", "100 % online", "O'Brien"]:
        assert pre1_tokens(text) == _entity_tokens(text)


# --- TV-LEX-1 -----------------------------------------------------------------------------------


def test_tv_lex_1_scores() -> None:
    index = LexIndex(TV_LEX_CORPUS)
    assert index.n == 3 and index.avgdl == pytest.approx(26 / 3)
    assert index.avgdl == sum(len(pre1_tokens(t)) for t in TV_LEX_CORPUS.values()) / 3  # integer total / N, exactly
    scores = index.scores(TV_LEX_QUERY)
    assert round(scores["T1"], 6) == 2.639299
    assert round(scores["T3"], 6) == 0.583172
    assert scores["T2"] == 0.0
    # the vector is stated to 6 decimals; an independent computation of the formula agrees well beyond that
    assert abs(scores["T1"] - 2.639299) < 5e-7 and abs(scores["T3"] - 0.583172) < 5e-7


def test_tv_lex_1_the_plural_does_not_match_because_there_is_no_stemming() -> None:
    index = LexIndex(TV_LEX_CORPUS)
    assert index.idf("comisiones") is None          # n_w = 0: contributes 0
    assert index.idf("comision") is not None
    assert index.scores("comisiones")["T1"] == 0.0 and index.scores("comision")["T1"] > 0.0


def test_tv_lex_1_distinct_query_terms_multiplicity_is_ignored() -> None:
    index = LexIndex(TV_LEX_CORPUS)
    assert index.scores("cuenta cuenta cuenta") == index.scores("cuenta")
    assert index.scores("nómina Nomina NÓMINA") == index.scores("nomina")


def test_lex_1_parameters_are_the_fixed_ones() -> None:
    assert (lex.K1, lex.B) == (1.2, 0.75)
    assert lex.RETRIEVER_ID == "LEX-1"


def test_lex_1_idf_is_the_lucene_form_with_math_log() -> None:
    import math

    index = LexIndex(TV_LEX_CORPUS)
    n_w = 2  # "cuenta" is in T1 and T3
    assert index.idf("cuenta") == math.log(1.0 + (3 - n_w + 0.5) / (n_w + 0.5))
    assert index.idf("la") is not None and index.idf("la") > 0  # the Lucene form is non-negative


def test_lex_1_has_no_stopwords_and_indexes_chunk_text_verbatim() -> None:
    index = LexIndex({"a": "la cuenta", "b": "otra cosa"})
    assert index.scores("la")["a"] > 0                # "la" is not removed
    assert index.scores("la")["b"] == 0.0


def test_lex_1_order_is_total_and_zero_scores_are_ordered_by_tie_1() -> None:
    index = LexIndex(TV_LEX_CORPUS)
    ranking, positive = index.rank(TV_LEX_QUERY, DH)
    assert ranking.order[:2] == ("T1", "T3") and ranking.order[2] == "T2"
    assert positive == 2 and ranking.n == 3
    index2 = LexIndex({f"c{i}": "x" for i in range(5)})
    ranking2, positive2 = index2.rank("nada", DH)
    assert positive2 == 0
    assert list(ranking2.order) == sorted(ranking2.order, key=lambda cid: tie_key(DH, cid))  # TIE-1 on the zero tail


def test_lex_1_does_not_depend_on_corpus_iteration_order_for_the_ranking() -> None:
    forward = LexIndex(TV_LEX_CORPUS).rank(TV_LEX_QUERY, DH)[0]
    backward = LexIndex(dict(reversed(list(TV_LEX_CORPUS.items())))).rank(TV_LEX_QUERY, DH)[0]
    assert forward.order == backward.order


def test_lex_1_scores_are_bit_identical_across_processes_with_different_hash_seeds() -> None:
    """The normative summation order (ascending token) makes the score independent of ``PYTHONHASHSEED``."""
    code = (
        "import sys; sys.path.insert(0, 'src'); "
        "from retrieval.lex import LexIndex; "
        "texts = {'a': 'alfa beta gamma delta epsilon beta', 'b': 'beta gamma gamma zeta eta theta', "
        "'c': 'iota kappa alfa lambda mu nu xi omicron pi', 'd': 'alfa beta gamma delta'}; "
        "s = LexIndex(texts).scores('alfa beta gamma delta epsilon zeta eta theta iota kappa'); "
        "print(','.join(s[k].hex() for k in sorted(s)))"
    )
    root = Path(__file__).resolve().parents[1]
    outputs = set()
    for seed in ("0", "1", "2", "3", "42", "random"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        outputs.add(subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, check=True).stdout)
    assert len(outputs) == 1


def test_lex_1_rejects_an_empty_corpus() -> None:
    with pytest.raises(ValueError):
        LexIndex({})


# --- TV-TIE-1 -------------------------------------------------------------------------------------


def test_tv_tie_1_keys_and_order() -> None:
    assert tie_key(DH, "CHUNK_001")[:16] == "101a3a886029d5a1"
    assert tie_key(DH, "CHUNK_003")[:16] == "554fec1a6d0671eb"
    assert tie_key(DH, "CHUNK_002")[:16] == "880cf5fddb2b6300"
    equal = {"CHUNK_001": 1.0, "CHUNK_002": 1.0, "CHUNK_003": 1.0}
    assert order_ids(equal, DH) == ["CHUNK_001", "CHUNK_003", "CHUNK_002"]  # different from id order, as intended


def test_tie_1_score_first_then_key_never_entity_id_or_position() -> None:
    scores = {"CHUNK_001": 1.0, "CHUNK_002": 2.0, "CHUNK_003": 1.0}
    assert order_ids(scores, DH)[0] == "CHUNK_002"                         # score descending first
    shuffled = dict(reversed(list(scores.items())))
    assert order_ids(scores, DH) == order_ids(shuffled, DH)                # independent of input order
    # the key depends on the dataset hash: another dataset has another tie order, deterministically
    other = "1" * 64
    assert order_ids({"CHUNK_001": 1.0, "CHUNK_002": 1.0, "CHUNK_003": 1.0}, other) == order_ids(
        {"CHUNK_003": 1.0, "CHUNK_001": 1.0, "CHUNK_002": 1.0}, other)


def test_tie_1_compares_exact_binary64_scores_without_tolerance() -> None:
    a, b = 0.1 + 0.2, 0.3  # not equal in binary64
    assert a != b
    assert order_ids({"x": b, "y": a}, DH) == ["y", "x"]                   # strictly by score, no rounding


def test_tie_1_requires_a_lowercase_hex_dataset_hash() -> None:
    for bad in ("", "0" * 63, "A" * 64, "g" * 64):
        with pytest.raises(ValueError):
            check_dataset_hash(bad)
    assert check_dataset_hash(DH) == DH


def test_tie_1_has_no_entity_input() -> None:
    assert list(inspect.signature(tie_key).parameters) == ["dataset_hash", "item_id"]


# --- TV-HYB-1 -------------------------------------------------------------------------------------


def _fuse(lex_order, den_order) -> Ranking:
    return rrf.fuse(ranking_of(lex_order, "LEX-1"), ranking_of(den_order, "DEN-1"), DH)


def test_tv_hyb_1_values() -> None:
    assert round(1 / 61 + 1 / 63, 6) == 0.032266       # ranks (1, 3)
    assert round(1 / 62 + 1 / 62, 6) == 0.032258       # ranks (2, 2)
    assert round(1 / 61 + 1 / 61, 6) == 0.032787       # ranks (1, 1)
    fused = _fuse(["X", "Y"], ["X", "Y"])
    assert round(fused.scores["X"], 6) == 0.032787 and fused.order == ("X", "Y")


def test_tv_hyb_1_order_and_exact_tie_between_symmetric_ranks() -> None:
    fused = _fuse(["P", "Q", "R"], ["R", "Q", "P"])   # P:(1,3) Q:(2,2) R:(3,1)
    assert round(fused.scores["P"], 6) == 0.032266 and round(fused.scores["Q"], 6) == 0.032258
    assert fused.scores["P"] == fused.scores["R"]     # (1,3) and (3,1) tie exactly in binary64
    assert fused.order[2] == "Q"                       # the fused order is (1,1) > (1,3)=(3,1) > (2,2)
    assert fused.order[:2] == tuple(sorted(("P", "R"), key=lambda c: tie_key(DH, c)))  # the tie is resolved by TIE-1


def test_hyb_1_uses_full_lists_the_constant_60_and_no_weights() -> None:
    assert rrf.RRF_K == 60
    assert list(inspect.signature(rrf.fuse).parameters) == ["lex", "den", "dataset_hash"]  # no weight argument
    with pytest.raises(ValueError):
        rrf.fuse(ranking_of(["a", "b"]), ranking_of(["a", "c"]), DH)  # every chunk must appear in both lists


def test_hyb_1_keeps_the_zero_score_tail_rank_and_reports_it() -> None:
    lex_ranking = Ranking("LEX-1", ("a", "b", "c", "d"), {"a": 3.0, "b": 1.0, "c": 0.0, "d": 0.0})
    den_ranking = ranking_of(["c", "d", "a", "b"], "DEN-1")
    fused = rrf.fuse(lex_ranking, den_ranking, DH)
    assert fused.scores["c"] == 1 / 63 + 1 / 61               # c keeps its LEX-1 rank 3 (score 0) in the sum
    assert fused.scores["a"] == fused.scores["c"] and fused.scores["b"] == fused.scores["d"]  # exact ties, TIE-1 decides
    assert set(fused.order[:2]) == {"a", "c"}
    assert rrf.zero_lex_in_top_k(fused, lex_ranking, 2) is True              # c (LEX-1 score 0) reaches the top 2
    assert rrf.zero_lex_in_top_k(fused, lex_ranking, 1) == (fused.order[0] == "c")


def test_rankings_are_total_orders_and_report_ties_straddling_k() -> None:
    r = Ranking("T", ("a", "b", "c"), {"a": 2.0, "b": 1.0, "c": 1.0})
    assert r.tie_straddles(2) is True and r.tie_straddles(1) is False and r.tie_straddles(3) is False
    with pytest.raises(ValueError):
        Ranking("T", ("a", "a"), {"a": 1.0})
    with pytest.raises(ValueError):
        Ranking("T", ("a", "b"), {"a": 1.0})


def test_tv_lex_1_is_reproduced_in_independent_processes_with_different_hash_seeds() -> None:
    """TV-LEX-1 in separate interpreters: the three scores are bit-identical whatever ``PYTHONHASHSEED`` is."""
    code = (
        "import sys; sys.path.insert(0, 'src'); from retrieval.lex import LexIndex; "
        "i = LexIndex({'T1': 'Cuenta sin comisión si domicilias la nómina', 'T2': 'La hipoteca exige novedades estables y documentación', "
        "'T3': 'Abrir una cuenta online es sencillo y la cuenta no tiene comisión'}); s = i.scores('cuenta sin comisiones nómina'); "
        "print(s['T1'].hex(), s['T2'].hex(), s['T3'].hex(), '%.6f %.6f' % (s['T1'], s['T3']))"
    )
    root = Path(__file__).resolve().parents[1]
    outputs = set()
    for seed in ("0", "1", "2", "99", "random"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        outputs.add(subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, text=True, check=True).stdout.strip())
    assert len(outputs) == 1 and outputs.pop().endswith("2.639299 0.583172")
