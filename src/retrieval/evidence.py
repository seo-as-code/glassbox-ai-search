"""Evidence Recall (Controlled Retrieval Specification 12).

Evidence Recall measures **coverage of distinct Ground-Truth evidence cells, not answer completeness**. It is
never the retrieval probability of an Answer Engine, a citation probability, a recommendation probability, or
evidence "used" by any engine.

Cells (derived, never stored; nothing is recomputed from annotations -- the facts come from
``DerivedRelevance.annotation_facts``, IP-3):

* **entity-level** (primary): ``(n, d, s)`` -- need, dimension, evidence subject ``subj*(a)`` (``attrib(a)`` for scope
  property/product, ``None`` otherwise);
* **product-level** (predefined stratum, never primary): ``(n, d, s, product)`` for annotations of scope ``product``
  with a ``product_label`` (compared by ``normalise_product_label``). Its denominator contains **only**
  product-level cells and is **never** mixed with the entity-level one.

A chunk *qualifies* for a cell at threshold ``t`` when its document is not ``superseded`` and some annotation of the
chunk has the cell's need, dimension and subject (and product) and ``base(a) >= t``. A cell is **evidence covered @ K**
when at least one qualifying chunk is within the first ``K`` results of our ranking. Redundant chunks do not inflate
coverage: one qualifying chunk covers the whole cell.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from data.capture import failed_capture_slots
from data.derivation import AnnotationFact, DerivedRelevance
from data.models import CaptureAttempt
from retrieval.metrics import check_k
from retrieval.ranking import Ranking
from retrieval.undefined import (
    ABSENT_STATED_ONLY,
    CAPTURE_FAILED,
    CAPTURE_INCOMPLETE,
    NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS,
    NO_EVIDENCE_CELLS,
    NO_PRODUCT_CELLS,
    PRODUCT_LABEL_UNAVAILABLE,
    WEAK_SUPPORT_ONLY,
    Metric,
    Undefined,
)

_SUBJECT_SCOPES = frozenset({"property", "product"})
_AFFIRMATIVE = frozenset({"exists", "conditional"})


@dataclass
class Cell:
    """One evidence cell and what qualifies for it."""

    key: tuple
    chunks: set[str] = field(default_factory=set)
    #: qualifying chunks that carry a ``conditional`` annotation of this cell
    conditional_chunks: set[str] = field(default_factory=set)
    #: qualifying chunks that carry an **affirmative** annotation (polarity ``exists`` or ``conditional``) of this cell:
    #: the only chunks that can cover a cell of ``ER^aff_e`` (C-4: the covering chunk must itself meet the polarity)
    affirmative_chunks: set[str] = field(default_factory=set)
    polarities: set[str] = field(default_factory=set)
    #: ``source_class`` -> qualifying chunks coming from a document of that class
    chunks_by_class: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    @property
    def has_affirmative(self) -> bool:
        return bool(self.polarities & _AFFIRMATIVE)

    @property
    def absent_only(self) -> bool:
        return self.polarities == {"absent"}


def evidence_subject(fact: AnnotationFact) -> str | None:
    """``subj*(a)``: ``attrib(a)`` if the scope is property/product, else ``None`` (specification 12.3)."""
    return fact.subject if fact.scope in _SUBJECT_SCOPES else None


def qualifies(fact: AnnotationFact, t: int) -> bool:
    """Not stale and ``base(a) >= t`` (annotations of type claim/inference/noise have base <= 1)."""
    return (not fact.stale) and fact.base >= t


def _add(cells: dict[tuple, Cell], key: tuple, fact: AnnotationFact) -> None:
    cell = cells.setdefault(key, Cell(key))
    cell.chunks.add(fact.chunk_id)
    cell.polarities.add(fact.polarity)
    if fact.polarity == "conditional":
        cell.conditional_chunks.add(fact.chunk_id)
    if fact.polarity in _AFFIRMATIVE:
        cell.affirmative_chunks.add(fact.chunk_id)
    if fact.source_class is not None:
        cell.chunks_by_class[fact.source_class].add(fact.chunk_id)


def build_entity_cells(derived: DerivedRelevance, need_id: str, t: int) -> dict[tuple[str, str | None], Cell]:
    """``C_t(n)``: the entity-level cells ``(dimension, subject)`` that have a qualifying chunk."""
    cells: dict[tuple, Cell] = {}
    for fact in derived.annotation_facts(need_id):
        if qualifies(fact, t):
            _add(cells, (fact.dimension, evidence_subject(fact)), fact)
    return cells


def stale_only_cells(derived: DerivedRelevance, need_id: str, t: int) -> list[tuple[str, str | None]]:
    """U10: the ``(dimension, subject)`` pairs whose qualifying evidence (``base >= t``) lies **only** in superseded documents.
    They form no cell at ``t >= 2`` (a stale chunk has grade 0: a temporal-utility statement, not a claim that its content
    was false), and are *reported* here with the reason ``stale_only`` instead of being silently dropped. Sorted."""
    live = set(build_entity_cells(derived, need_id, t))
    stale = {
        (fact.dimension, evidence_subject(fact))
        for fact in derived.annotation_facts(need_id)
        if fact.stale and fact.base >= t
    }
    return sorted(stale - live, key=lambda key: (key[0], key[1] or ""))


def build_product_cells(
    derived: DerivedRelevance, need_id: str, t: int
) -> dict[tuple[str, str | None, tuple[str, ...]], Cell]:
    """Product-level cells ``(dimension, subject, product)`` from product-scope annotations that carry a label."""
    cells: dict[tuple, Cell] = {}
    for fact in derived.annotation_facts(need_id):
        if qualifies(fact, t) and fact.scope == "product" and fact.product_key:
            _add(cells, (fact.dimension, evidence_subject(fact), fact.product_key), fact)
    return cells


def dataset_has_product_labels(derived: DerivedRelevance, need_ids: Iterable[str]) -> bool:
    """Whether any annotation of the given needs carries a ``product_label`` (U13 versus U14)."""
    return any(f.product_label is not None for n in need_ids for f in derived.annotation_facts(n))


def _covered(chunk_ids: Collection[str], ranking: Ranking, k: int) -> bool:
    return any(ranking.rank(cid) <= k for cid in chunk_ids)


def cell_coverage(cells: Mapping[tuple, Cell], ranking: Ranking, k: int) -> Metric:
    """``covered cells / cells`` with the coverage rule of 12.3; undefined (U3) if there are no cells."""
    check_k(k, ranking.n)
    if not cells:
        return Undefined(NO_EVIDENCE_CELLS)
    return sum(1 for c in cells.values() if _covered(c.chunks, ranking, k)) / len(cells)


def evidence_recall(cells: Mapping[tuple, Cell], ranking: Ranking, k: int) -> Metric:
    """Overall entity-level Evidence Recall@K (the primary value) for the cells of one need and threshold."""
    return cell_coverage(cells, ranking, k)


def conditional_stratum(cells: Mapping[tuple, Cell], ranking: Ranking, k: int) -> Metric:
    """Cells with a qualifying ``conditional`` annotation; covered only by a chunk **with a conditional annotation
    of that cell** (retrieving only an unconditional chunk does not cover it)."""
    check_k(k, ranking.n)
    selected = [c for c in cells.values() if c.conditional_chunks]
    if not selected:
        return Undefined(NO_EVIDENCE_CELLS)
    return sum(1 for c in selected if _covered(c.conditional_chunks, ranking, k)) / len(selected)


def absent_only_stratum(cells: Mapping[tuple, Cell], ranking: Ranking, k: int) -> Metric:
    """Cells whose qualifying annotations are all ``absent``; covered as overall."""
    return cell_coverage({key: c for key, c in cells.items() if c.absent_only}, ranking, k)


def source_class_stratum(cells: Mapping[tuple, Cell], ranking: Ranking, k: int, source_class: str) -> Metric:
    """Cells with a qualifying chunk from a document of ``source_class``; covered by such a chunk in the top ``K``."""
    check_k(k, ranking.n)
    selected = [c for c in cells.values() if c.chunks_by_class.get(source_class)]
    if not selected:
        return Undefined(NO_EVIDENCE_CELLS)
    return sum(1 for c in selected if _covered(c.chunks_by_class[source_class], ranking, k)) / len(selected)


def product_level_recall(
    derived: DerivedRelevance, need_id: str, t: int, ranking: Ranking, k: int, dataset_has_labels: bool
) -> Metric:
    """Product-level Evidence Recall@K: its own denominator, never combined with the entity-level one.

    Undefined: ``product_label_unavailable`` (the dataset has no ``product_label``) or ``no_product_cells`` (the need
    has no qualifying product-scope annotation with a label)."""
    check_k(k, ranking.n)
    cells = build_product_cells(derived, need_id, t)
    if not cells:
        return Undefined(NO_PRODUCT_CELLS if dataset_has_labels else PRODUCT_LABEL_UNAVAILABLE)
    return sum(1 for c in cells.values() if _covered(c.chunks, ranking, k)) / len(cells)


# -- entity-level (controlled entity participation) ---------------------------------------------


@dataclass(frozen=True)
class EntityRecall:
    """``ER^aff_e@K`` for one entity, with its undefined reason or its flags."""

    value: Metric
    #: ``capture_incomplete`` when a failed capture exists for a slot that serves the need (U7)
    flags: tuple[str, ...] = ()


def entity_undefined_reason(
    derived: DerivedRelevance,
    need_id: str,
    entity_id: str,
    t: int,
    capture_attempts: Iterable[CaptureAttempt],
    slot_needs: Mapping[str, Collection[str]] | None = None,
) -> str:
    """Reason code of an entity that has no affirmative cell at ``t``, by the precedence of the derived
    ``support_status`` (Financial Services 15; specification 13): ``absent_stated`` (U5) > ``source_unretrieved`` (U6)
    > ``not_in_corpus`` (U4 when ``S = 0``) > weak support (``weak_support_rule``)."""
    status = derived.support_status(entity_id, need_id, capture_attempts, slot_needs)
    if status == "absent_stated":
        return ABSENT_STATED_ONLY
    if status == "source_unretrieved":
        return CAPTURE_FAILED
    support = derived.entity_support(entity_id, need_id)
    if support == 0:
        return NO_AFFIRMATIVE_EVIDENCE_IN_CORPUS
    if weak_support_rule(support, t) is None:
        raise AssertionError(
            f"S({entity_id},{need_id}) = {support} reaches t = {t}, so an affirmative cell must exist: inconsistent derivation"
        )
    return WEAK_SUPPORT_ONLY


def weak_support_rule(support: int, t: int) -> str | None:
    """Which rule makes an entity with affirmative support ``S`` **weak** at threshold ``t`` (owner decision C-5).

    Both cases carry the same state ``weak_support_only``; they are different rules and are never merged with each other, with
    ``S = 0`` (U4: no affirmative evidence) or with a 0 value:

    * ``"U8"`` -- exactly the condition of U8: ``S = 1`` (claims/inferences only), at any ``t >= 2``;
    * ``"C-5"`` -- ``t = 3`` and ``S = 2``: affirmative support exists but is below the essential threshold (``0 < S < 3``);
    * ``None`` -- not weak: ``S = 0`` (U4), or ``S >= t`` (an affirmative cell exists and the value is defined).
    """
    if support == 1:
        return "U8"
    if t == 3 and support == 2:
        return "C-5"
    return None


def entity_evidence_recall(
    derived: DerivedRelevance,
    need_id: str,
    entity_id: str,
    t: int,
    ranking: Ranking,
    k: int,
    capture_attempts: Iterable[CaptureAttempt],
    slot_needs: Mapping[str, Collection[str]] | None = None,
) -> EntityRecall:
    """``ER^aff_e@K``: only the cells ``(d, e)`` with at least one qualifying **affirmative** annotation (polarity
    exists/conditional; the support rule of FS 14.2).

    **Coverage (owner decision C-4):** ``covered(cell, K) = exists qualifying chunk within the top K`` -- one chunk of the right
    need, subject, dimension, polarity (affirmative), scope (property/product), base (``>= t``) and not stale suffices. No majority of
    chunks, no redundancy, no second source, no second document is required; and a chunk whose only annotation of the cell is an
    ``absent`` statement does **not** cover it. The rule is separate from the number of chunks, from Recall, from Precision and from
    any Answer Engine ranking."""
    check_k(k, ranking.n)
    attempts = list(capture_attempts)
    cells = {
        key: cell
        for key, cell in build_entity_cells(derived, need_id, t).items()
        if key[1] == entity_id and cell.has_affirmative
    }
    if not cells:
        return EntityRecall(Undefined(entity_undefined_reason(derived, need_id, entity_id, t, attempts, slot_needs)))
    flags: tuple[str, ...] = ()
    if failed_capture_slots(entity_id, need_id, attempts, slot_needs):
        flags = (CAPTURE_INCOMPLETE,)
    return EntityRecall(sum(1 for c in cells.values() if _covered(c.affirmative_chunks, ranking, k)) / len(cells), flags)
