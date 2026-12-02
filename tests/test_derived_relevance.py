"""Derived relevance (specification 10.3, 13.2, 14.2; vectors of 14.3).

Every case is built in memory with abstract identifiers (E1, E2: subject entities;
P: a comparator; R: a regulator; N1/N2: needs). No file is read and no Financial
Services data exists or is created: these are specification test vectors, not
dataset records.
"""
from __future__ import annotations

import itertools

import pytest

from data.derivation import (
    GRADE_RULE_VERSION,
    DerivationError,
    DerivedRelevance,
    SubjectAttributionError,
    annotation_base,
    attributed_subject,
    attribution_issues,
)
from data.loader import Dataset, load_dataset
from data.manifest import DatasetManifest, ValidationProfile
from data.models import Chunk, Document, Entity, EvidenceAnnotation
from data.validation import validate_dataset

N1, N2 = "N1", "N2"


def _entity(id_: str, role: str) -> Entity:
    return Entity(id=id_, name=id_, category="x", location="x", role=role)


def _doc(id_: str, owner: str, status: str | None = "current") -> Document:
    return Document(id=id_, entity_id=owner, source="other_public_source", title="t", content="c", document_status=status)


def _chunk(id_: str, doc: Document) -> Chunk:
    return Chunk(id=id_, document_id=doc.id, entity_id=doc.entity_id, text="t")


def _ann(id_: str, chunk_id: str, **overrides) -> EvidenceAnnotation:
    fields = dict(
        id=id_, chunk_id=chunk_id, information_need_id=N1, dimension="d", evidence_type="evidence",
        evidence_scope="property", evidence_polarity="exists", evidence_strength="high", relevance="high",
        evidence_text="t", rationale="r",
    )
    fields.update(overrides)
    return EvidenceAnnotation(**fields)


def _world(annotations: list[EvidenceAnnotation]) -> Dataset:
    """E1, E2 subjects; P (comparator) and R (regulator) sources.
    Chunks: cP (page of P), cE1 (page of E1), cOLD (superseded page of E1), cR (page of R)."""
    entities = [_entity("E1", "subject"), _entity("E2", "subject"), _entity("P", "source"), _entity("R", "source")]
    dP, dE1, dOLD, dR = _doc("dP", "P"), _doc("dE1", "E1"), _doc("dOLD", "E1", "superseded"), _doc("dR", "R")
    chunks = [_chunk("cP", dP), _chunk("cE1", dE1), _chunk("cOLD", dOLD), _chunk("cR", dR)]
    return Dataset(
        entities=entities, documents=[dP, dE1, dOLD, dR], chunks=chunks, information_needs=[], queries=[],
        relevance_labels=[], evidence_annotations=annotations,
    )


def _derive(annotations: list[EvidenceAnnotation]) -> DerivedRelevance:
    return DerivedRelevance(_world(annotations))


# --- base(a) ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("etype", "strength", "relevance", "expected"),
    [
        ("evidence", "high", "high", 3), ("evidence", "medium", "high", 2), ("evidence", "high", "medium", 2),
        ("evidence", "low", "high", 1), ("evidence", "high", "low", 1), ("evidence", "high", "none", 0),
        ("claim", "high", "high", 1), ("claim", "high", "low", 1), ("claim", "high", "none", 0),
        ("inference", "high", "high", 1), ("noise", "high", "high", 0), ("noise", "low", "none", 0),
    ],
)
def test_annotation_base(etype: str, strength: str, relevance: str, expected: int) -> None:
    ann = _ann("A", "cE1", evidence_type=etype, evidence_strength=strength, relevance=relevance)
    assert annotation_base(ann) == expected


# --- vectors of specification 14.3 ------------------------------------------------


