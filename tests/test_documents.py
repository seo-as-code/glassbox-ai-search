from __future__ import annotations

import pytest
from pydantic import ValidationError

from data.loader import Dataset
from data.models import Document, Entity
from data.validation import validate_dataset


def test_valid_document_loads(one_entity: Entity) -> None:
    doc = Document(
        id="DOC_001",
        entity_id=one_entity.id,
        source="official_website",
        title="Hotel Alpha — Información general",
        content="Hotel Alpha es un hotel de ejemplo situado en Madrid.",
        url=None,
        metadata={},
    )
    assert doc.entity_id == one_entity.id


def test_document_rejects_unknown_source_type(one_entity: Entity) -> None:
    with pytest.raises(ValidationError):
        Document(
            id="DOC_001",
            entity_id=one_entity.id,
            source="blog_post",  # not in SourceType
            title="Hotel Alpha",
            content="content",
        )


def test_document_with_unknown_entity_id_fails_validation(empty_dataset: Dataset, one_entity: Entity) -> None:
    empty_dataset.entities = [one_entity]
    empty_dataset.documents = [
        Document(
            id="DOC_001",
            entity_id="HOTEL_999",  # does not exist
            source="official_website",
            title="Ghost document",
            content="content",
        )
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "referential_integrity" and "DOC_001" in i.message for i in issues)


def test_document_invalid_url_fails_validation(empty_dataset: Dataset, one_entity: Entity) -> None:
    empty_dataset.entities = [one_entity]
    empty_dataset.documents = [
        Document(
            id="DOC_001",
            entity_id=one_entity.id,
            source="official_website",
            title="Hotel Alpha",
            content="content",
            url="not-a-valid-url",
        )
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "url_structure" for i in issues)
