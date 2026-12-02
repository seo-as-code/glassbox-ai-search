from __future__ import annotations

from data.loader import Dataset
from data.models import Entity, InformationNeed, Query
from data.validation import validate_dataset


def test_valid_query_loads(one_information_need: InformationNeed) -> None:
    query = Query(
        id="Q_001",
        information_need_id=one_information_need.id,
        text="¿Qué hotel recomendarías?",
        language="es",
        context="test context",
    )
    assert query.information_need_id == one_information_need.id


def test_query_with_unknown_information_need_fails_validation(empty_dataset: Dataset, one_information_need: InformationNeed) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.queries = [
        Query(id="Q_001", information_need_id="IN_999", text="orphan query", language="en", context="c")
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "referential_integrity" and "Q_001" in i.message for i in issues)


def _three_queries(need_id: str, *, language: str = "es", contexts: list[str] | None = None) -> list[Query]:
    contexts = contexts or ["same context"] * 3
    texts = [
        "¿Qué hotel recomendarías para este caso?",
        "Estoy buscando alojamiento adecuado, ¿qué opciones sugieres?",
        "¿Cuál sería una buena elección de hotel aquí?",
    ]
    return [
        Query(id=f"Q_{i:03d}", information_need_id=need_id, text=texts[i - 1], language=language, context=contexts[i - 1])
        for i in range(1, 4)
    ]


def test_exactly_three_queries_required(empty_dataset: Dataset, one_information_need: InformationNeed) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.queries = _three_queries(one_information_need.id)[:2]  # only 2
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "exact_queries_per_need" for i in issues)


def test_non_spanish_query_fails_validation(empty_dataset: Dataset, one_information_need: InformationNeed) -> None:
    empty_dataset.information_needs = [one_information_need]
    queries = _three_queries(one_information_need.id)
    queries[0] = Query(
        id=queries[0].id,
        information_need_id=one_information_need.id,
        text="Best hotel for this need?",
        language="en",
        context=queries[0].context,
    )
    empty_dataset.queries = queries
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "query_language_controlled" for i in issues)


def test_mismatched_context_within_need_fails_validation(empty_dataset: Dataset, one_information_need: InformationNeed) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.queries = _three_queries(
        one_information_need.id, contexts=["context A", "context A", "context B — different!"]
    )
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "query_context_controlled" for i in issues)


def test_query_naming_entity_fails_validation(empty_dataset: Dataset, one_entity: Entity, one_information_need: InformationNeed) -> None:
    empty_dataset.entities = [one_entity]
    empty_dataset.information_needs = [one_information_need]
    queries = _three_queries(one_information_need.id)
    queries[0] = Query(
        id=queries[0].id,
        information_need_id=one_information_need.id,
        text=f"¿Es {one_entity.name} el mejor hotel para este caso?",
        language="es",
        context=queries[0].context,
    )
    empty_dataset.queries = queries
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "query_no_entity_bias" for i in issues)