def test_v1_multi_entity_chunk_does_not_transfer_support_between_entities() -> None:
    d = _derive([
        _ann("A1", "cP", subject_entity_id="E1", evidence_strength="high", relevance="high"),  # base 3
        _ann("A2", "cP", subject_entity_id="E2", evidence_strength="low", relevance="medium"),  # base 1
    ])
    assert d.chunk_grade("cP", N1) == 3  # need-level: max over ALL annotations
    assert d.entity_chunk_grade("cP", N1, "E1") == 3
    assert d.entity_chunk_grade("cP", N1, "E2") == 1
    assert d.entity_support("E1", N1) == 3
    assert d.entity_support("E2", N1) == 1  # revision 2 of the specification would have given 3
    assert d.document_relevance("dP", N1) == 3


def test_v1_the_third_entity_gets_nothing_from_the_comparison_chunk() -> None:
    d = _derive([_ann("A1", "cP", subject_entity_id="E1"), _ann("A2", "cP", subject_entity_id="E2")])
    assert d.entity_support("P", N1) == 0  # a source is never support for itself


def test_v2_implicit_subject_is_the_owner_when_the_owner_is_a_subject() -> None:
    d = _derive([_ann("A1", "cE1", evidence_scope="product", evidence_polarity="conditional",
                      evidence_strength="medium", relevance="high")])
    assert d.entity_support("E1", N1) == 2
    assert d.entity_support("E2", N1) == 0


def test_v3_explicit_subject_equal_to_owner_gives_the_same_result_as_v2() -> None:
    implicit = _derive([_ann("A1", "cE1", evidence_scope="product", evidence_polarity="conditional",
                             evidence_strength="medium")])
    explicit = _derive([_ann("A1", "cE1", evidence_scope="product", evidence_polarity="conditional",
                             evidence_strength="medium", subject_entity_id="E1")])
    assert implicit.entity_support("E1", N1) == explicit.entity_support("E1", N1) == 2


def test_v4_subject_page_naming_another_subject_is_invalid_and_not_derived() -> None:
    ds = _world([_ann("A1", "cE1", subject_entity_id="E2")])
    assert len(attribution_issues(ds)) == 1
    with pytest.raises(DerivationError):
        DerivedRelevance(ds)


def test_v5_source_page_without_subject_is_invalid_and_not_derived() -> None:
    ds = _world([_ann("A1", "cP")])  # scope property, owner P is a source, subject omitted
    assert [a for a, _ in attribution_issues(ds)] == ["A1"]
    with pytest.raises(DerivationError):
        DerivedRelevance(ds)


def test_v6_sector_chunk_is_relevant_to_the_need_but_supports_no_entity() -> None:
    d = _derive([_ann("A1", "cR", evidence_scope="sector")])
    assert d.chunk_grade("cR", N1) == 3
    assert d.document_relevance("dR", N1) == 3
    assert d.relevant_chunks(N1, threshold=3) == ["cR"]
    assert all(d.entity_support(e, N1) == 0 for e in ("E1", "E2", "P", "R"))


def test_v7_absent_is_relevant_to_the_need_but_is_not_support() -> None:
    d = _derive([_ann("A1", "cE1", evidence_polarity="absent")])
    assert d.chunk_grade("cE1", N1) == 3
    assert d.entity_chunk_grade("cE1", N1, "E1") == 0
    assert d.entity_support("E1", N1) == 0
    assert d.absent_stated("E1", N1) is True
    assert d.absent_stated("E2", N1) is False


def test_v8_superseded_document_gives_grade_zero_everywhere() -> None:
    d = _derive([_ann("A1", "cOLD"), _ann("A2", "cOLD", evidence_polarity="absent")])
    assert d.chunk_grade("cOLD", N1) == 0
    assert d.entity_chunk_grade("cOLD", N1, "E1") == 0
    assert d.document_relevance("dOLD", N1) == 0
    assert d.entity_support("E1", N1) == 0
    assert d.absent_stated("E1", N1) is False  # a stale statement is not a stated absence


def test_v9_noise_has_base_zero() -> None:
    d = _derive([_ann("A1", "cE1", evidence_type="noise", relevance="none")])
    assert d.chunk_grade("cE1", N1) == 0
    assert d.entity_support("E1", N1) == 0


def test_v10_a_claim_supports_with_one_point_only() -> None:
    d = _derive([_ann("A1", "cE1", evidence_type="claim")])
    assert d.entity_support("E1", N1) == 1  # below the support threshold of 2


