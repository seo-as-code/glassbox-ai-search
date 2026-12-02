"""IP-3 (finding F-1): the derivation exposes what Evidence Recall needs and changes nothing it already derived.

Specification 12.9: the evaluator needs, per annotation, the need, the dimension, the attributed subject, the polarity, the
scope, ``base``, the stale state of its document and the document's source class (and the normalised ``product_label`` for
the product-level stratum). All of it is stored information; no rule of ``g``, ``D``, ``S`` or ``absent_stated`` changes.
"""
from __future__ import annotations

import itertools

import pytest

from data.derivation import AnnotationFact, DerivedRelevance
from retrieval.evidence import build_entity_cells
from tests.retrieval_support import N1, ann, world


def test_facts_retain_dimension_subject_polarity_scope_base_stale_and_source_class() -> None:
    _, d = world([
        ann("A1", "cE1", dimension="fee", evidence_polarity="conditional", evidence_strength="medium", relevance="high"),
        ann("A2", "cP", dimension="fee", subject_entity_id="E2", evidence_polarity="exists"),
        ann("A3", "cOLD", dimension="fee"),
    ])
    facts = {f.annotation_id: f for f in d.annotation_facts(N1)}
    a1, a2, a3 = facts["A1"], facts["A2"], facts["A3"]
    assert (a1.dimension, a1.subject, a1.polarity, a1.scope, a1.base) == ("fee", "E1", "conditional", "property", 2)
    assert a1.source_class == "OFFICIAL" and a1.stale is False and a1.chunk_id == "cE1" and a1.document_id == "dE1"
    assert (a2.subject, a2.source_class, a2.base) == ("E2", "EXTERNAL", 3)  # a source-owned chunk: explicit subject
    assert a3.stale is True and a3.base == 3  # base is not zeroed: staleness is exposed, g handles it


def test_conditional_and_exists_are_distinguishable() -> None:
    _, d = world([
        ann("A1", "cE1", evidence_polarity="conditional"),
        ann("A2", "cE1b", evidence_polarity="exists"),
    ])
    assert {f.polarity for f in d.annotation_facts(N1)} == {"conditional", "exists"}


def test_scope_without_subject_has_none_and_brand_keeps_its_subject() -> None:
    _, d = world([
        ann("A1", "cR", evidence_scope="sector"),
        ann("A2", "cE1", evidence_scope="brand", evidence_polarity="typical"),
    ])
    facts = {f.annotation_id: f for f in d.annotation_facts(N1)}
    assert facts["A1"].subject is None and facts["A1"].scope == "sector"
    assert facts["A2"].subject == "E1" and facts["A2"].scope == "brand"  # evidence subject subj* is decided by the evaluator


def test_product_label_is_exposed_with_its_normalised_key() -> None:
    _, d = world([
        ann("A1", "cE1", evidence_scope="product", product_label="Cuenta  Online-Pro"),
        ann("A2", "cE1b"),
    ])
    facts = {f.annotation_id: f for f in d.annotation_facts(N1)}
    assert facts["A1"].product_label == "Cuenta  Online-Pro"  # as stored
    assert facts["A1"].product_key == ("cuenta", "online", "pro")
    assert facts["A2"].product_label is None and facts["A2"].product_key is None


def test_facts_are_per_need_and_follow_the_annotation_order() -> None:
    _, d = world([ann("A1", "cE1"), ann("A2", "cE1b", information_need_id="N2"), ann("A3", "cE2")])
    assert [f.annotation_id for f in d.annotation_facts(N1)] == ["A1", "A3"]
    assert [f.annotation_id for f in d.annotation_facts("N2")] == ["A2"]
    assert d.annotation_facts("NOPE") == []


def test_facts_are_frozen_records() -> None:
    _, d = world([ann("A1", "cE1")])
    fact = d.annotation_facts(N1)[0]
    assert isinstance(fact, AnnotationFact)
    with pytest.raises(AttributeError):
        fact.base = 0  # type: ignore[misc]


def test_exposing_facts_changes_no_existing_derivation() -> None:
    """g, g_e, D, S and absent_stated are exactly the values the specification vectors give (14.3 vector 1)."""
    ds, d = world([
        ann("A1", "cP", subject_entity_id="E1"),
        ann("A2", "cP", subject_entity_id="E2", evidence_strength="low", relevance="medium"),
        ann("A3", "cE1b", evidence_polarity="absent"),
    ])
    assert d.chunk_grade("cP", N1) == 3
    assert d.entity_chunk_grade("cP", N1, "E1") == 3 and d.entity_chunk_grade("cP", N1, "E2") == 1
    assert d.entity_support("E2", N1) == 1 and d.document_relevance("dP", N1) == 3
    assert d.absent_stated("E1", N1) is True
    assert d.relevant_chunks(N1, 2) == ["cE1b", "cP"] or set(d.relevant_chunks(N1, 2)) == {"cE1b", "cP"}


@pytest.mark.parametrize("seed", range(6))
def test_relevant_set_equals_the_union_of_the_cells_chunks(seed: int) -> None:
    """Consistency check of 12.9: ``R_t(n)`` is exactly the union of the chunks of the entity-level cells."""
    chunks = ["cE1", "cE1b", "cE2", "cP", "cOLD", "cR"]
    kinds = list(itertools.product(["evidence", "claim", "inference", "noise"], ["high", "medium", "low"],
                                   ["high", "medium", "low", "none"], ["property", "product", "brand", "sector"]))
    import random

    rng = random.Random(seed)
    annotations = []
    for i in range(14):
        etype, strength, relevance, scope = rng.choice(kinds)
        polarity = rng.choice(["exists", "absent", "conditional"] if scope in {"property", "product"} else ["typical", "exists"])
        extra = {}
        chunk_id = rng.choice(chunks)
        if scope in {"property", "product", "brand"} and chunk_id in {"cP", "cR"}:
            extra["subject_entity_id"] = rng.choice(["E1", "E2"])
        if scope == "sector":
            polarity = "typical"
        if scope == "product":
            extra["product_label"] = rng.choice(["P1", "P2"])
        annotations.append(ann(f"A{i}", chunk_id, dimension=rng.choice(["d1", "d2"]), evidence_type=etype,
                               evidence_strength=strength, relevance=relevance, evidence_scope=scope,
                               evidence_polarity=polarity, **extra))
    _, d = world(annotations)
    for t in (2, 3):
        union = set().union(*(c.chunks for c in build_entity_cells(d, N1, t).values())) if build_entity_cells(d, N1, t) else set()
        assert union == set(d.relevant_chunks(N1, t)), (seed, t)
