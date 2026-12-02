"""Evidence Recall (specification 12) and its undefined cases (13) on invented data.

Evidence Recall measures coverage of distinct Ground-Truth evidence cells, not answer completeness; one qualifying chunk covers a
cell; entity-level (primary) and product-level (stratum) denominators are never mixed.
"""
from __future__ import annotations

import pytest

from retrieval import evidence
from retrieval.undefined import (
    ABSENT_STATED_ONLY,
    CAPTURE_FAILED,
    CAPTURE_INCOMPLETE,
    NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS,
    NO_EVIDENCE_CELLS,
    NO_PRODUCT_CELLS,
    PRODUCT_LABEL_UNAVAILABLE,
    WEAK_SUPPORT_ONLY,
    Undefined,
)
from tests.retrieval_support import N1, ann, capture, ranking_of, world

ALL = ["cE1", "cE1b", "cE2", "cP", "cOLD", "cR"]


def _rank(*first: str):
    rest = [c for c in ALL if c not in first]
    return ranking_of(list(first) + rest)


def _cells(annotations, t=2):
    _, d = world(annotations)
    return d, evidence.build_entity_cells(d, N1, t)


# --- cells ----------------------------------------------------------------------------------------------


def test_one_qualifying_chunk_covers_a_cell_and_redundant_chunks_do_not_inflate() -> None:
    d, cells = _cells([ann("A1", "cE1", dimension="fee"), ann("A2", "cE1b", dimension="fee")])   # same cell, two chunks
    assert list(cells) == [("fee", "E1")] and cells[("fee", "E1")].chunks == {"cE1", "cE1b"}
    assert evidence.evidence_recall(cells, _rank("cE1"), 1) == 1.0
    assert evidence.evidence_recall(cells, _rank("cE2", "cE1b"), 2) == 1.0
    assert evidence.evidence_recall(cells, _rank("cE2", "cP"), 2) == 0.0


def test_a_cell_is_per_dimension_and_per_subject() -> None:
    d, cells = _cells([
        ann("A1", "cE1", dimension="fee"), ann("A2", "cE1b", dimension="waiver"),
        ann("A3", "cE2", dimension="fee"), ann("A4", "cP", dimension="fee", subject_entity_id="E1"),
    ])
    assert set(cells) == {("fee", "E1"), ("waiver", "E1"), ("fee", "E2")}
    assert evidence.evidence_recall(cells, _rank("cE1"), 1) == pytest.approx(1 / 3)
    assert evidence.evidence_recall(cells, _rank("cE1", "cE1b", "cE2"), 3) == 1.0
    # one entity's chunk never covers another entity's cell
    assert evidence.evidence_recall(cells, _rank("cE2"), 1) == pytest.approx(1 / 3)


def test_a_chunk_that_qualifies_for_several_cells_covers_all_of_them() -> None:
    d, cells = _cells([ann("A1", "cE1", dimension="fee"), ann("A2", "cE1", dimension="waiver")])
    assert evidence.evidence_recall(cells, _rank("cE1"), 1) == 1.0


def test_claims_inferences_noise_stale_and_low_base_do_not_qualify() -> None:
    d, cells = _cells([
        ann("A1", "cE1", evidence_type="claim"), ann("A2", "cE1b", evidence_type="inference"),
        ann("A3", "cE2", evidence_type="noise"), ann("A4", "cOLD"),                      # superseded document
        ann("A5", "cP", subject_entity_id="E1", evidence_strength="low"),               # base 1 < 2
    ])
    assert cells == {}
    assert evidence.evidence_recall(cells, _rank("cE1"), 1) == Undefined(NO_EVIDENCE_CELLS)   # undefined, not 0


def test_threshold_three_keeps_only_essential_evidence() -> None:
    _, d = world([ann("A1", "cE1", dimension="fee"), ann("A2", "cE1b", dimension="waiver", evidence_strength="medium")])
    assert set(evidence.build_entity_cells(d, N1, 2)) == {("fee", "E1"), ("waiver", "E1")}
    assert set(evidence.build_entity_cells(d, N1, 3)) == {("fee", "E1")}


def test_scopes_without_a_subject_form_cells_with_no_subject() -> None:
    d, cells = _cells([ann("A1", "cR", evidence_scope="sector", evidence_polarity="typical", dimension="rule"),
                       ann("A2", "cE1", evidence_scope="brand", evidence_polarity="typical", dimension="rule")])
    assert set(cells) == {("rule", None)} and cells[("rule", None)].chunks == {"cR", "cE1"}


