"""Shared fixtures: tiny in-memory datasets used to exercise failure
paths (duplicate IDs, dangling references, etc.) without touching the
real curated dataset in data/. The real dataset is exercised only by
tests/test_dataset_integrity.py.
"""
from __future__ import annotations

import pytest

from data.loader import Dataset
from data.models import Chunk, Document, Entity, EvidenceAnnotation, InformationNeed, Query, RelevanceLabel


@pytest.fixture
def one_entity() -> Entity:
    return Entity(id="HOTEL_001", name="Hotel Alpha", category="hotel", location="Madrid, España", attributes=["business"])


@pytest.fixture
def one_document(one_entity: Entity) -> Document:
    return Document(
        id="DOC_001",
        entity_id=one_entity.id,
        source="official_website",
        title="Hotel Alpha — Información general",
        content="Hotel Alpha es un hotel de ejemplo situado en Madrid.",
        url=None,
        metadata={},
    )


@pytest.fixture
def one_chunk(one_document: Document) -> Chunk:
    return Chunk(
        id="CHUNK_001",
        document_id=one_document.id,
        entity_id=one_document.entity_id,
        text="Hotel Alpha es un hotel de ejemplo situado en Madrid.",
        metadata={"position": 1},
    )


@pytest.fixture
def one_information_need() -> InformationNeed:
    return InformationNeed(
        id="IN_001",
        name="Example need",
        description="An example information need for testing.",
        intent="commercial",
        context="test context",
        constraints=[],
        dimensions=["example_dimension"],
    )


@pytest.fixture
def two_queries(one_information_need: InformationNeed) -> list[Query]:
    return [
        Query(id="Q_001", information_need_id=one_information_need.id, text="query one", language="en", context="c1"),
        Query(id="Q_002", information_need_id=one_information_need.id, text="query two", language="en", context="c2"),
    ]


@pytest.fixture
def empty_dataset() -> Dataset:
    return Dataset(
        entities=[],
        documents=[],
        chunks=[],
        information_needs=[],
        queries=[],
        relevance_labels=[],
        evidence_annotations=[],
    )


@pytest.fixture
def one_relevance_label(one_entity: Entity, one_information_need: InformationNeed) -> RelevanceLabel:
    return RelevanceLabel(
        id="REL_001",
        entity_id=one_entity.id,
        information_need_id=one_information_need.id,
        score=2,
        rationale="Example rationale for testing.",
    )


@pytest.fixture
def one_evidence_annotation(one_chunk: Chunk, one_information_need: InformationNeed) -> EvidenceAnnotation:
    # one_information_need.id is "IN_001", a real key in DIMENSIONS_BY_NEED,
    # so "IFEMA_proximity" is a genuinely valid dimension here (not just a
    # placeholder) — see data/validation.py::DIMENSIONS_BY_NEED.
    return EvidenceAnnotation(
        id="EVID_001",
        chunk_id=one_chunk.id,
        information_need_id=one_information_need.id,
        dimension="IFEMA_proximity",
        evidence_type="evidence",
        evidence_scope="property",
        evidence_polarity="exists",
        evidence_strength="high",
        relevance="high",
        evidence_text=one_chunk.text,
        rationale="Example rationale for testing.",
    )
