"""Competitive position (Controlled Retrieval Specification 14).

The position of an entity's evidence is *competitive* relative to the evidence of the **other entities** that have
supporting evidence for the **same need**, in the **same ranked list of our system**. It is not relative to another
retriever, to an Answer Engine, or to an intuition of "a good position"; and it is **not a prediction** of the
position the evidence would have in an Answer Engine.

For a query ``q`` (need ``n``), a retriever and a threshold ``t``::

    E_n^t        = { e : S(e,n) >= t }                      subject entities with affirmative support at t
    pos(e)       = min { rank(c) : g_e(c,n) >= t }          absolute position of the best qualifying chunk of e
    PeerRank(e)  = 1 + count( e' in E_n^t, e' != e : pos(e') < pos(e) )        (equal positions share a rank)
    PeerPct(e)   = ( PeerRank(e) - 1 ) / ( count(E_n^t) - 1 )                  in [0, 1]; 0 = best among peers

The **peer set** ``E_n^t`` is a function of the frozen Ground Truth only (``DerivedRelevance``): it is known before any
retrieval and is never built from a ranking, a citation, a mention or a recommendation of any Answer Engine. Entities
with role ``source`` are not subjects and never enter. ``PeerPct`` is undefined with fewer than two peers (U12) and for
an entity outside the peer set (the entity-level codes of section 13). ``pi`` (the level at which a position counts as
"competitive") is a pre-registration parameter of each study and is **not** defined here.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from data.derivation import DerivedRelevance
from data.models import CaptureAttempt, Entity
from retrieval.evidence import entity_undefined_reason
from retrieval.ranking import Ranking
from retrieval.undefined import FEWER_THAN_TWO_PEERS, Metric, Undefined


def peer_set(derived: DerivedRelevance, entities: Iterable[Entity], need_id: str, t: int) -> list[str]:
    """``E_n^t`` in dataset order: the subject entities with ``S(e,n) >= t``. Depends on the Ground Truth only."""
    return [e.id for e in entities if e.role == "subject" and derived.entity_support(e.id, need_id) >= t]


def best_position(derived: DerivedRelevance, ranking: Ranking, need_id: str, entity_id: str, t: int) -> int | None:
    """``pos(e)``: the best rank of a chunk with ``g_e(c,n) >= t``; ``None`` if the entity has none."""
    ranks = [
        ranking.rank(cid) for cid in derived.chunk_ids if derived.entity_chunk_grade(cid, need_id, entity_id) >= t
    ]
    return min(ranks) if ranks else None


def n_qualifying_chunks(derived: DerivedRelevance, need_id: str, entity_id: str, t: int) -> int:
    """How many chunks give the entity affirmative support at ``t`` (reported with every value: ``pos`` is a minimum
    over a variable number of chunks, so more qualifying chunks give a mechanical advantage)."""
    return sum(1 for cid in derived.chunk_ids if derived.entity_chunk_grade(cid, need_id, entity_id) >= t)


@dataclass(frozen=True)
class PeerPosition:
    value: Metric
    #: ``count(E_n^t)``; with exactly two peers ``PeerPct`` can only be 0 or 1
    n_peers: int
    n_qualifying_chunks: int
    position: int | None
    peer_rank: int | None


def peer_position(
    derived: DerivedRelevance,
    entities: Iterable[Entity],
    ranking: Ranking,
    need_id: str,
    entity_id: str,
    t: int,
    capture_attempts: Iterable[CaptureAttempt],
    slot_needs: Mapping[str, Collection[str]] | None = None,
) -> PeerPosition:
    entity_list = list(entities)
    peers = peer_set(derived, entity_list, need_id, t)
    n_peers = len(peers)
    if entity_id not in peers:
        reason = entity_undefined_reason(derived, need_id, entity_id, t, capture_attempts, slot_needs)
        return PeerPosition(Undefined(reason), n_peers, 0, None, None)
    qualifying = n_qualifying_chunks(derived, need_id, entity_id, t)
    if n_peers < 2:
        return PeerPosition(Undefined(FEWER_THAN_TWO_PEERS), n_peers, qualifying, None, None)
    positions = {e: best_position(derived, ranking, need_id, e, t) for e in peers}
    own = positions[entity_id]
    assert own is not None  # the entity is a peer, so it has a qualifying chunk
    peer_rank = 1 + sum(1 for e, p in positions.items() if e != entity_id and p is not None and p < own)
    return PeerPosition((peer_rank - 1) / (n_peers - 1), n_peers, qualifying, own, peer_rank)


def is_competitive(position: PeerPosition, pi: float) -> bool | Undefined:
    """``PeerPct <= pi``. ``pi`` is supplied by a study's own pre-registration; there is no default."""
    if isinstance(position.value, Undefined):
        return position.value
    return position.value <= pi