def test_the_relevant_set_is_the_union_of_the_cells() -> None:
    d, cells = _cells([ann("A1", "cE1", dimension="a"), ann("A2", "cE1b", dimension="b", evidence_strength="medium"),
                       ann("A3", "cR", evidence_scope="sector", evidence_polarity="typical", dimension="c"),
                       ann("A4", "cE2", evidence_type="claim")])
    assert set().union(*(c.chunks for c in cells.values())) == set(d.relevant_chunks(N1, 2))


# --- strata -----------------------------------------------------------------------------------------------


def test_the_conditional_stratum_needs_a_chunk_with_a_conditional_annotation() -> None:
    d, cells = _cells([
        ann("A1", "cE1", dimension="fee", evidence_polarity="conditional"),
        ann("A2", "cE1b", dimension="fee", evidence_polarity="exists"),           # an unconditional chunk of the same cell
    ])
    assert evidence.evidence_recall(cells, _rank("cE1b"), 1) == 1.0               # overall: any qualifying chunk covers
    assert evidence.conditional_stratum(cells, _rank("cE1b"), 1) == 0.0           # but an unconditional chunk does not cover it
    assert evidence.conditional_stratum(cells, _rank("cE1"), 1) == 1.0
    _, cells_none = _cells([ann("A1", "cE1", dimension="fee")])
    assert evidence.conditional_stratum(cells_none, _rank("cE1"), 1) == Undefined(NO_EVIDENCE_CELLS)


def test_the_absent_only_stratum() -> None:
    d, cells = _cells([ann("A1", "cE1", dimension="fee", evidence_polarity="absent"),
                       ann("A2", "cE2", dimension="fee", evidence_polarity="exists"),
                       ann("A3", "cE2", dimension="fee", evidence_polarity="absent")])
    assert evidence.absent_only_stratum(cells, _rank("cE1"), 1) == 1.0            # only the (fee, E1) cell is absent-only
    assert evidence.absent_only_stratum(cells, _rank("cE2"), 1) == 0.0


def test_the_source_class_stratum() -> None:
    d, cells = _cells([ann("A1", "cE1", dimension="fee"), ann("A2", "cP", dimension="fee", subject_entity_id="E1"),
                       ann("A3", "cE2", dimension="fee")])
    assert evidence.source_class_stratum(cells, _rank("cP"), 1, "EXTERNAL") == 1.0          # (fee, E1) has an EXTERNAL chunk
    assert evidence.source_class_stratum(cells, _rank("cE1"), 1, "EXTERNAL") == 0.0
    assert evidence.source_class_stratum(cells, _rank("cE1"), 1, "OFFICIAL") == pytest.approx(1 / 2)
    assert evidence.source_class_stratum(cells, _rank("cE1"), 1, "REGULATORY_PUBLIC") == Undefined(NO_EVIDENCE_CELLS)


# --- product level -------------------------------------------------------------------------------------------


PRODUCTS = [
    ann("A1", "cE1", dimension="fee", evidence_scope="product", product_label="Cuenta Online"),
    ann("A2", "cE1b", dimension="fee", evidence_scope="product", product_label="Cuenta Nómina"),
]


def test_entity_level_recall_can_hide_a_missing_product_which_the_stratum_shows() -> None:
    d, cells = _cells(PRODUCTS)
    ranking = _rank("cE1")
    assert list(cells) == [("fee", "E1")]                                         # one entity-level cell: products merged
    assert evidence.evidence_recall(cells, ranking, 1) == 1.0                     # entity level: covered
    assert evidence.product_level_recall(d, N1, 2, ranking, 1, True) == 0.5       # product level: one of two products
    assert evidence.product_level_recall(d, N1, 2, _rank("cE1", "cE1b"), 2, True) == 1.0


