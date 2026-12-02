"""Competitive position (specification 14) on invented data.

The peer set is a function of the frozen Ground Truth only; the position is relative to the peers' evidence in our own ranked
list; it is never a prediction of an Answer Engine and never built from an engine's ranking.
"""
from __future__ import annotations

import inspect

import pytest

from retrieval import position
from retrieval.undefined import (
    ABSENT_STATED_ONLY,
    FEWER_THAN_TWO_PEERS,
    NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS,
    Undefined,
)
from tests.retrieval_support import N1, ann, entity, ranking_of, world

ORDER = ["cE1", "cE2", "cP", "cE1b", "cR", "cOLD"]


def _setup(annotations):
    ds, d = world(annotations)
    return ds, d


def _pp(ds, d, entity_id, order=ORDER, t=2):
    return position.peer_position(d, ds.entities, ranking_of(order), N1, entity_id, t, ())


THREE = [ann("A1", "cE1"), ann("A2", "cE2"), ann("A3", "cP", subject_entity_id="E3")]


def test_the_peer_set_is_the_subjects_with_support_at_the_threshold_from_the_ground_truth_only() -> None:
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE2", evidence_strength="medium"), ann("A3", "cP", subject_entity_id="E1")])
    assert position.peer_set(d, ds.entities, N1, 2) == ["E1", "E2"]
    assert position.peer_set(d, ds.entities, N1, 3) == ["E1"]                      # E2 has S = 2 only
    # a source (P, R) is never a peer, even though its chunks carry the evidence
    assert "P" not in position.peer_set(d, ds.entities, N1, 2)


def test_the_peer_set_does_not_depend_on_any_ranking() -> None:
    assert "ranking" not in inspect.signature(position.peer_set).parameters
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE2")])
    before = position.peer_set(d, ds.entities, N1, 2)
    for order in (ORDER, list(reversed(ORDER))):
        position.peer_position(d, ds.entities, ranking_of(order), N1, "E1", 2, ())
        assert position.peer_set(d, ds.entities, N1, 2) == before


def test_peer_pct_best_and_worst_among_two_peers() -> None:
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE2")])
    best, worst = _pp(ds, d, "E1"), _pp(ds, d, "E2")                               # cE1 at rank 1, cE2 at rank 2
    assert (best.value, best.peer_rank, best.position, best.n_peers) == (0.0, 1, 1, 2)
    assert (worst.value, worst.peer_rank, worst.position) == (1.0, 2, 2)


def test_peer_pct_with_three_peers() -> None:
    ds, d = _setup(THREE)                                   # E1 -> cE1 (rank 1), E2 -> cE2 (rank 2), E3 -> cP (rank 3)
    values = {e: _pp(ds, d, e) for e in ("E1", "E2", "E3")}
    assert [values[e].value for e in ("E1", "E2", "E3")] == [0.0, 0.5, 1.0]
    assert [values[e].peer_rank for e in ("E1", "E2", "E3")] == [1, 2, 3]
    assert all(v.n_peers == 3 for v in values.values())


def test_the_position_of_an_entity_is_the_minimum_over_its_qualifying_chunks() -> None:
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE1b", dimension="other"), ann("A3", "cE2")])
    order = ["cE2", "cE1b", "cE1", "cP", "cR", "cOLD"]
    e1 = position.peer_position(d, ds.entities, ranking_of(order), N1, "E1", 2, ())
    assert e1.position == 2 and e1.n_qualifying_chunks == 2        # cE1b at 2 is its best chunk; more chunks, more draws
    assert e1.value == 1.0 and e1.peer_rank == 2


def test_equal_positions_share_a_rank_and_pct_runs_from_zero_to_one() -> None:
    # a comparison chunk supports both subjects: same position, same rank
    ds, d = _setup([ann("A1", "cP", subject_entity_id="E1"), ann("A2", "cP", subject_entity_id="E2")])
    a, b = _pp(ds, d, "E1", ["cP"] + [c for c in ORDER if c != "cP"]), _pp(ds, d, "E2", ["cP"] + [c for c in ORDER if c != "cP"])
    assert a.position == b.position == 1 and a.peer_rank == b.peer_rank == 1 and a.value == b.value == 0.0


def test_fewer_than_two_peers_is_undefined() -> None:
    ds, d = _setup([ann("A1", "cE1")])
    result = _pp(ds, d, "E1")
    assert result.value == Undefined(FEWER_THAN_TWO_PEERS) and result.n_peers == 1 and result.n_qualifying_chunks == 1


def test_an_entity_outside_the_peer_set_gets_an_entity_level_code() -> None:
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE2")])
    out = position.peer_position(d, ds.entities, ranking_of(ORDER), N1, "E3", 2, ())       # E3 has no evidence at all
    assert out.value == Undefined(NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS) and out.n_peers == 2
    # an entity whose only evidence is a stated absence is outside the peer set and coded absent_stated_only
    ds2, d2 = _setup([ann("A1", "cE2"), ann("A2", "cE2", dimension="y"), ann("A3", "cE1", evidence_polarity="absent")])
    out2 = position.peer_position(d2, ds2.entities, ranking_of(ORDER), N1, "E1", 2, ())
    assert out2.value == Undefined(ABSENT_STATED_ONLY) and out2.position is None


def test_pi_is_never_defaulted() -> None:
    assert list(inspect.signature(position.is_competitive).parameters) == ["position", "pi"]
    assert inspect.signature(position.is_competitive).parameters["pi"].default is inspect.Parameter.empty
    ds, d = _setup([ann("A1", "cE1"), ann("A2", "cE2")])
    assert position.is_competitive(_pp(ds, d, "E1"), 0.0) is True
    assert position.is_competitive(_pp(ds, d, "E2"), 0.5) is False
    ds1, d1 = _setup([ann("A1", "cE1")])
    undefined = position.is_competitive(_pp(ds1, d1, "E1"), 0.5)
    assert isinstance(undefined, Undefined)


def test_stale_chunks_give_no_position() -> None:
    ds, d = _setup([ann("A1", "cOLD"), ann("A2", "cE2")])
    assert position.best_position(d, ranking_of(ORDER), N1, "E1", 2) is None
