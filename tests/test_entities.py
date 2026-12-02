from __future__ import annotations

import pytest
from pydantic import ValidationError

from data.loader import Dataset
from data.models import Entity
from data.validation import validate_dataset


def test_valid_entity_loads() -> None:
    entity = Entity(id="HOTEL_001", name="Hotel Alpha", category="hotel", location="Madrid, España", attributes=["business"])
    assert entity.id == "HOTEL_001"
    assert entity.attributes == ["business"]


def test_entity_missing_required_field_fails() -> None:
    with pytest.raises(ValidationError):
        Entity(id="HOTEL_001", name="", category="hotel", location="Madrid, España")


def test_duplicate_entity_ids_fail_validation(empty_dataset: Dataset) -> None:
    empty_dataset.entities = [
        Entity(id="HOTEL_001", name="Hotel A", category="hotel", location="Madrid, España"),
        Entity(id="HOTEL_001", name="Hotel B", category="hotel", location="Ibiza, España"),
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "unique_id" for i in issues)


def test_entity_id_not_matching_convention_fails_validation(empty_dataset: Dataset) -> None:
    empty_dataset.entities = [Entity(id="hotel-1", name="Hotel A", category="hotel", location="Madrid, España")]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "id_convention" for i in issues)