def test_product_cells_use_the_normalised_label_and_never_mix_with_entity_cells() -> None:
    d, _ = _cells([
        ann("A1", "cE1", dimension="fee", evidence_scope="product", product_label="Cuenta Online"),
        ann("A2", "cE1b", dimension="fee", evidence_scope="product", product_label="cuenta   ONLINE"),   # same product
        ann("A3", "cE2", dimension="fee"),                                                                # property scope: no product
    ])
    product_cells = evidence.build_product_cells(d, N1, 2)
    assert list(product_cells) == [("fee", "E1", ("cuenta", "online"))]                    # E2's property cell is not here
    assert len(evidence.build_entity_cells(d, N1, 2)) == 2                                  # (fee, E1) and (fee, E2)
    assert evidence.product_level_recall(d, N1, 2, _rank("cE1b"), 1, True) == 1.0           # denominator is 1, not 3


def test_product_level_undefined_reasons() -> None:
    d, _ = _cells([ann("A1", "cE1", dimension="fee")])                    # no product-scope annotation, no label anywhere
    assert evidence.dataset_has_product_labels(d, [N1]) is False
    assert evidence.product_level_recall(d, N1, 2, _rank("cE1"), 1, False) == Undefined(PRODUCT_LABEL_UNAVAILABLE)
    assert evidence.product_level_recall(d, N1, 2, _rank("cE1"), 1, True) == Undefined(NO_PRODUCT_CELLS)
    d2, _ = _cells(PRODUCTS)
    assert evidence.dataset_has_product_labels(d2, [N1]) is True
    medium, _ = _cells([ann("A1", "cE1", dimension="fee", evidence_scope="product", product_label="Cuenta Online",
                            evidence_strength="medium")])
    assert evidence.product_level_recall(medium, N1, 2, _rank("cE1"), 1, True) == 1.0
    assert evidence.product_level_recall(medium, N1, 3, _rank("cE1"), 1, True) == Undefined(NO_PRODUCT_CELLS)  # none essential


# --- entity level and undefined precedence ----------------------------------------------------------------------


SLOT_NEEDS = {"fees": {N1}}


def _entity(annotations, entity="E1", t=2, k=1, first=("cE1",), attempts=(), slot_needs=SLOT_NEEDS):
    _, d = world(annotations)
    return evidence.entity_evidence_recall(d, N1, entity, t, _rank(*first), k, attempts, slot_needs)


def test_entity_recall_uses_only_affirmative_cells_of_that_entity() -> None:
    result = _entity([ann("A1", "cE1", dimension="fee"), ann("A2", "cE1b", dimension="waiver", evidence_polarity="conditional"),
                      ann("A3", "cE2", dimension="fee"), ann("A4", "cE1", dimension="free", evidence_polarity="absent")])
    assert result.value == pytest.approx(1 / 2) and result.flags == ()      # (fee) covered, (waiver) not; the absent-only cell is out
    assert _entity([ann("A1", "cE1", dimension="fee")]).value == 1.0


def test_s1_no_affirmative_evidence_is_undefined_never_zero() -> None:
    assert _entity([ann("A1", "cE2")]).value == Undefined(NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS)
    assert _entity([]).value == Undefined(NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS)


def test_s2_absent_stated_only_is_undefined_with_its_own_code() -> None:
    assert _entity([ann("A1", "cE1", evidence_polarity="absent")]).value == Undefined(ABSENT_STATED_ONLY)


def test_s3_failed_capture_is_undefined_and_flagged_when_there_is_other_evidence() -> None:
    failed = [capture("CAP_001", "E1", "fees", "not_found")]
    assert _entity([], attempts=failed).value == Undefined(CAPTURE_FAILED)
    partial = _entity([ann("A1", "cE1")], attempts=failed)                 # U7: defined, flagged capture_incomplete
    assert partial.value == 1.0 and partial.flags == (CAPTURE_INCOMPLETE,)


def test_weak_support_only_is_undefined_and_so_is_threshold_three_below_essential() -> None:
    assert _entity([ann("A1", "cE1", evidence_type="claim")]).value == Undefined(WEAK_SUPPORT_ONLY)
    medium = [ann("A1", "cE1", evidence_strength="medium")]                    # S = 2
    assert _entity(medium, t=2).value == 1.0
    assert _entity(medium, t=3).value == Undefined(WEAK_SUPPORT_ONLY)


