from __future__ import annotations

from data.loader import Dataset
from data.models import Chunk, Document, Entity
from data.validation import validate_dataset


def test_valid_chunk_loads(one_document: Document) -> None:
    chunk = Chunk(id="CHUNK_001", document_id=one_document.id, entity_id=one_document.entity_id, text="some text")
    assert chunk.document_id == one_document.id


def test_chunk_with_unknown_document_id_fails_validation(
    empty_dataset: Dataset, one_entity: Entity, one_document: Document
) -> None:
    empty_dataset.entities = [one_entity]
    empty_dataset.documents = [one_document]
    empty_dataset.chunks = [Chunk(id="CHUNK_001", document_id="DOC_999", entity_id=one_entity.id, text="orphan chunk")]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "referential_integrity" and "CHUNK_001" in i.message for i in issues)


def test_chunk_entity_id_must_match_parent_document_entity(
    empty_dataset: Dataset, one_entity: Entity, one_document: Document
) -> None:
    other_entity = Entity(id="HOTEL_002", name="Hotel Beta", category="hotel", location="Ibiza, España")
    empty_dataset.entities = [one_entity, other_entity]
    empty_dataset.documents = [one_document]
    # Chunk claims a different entity than the one its document actually belongs to.
    empty_dataset.chunks = [
        Chunk(id="CHUNK_001", document_id=one_document.id, entity_id=other_entity.id, text="mismatched chunk")
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "entity_consistency" for i in issues)