def test_v11_same_chunk_two_dimensions_takes_the_maximum_not_the_sum() -> None:
    d = _derive([
        _ann("A1", "cE1", dimension="x"),
        _ann("A2", "cE1", dimension="y", evidence_strength="low", relevance="low"),
    ])
    assert d.chunk_grade("cE1", N1) == 3
    assert d.entity_chunk_grade("cE1", N1, "E1") == 3


def test_v12_brand_scope_is_relevant_to_the_need_but_never_entity_support() -> None:
    d = _derive([_ann("A1", "cE1", evidence_scope="brand")])
    assert d.chunk_grade("cE1", N1) == 3
    assert d.entity_support("E1", N1) == 0


# --- the attribution table of 10.3, row by row -------------------------------------


@pytest.mark.parametrize("scope", ["property", "product", "brand"])
def test_subject_owner_omitted_or_equal_is_the_owner(scope: str) -> None:
    e1 = _entity("E1", "subject")
    by_id = {"E1": e1}
    assert attributed_subject(_ann("A", "c", evidence_scope=scope), e1, by_id) == "E1"
    assert attributed_subject(_ann("A", "c", evidence_scope=scope, subject_entity_id="E1"), e1, by_id) == "E1"


@pytest.mark.parametrize("scope", ["property", "product", "brand"])
def test_subject_owner_with_another_subject_is_invalid(scope: str) -> None:
    e1, e2 = _entity("E1", "subject"), _entity("E2", "subject")
    with pytest.raises(SubjectAttributionError):
        attributed_subject(_ann("A", "c", evidence_scope=scope, subject_entity_id="E2"), e1, {"E1": e1, "E2": e2})


@pytest.mark.parametrize("scope", ["property", "product", "brand"])
def test_source_owner_requires_a_subject(scope: str) -> None:
    p, e1 = _entity("P", "source"), _entity("E1", "subject")
    by_id = {"P": p, "E1": e1}
    assert attributed_subject(_ann("A", "c", evidence_scope=scope, subject_entity_id="E1"), p, by_id) == "E1"
    with pytest.raises(SubjectAttributionError):
        attributed_subject(_ann("A", "c", evidence_scope=scope), p, by_id)


def test_source_owner_subject_must_exist_and_must_be_a_subject() -> None:
    p, r = _entity("P", "source"), _entity("R", "source")
    by_id = {"P": p, "R": r}
    with pytest.raises(SubjectAttributionError):
        attributed_subject(_ann("A", "c", subject_entity_id="NOPE"), p, by_id)
    with pytest.raises(SubjectAttributionError):
        attributed_subject(_ann("A", "c", subject_entity_id="R"), p, by_id)


@pytest.mark.parametrize("scope", ["sector", "format", "locality"])
def test_subjectless_scopes_are_attributed_to_nobody_and_forbid_the_field(scope: str) -> None:
    p, e1 = _entity("P", "source"), _entity("E1", "subject")
    by_id = {"P": p, "E1": e1}
    for owner in (p, e1):
        assert attributed_subject(_ann("A", "c", evidence_scope=scope, evidence_polarity="exists"), owner, by_id) is None
        with pytest.raises(SubjectAttributionError):
            attributed_subject(_ann("A", "c", evidence_scope=scope, subject_entity_id="E1"), owner, by_id)


# --- further determinism properties -------------------------------------------------


def test_result_does_not_depend_on_annotation_order_or_duplicates() -> None:
    base = [
        _ann("A1", "cP", subject_entity_id="E1"),
        _ann("A2", "cP", subject_entity_id="E2", evidence_strength="low", relevance="medium"),
        _ann("A3", "cE1", evidence_polarity="conditional", evidence_strength="medium"),
        _ann("A4", "cE1", evidence_polarity="absent"),
    ]
    expected = None
    for perm in itertools.permutations(base):
        d = _derive(list(perm))
        got = [d.entity_support(e, N1) for e in ("E1", "E2")] + [d.absent_stated("E1", N1)]
        expected = expected or got
        assert got == expected
    duplicated = _derive(base + [_ann("A1b", "cP", subject_entity_id="E1")])
    assert duplicated.entity_support("E1", N1) == _derive(base).entity_support("E1", N1)