def test_precedence_of_entity_level_codes_follows_the_derived_support_status() -> None:
    failed = [capture("CAP_001", "E1", "fees", "timeout")]
    # absent_stated beats source_unretrieved beats not_in_corpus; S=1 plus a stated absence is coded absent_stated_only
    assert _entity([ann("A1", "cE1", evidence_polarity="absent")], attempts=failed).value == Undefined(ABSENT_STATED_ONLY)
    weak_and_absent = [ann("A1", "cE1", evidence_type="claim"), ann("A2", "cE1b", evidence_polarity="absent")]
    assert _entity(weak_and_absent).value == Undefined(ABSENT_STATED_ONLY)
    assert _entity([ann("A1", "cE1", evidence_type="claim")], attempts=failed).value == Undefined(CAPTURE_FAILED)
    # supported beats everything: the value is defined even with a stated absence and a failed capture
    both = [ann("A1", "cE1"), ann("A2", "cE1b", evidence_polarity="absent", dimension="other")]
    assert _entity(both, attempts=failed).value == 1.0


def test_a_failed_capture_without_the_slot_mapping_is_refused() -> None:
    with pytest.raises(ValueError, match="slot_needs"):
        _entity([], attempts=[capture("CAP_001", "E1", "fees", "timeout")], slot_needs=None)


# --- U9 and U10 -----------------------------------------------------------------------------------------------------------


def test_u9_a_dimension_without_evidence_contributes_no_cell_and_is_not_a_zero() -> None:
    """The need has dimensions fee and other; only fee has evidence: ``other`` is simply not in the denominator."""
    d, cells = _cells([ann("A1", "cE1", dimension="fee")])
    assert set(cells) == {("fee", "E1")}
    assert evidence.evidence_recall(cells, _rank("cE1"), 1) == 1.0            # not 1/2: the uncovered dimension is not a cell
    assert evidence.evidence_recall(cells, _rank("cE2"), 1) == 0.0            # a real miss is 0; "no evidence" is undefined


def test_u10_stale_only_evidence_forms_no_cell_and_is_reported_as_stale_only() -> None:
    d, cells = _cells([ann("A1", "cOLD", dimension="fee"),                                  # only in a superseded document
                       ann("A2", "cE1", dimension="waiver"), ann("A3", "cOLD", dimension="waiver")])  # live evidence exists too
    assert set(cells) == {("waiver", "E1")}                                                  # (fee, E1) is not a cell
    assert evidence.stale_only_cells(d, N1, 2) == [("fee", "E1")]                           # ... and it is reported, not dropped
    assert evidence.stale_only_cells(d, N1, 3) == [("fee", "E1")]
    none_stale, _ = _cells([ann("A1", "cE1")])
    assert evidence.stale_only_cells(none_stale, N1, 2) == []


# --- C-4: covered(cell, K) = exists qualifying chunk within the top K ---------------------------------------------------------


def test_c4_an_absent_chunk_does_not_cover_an_affirmative_cell_of_er_aff() -> None:
    """The covering chunk must itself meet the polarity: a stated absence in the same cell does not cover it for ER^aff."""
    annotations = [ann("A1", "cE1b", dimension="fee"), ann("A2", "cE1", dimension="fee", evidence_polarity="absent")]
    _, d = world(annotations)
    cells = evidence.build_entity_cells(d, N1, 2)
    only_absent_first = _rank("cE1")                                                  # the absent chunk is at rank 1
    assert evidence.evidence_recall(cells, only_absent_first, 1) == 1.0               # overall coverage: any qualifying chunk
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, only_absent_first, 1, (), None).value == 0.0
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, _rank("cE1", "cE1b"), 2, (), None).value == 1.0


def test_c4_one_qualifying_chunk_suffices_and_the_number_of_chunks_does_not_matter() -> None:
    _, d = world([ann("A1", "cE1", dimension="a"), ann("A2", "cE1b", dimension="b"), ann("A3", "cP", dimension="b", subject_entity_id="E1"),
                  ann("A4", "cR", dimension="b", subject_entity_id="E1")])          # cell b has three chunks, cell a one
    ranking = _rank("cE1", "cP")                                                      # one chunk of each cell, different documents
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, ranking, 2, (), None).value == 1.0
    # no majority, no redundancy, no second source or document is needed: one chunk of cell b is enough
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, _rank("cE1", "cR"), 2, (), None).value == 1.0
    # ... and three chunks of one cell do not raise the value above its share of cells
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, _rank("cE1b", "cP", "cR"), 3, (), None).value == 0.5


