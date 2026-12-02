from __future__ import annotations

import pytest
from pydantic import ValidationError

from data.loader import Dataset
from data.models import Entity, InformationNeed, RelevanceLabel
from data.validation import validate_dataset


def test_valid_relevance_label_loads(one_relevance_label: RelevanceLabel) -> None:
    assert one_relevance_label.score == 2
    assert one_relevance_label.basis == "derived_label"


def test_relevance_label_rejects_out_of_range_score(one_entity: Entity, one_information_need: InformationNeed) -> None:
    with pytest.raises(ValidationError):
        RelevanceLabel(
            id="REL_001",
            entity_id=one_entity.id,
            information_need_id=one_information_need.id,
            score=4,  # only 0-3 are valid
            rationale="invalid score",
        )


def test_relevance_label_with_unknown_entity_fails_validation(
    empty_dataset: Dataset, one_information_need: InformationNeed
) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.relevance_labels = [
        RelevanceLabel(
            id="REL_001",
            entity_id="HOTEL_999",
            information_need_id=one_information_need.id,
            score=2,
            rationale="orphan label",
        )
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "referential_integrity" and "REL_001" in i.message for i in issues)


def test_duplicate_relevance_label_pair_fails_validation(
    empty_dataset: Dataset, one_entity: Entity, one_information_need: InformationNeed
) -> None:
    empty_dataset.entities = [one_entity]
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.relevance_labels = [
        RelevanceLabel(
            id="REL_001", entity_id=one_entity.id, information_need_id=one_information_need.id, score=2, rationale="first"
        ),
        RelevanceLabel(
            id="REL_002", entity_id=one_entity.id, information_need_id=one_information_need.id, score=3, rationale="duplicate pair"
        ),
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "unique_id" and "Duplicate RelevanceLabel" in i.message for i in issues)