def test_needs_are_independent() -> None:
    d = _derive([_ann("A1", "cE1", information_need_id=N2)])
    assert d.entity_support("E1", N1) == 0 and d.entity_support("E1", N2) == 3
    assert d.chunk_grade("cE1", N1) == 0 and d.chunk_grade("cE1", N2) == 3


def test_an_absent_statement_does_not_cancel_affirmative_support_from_another_chunk() -> None:
    d = _derive([_ann("A1", "cE1"), _ann("A2", "cP", subject_entity_id="E1", evidence_polarity="absent")])
    assert d.entity_support("E1", N1) == 3
    assert d.absent_stated("E1", N1) is True  # both facts are reported; support_status will order them


def test_absent_stated_needs_evidence_type_and_a_base_of_two() -> None:
    weak = _derive([_ann("A1", "cE1", evidence_polarity="absent", evidence_strength="low")])
    claim = _derive([_ann("A1", "cE1", evidence_polarity="absent", evidence_type="claim")])
    assert weak.absent_stated("E1", N1) is False
    assert claim.absent_stated("E1", N1) is False


def test_absent_stated_ignores_non_support_scopes() -> None:
    d = _derive([_ann("A1", "cE1", evidence_polarity="absent", evidence_scope="brand")])
    assert d.absent_stated("E1", N1) is False


def test_unknown_entity_or_need_gives_zero() -> None:
    d = _derive([_ann("A1", "cE1")])
    assert d.entity_support("NOBODY", N1) == 0 and d.entity_support("E1", "NOPE") == 0
    assert d.document_relevance("NODOC", N1) == 0


def test_an_unresolvable_annotation_is_reported_not_skipped() -> None:
    with pytest.raises(DerivationError):
        _derive([_ann("A1", "NOCHUNK")])


def test_the_rule_version_is_exposed() -> None:
    assert _derive([]).rule_version == GRADE_RULE_VERSION == "grade-v1"


# --- validation rule ------------------------------------------------------------------


def _manifest(derived: bool) -> DatasetManifest:
    return DatasetManifest(
        dataset_id="t", version="0.0.1", domain="t", description="d", status="draft", language="es",
        chunking_policy="condition_complete",
        entity_level_relevance="derived" if derived else "stored",
        validation=ValidationProfile(min_entities=0, min_information_needs=0, min_documents_per_entity=0,
                                     min_distinct_themes_per_entity=0,
                                     min_entities_with_distributed_evidence_share=0.0),
    )


def _attr_rules(ds: Dataset, derived: bool) -> list[str]:
    return [i.rule for i in validate_dataset(ds, _manifest(derived)) if i.rule == "subject_attribution"]


def test_validation_rejects_invalid_attribution_in_a_derived_dataset() -> None:
    ds = _world([_ann("A1", "cE1", subject_entity_id="E2"), _ann("A2", "cP")])
    assert _attr_rules(ds, derived=True) == ["subject_attribution", "subject_attribution"]


def test_validation_accepts_valid_attribution_in_a_derived_dataset() -> None:
    ds = _world([_ann("A1", "cE1"), _ann("A2", "cP", subject_entity_id="E2"), _ann("A3", "cR", evidence_scope="sector")])
    assert _attr_rules(ds, derived=True) == []


def test_the_attribution_rule_is_inactive_unless_the_manifest_declares_derived_relevance() -> None:
    ds = _world([_ann("A1", "cE1", subject_entity_id="E2")])
    assert _attr_rules(ds, derived=False) == []


# --- frozen baseline ---------------------------------------------------------------------


def test_the_frozen_baseline_has_no_subject_entity_id_and_validates_unchanged() -> None:
    ds = load_dataset()
    assert all(a.subject_entity_id is None for a in ds.evidence_annotations)
    assert validate_dataset(ds) == []
    assert attribution_issues(ds) == []