def test_c4_the_covering_chunk_must_meet_need_subject_dimension_scope_base_and_not_be_stale() -> None:
    _, d = world([
        ann("A1", "cE1", dimension="fee"),                                           # the only qualifying chunk of (fee, E1)
        ann("A2", "cE2", dimension="fee"),                                           # right dimension, wrong subject
        ann("A3", "cE1b", dimension="other"),                                        # right subject, wrong dimension
        ann("A4", "cOLD", dimension="fee"),                                          # stale
        ann("A5", "cP", dimension="fee", subject_entity_id="E1", evidence_type="claim"),   # base 1 < 2
        ann("A6", "cR", dimension="fee", subject_entity_id="E1", information_need_id="N2"),  # another need
        ann("A7", "cE1b", dimension="fee", evidence_scope="brand", evidence_polarity="typical"),  # scope without a subject
    ])
    # cells of E1: (fee) and (other); a chunk that fails one requirement covers nothing of (fee)
    expected = {"cE2": 0.0, "cE1b": 0.5, "cOLD": 0.0, "cP": 0.0, "cR": 0.0}       # cE1b covers the (other) cell only
    for first, value in expected.items():
        assert evidence.entity_evidence_recall(d, N1, "E1", 2, _rank(first), 1, (), None).value == value, first
    assert evidence.build_entity_cells(d, N1, 2)[("fee", "E1")].affirmative_chunks == {"cE1"}


def test_c4_a_conditional_chunk_is_affirmative_and_covers() -> None:
    _, d = world([ann("A1", "cE1", dimension="fee", evidence_polarity="conditional")])
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, _rank("cE1"), 1, (), None).value == 1.0


def test_c4_coverage_is_independent_of_recall_and_precision() -> None:
    from retrieval import metrics

    _, d = world([ann("A1", "cE1", dimension="a"), ann("A2", "cE1b", dimension="a"), ann("A3", "cE2", dimension="a")])
    ranking = _rank("cE1", "cP", "cR")
    relevant = d.relevant_chunks(N1, 2)
    assert metrics.recall_at_k(ranking, relevant, 1) == pytest.approx(1 / 3)       # chunk-level: one of three relevant chunks
    assert evidence.entity_evidence_recall(d, N1, "E1", 2, ranking, 1, (), None).value == 1.0   # cell-level: its only cell is covered
    assert metrics.precision_at_k(ranking, relevant, 3) == pytest.approx(1 / 3)


# --- C-5: weak support at t = 3 -------------------------------------------------------------------------------------------------


def _support(s: int):
    if s == 0:
        return []
    return [ann("A1", "cE1", **{0: {}, 1: dict(evidence_type="claim"), 2: dict(evidence_strength="medium"), 3: {}}[s])]


@pytest.mark.parametrize(
    ("t", "support", "expected"),
    [
        (2, 0, NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS), (2, 1, WEAK_SUPPORT_ONLY), (2, 2, 1.0), (2, 3, 1.0),
        (3, 0, NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS), (3, 1, WEAK_SUPPORT_ONLY), (3, 2, WEAK_SUPPORT_ONLY), (3, 3, 1.0),
    ],
)
def test_c5_the_state_of_an_entity_for_every_support_value_and_threshold(t: int, support: int, expected) -> None:
    _, d = world(_support(support))
    assert d.entity_support("E1", N1) == support
    value = evidence.entity_evidence_recall(d, N1, "E1", t, _rank("cE1"), 1, (), None).value
    assert value == (expected if isinstance(expected, float) else Undefined(expected))
    assert value != 0.0 or isinstance(value, float)                              # never a 0 standing for an undefined state


def test_c5_weak_support_is_a_distinct_rule_from_u8_and_from_no_evidence() -> None:
    rule = evidence.weak_support_rule
    assert [rule(s, 2) for s in range(4)] == [None, "U8", None, None]
    assert [rule(s, 3) for s in range(4)] == [None, "U8", "C-5", None]
    # S = 2 at t = 3 is NOT U8 (U8 is exactly S = 1), NOT absence (U4/U5), NOT irrelevance: the chunk is relevant and the entity has support
    _, d = world(_support(2))
    assert d.relevant_chunks(N1, 2) == ["cE1"] and d.support_status("E1", N1, ()) == "supported"
    assert evidence.entity_undefined_reason(d, N1, "E1", 3, (), None) == WEAK_SUPPORT_ONLY
    assert evidence.weak_support_rule(d.entity_support("E1", N1), 3) == "C-5"
