from __future__ import annotations

from data.loader import Dataset
from data.models import InformationNeed, Query
from data.validation import validate_dataset


def test_valid_information_need_loads() -> None:
    need = InformationNeed(
        id="IN_001",
        name="Example need",
        description="An example information need.",
        intent="commercial",
        context="test context",
        constraints=[],
        dimensions=["business", "location"],
    )
    assert len(need.dimensions) == 2


def test_information_need_with_no_dimensions_fails_validation(empty_dataset: Dataset) -> None:
    empty_dataset.information_needs = [
        InformationNeed(
            id="IN_001",
            name="Example need",
            description="An example information need.",
            intent="commercial",
            context="test context",
            constraints=[],
            dimensions=[],  # missing dimensions
        )
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "min_dimensions" for i in issues)


def test_information_need_with_too_few_queries_fails_validation(
    empty_dataset: Dataset, one_information_need: InformationNeed
) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.queries = [
        Query(id="Q_001", information_need_id=one_information_need.id, text="only one query", language="en", context="c")
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "min_queries_per_need" for i in issues)
