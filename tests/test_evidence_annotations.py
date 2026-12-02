from __future__ import annotations

import pytest
from pydantic import ValidationError

from data.loader import Dataset
from data.models import Chunk, Entity, EvidenceAnnotation, InformationNeed
from data.validation import validate_dataset


def _base_kwargs(chunk: Chunk, need: InformationNeed) -> dict:
    return dict(
        chunk_id=chunk.id,
        information_need_id=need.id,
        dimension="IFEMA_proximity",
        evidence_type="evidence",
        evidence_scope="property",
        evidence_polarity="exists",
        evidence_strength="high",
        relevance="high",
        evidence_text=chunk.text,
        rationale="Example rationale for testing.",
    )


def test_valid_evidence_annotation_loads(one_evidence_annotation: EvidenceAnnotation) -> None:
    assert one_evidence_annotation.evidence_type == "evidence"
    assert one_evidence_annotation.evidence_scope == "property"
    assert one_evidence_annotation.evidence_polarity == "exists"
    assert one_evidence_annotation.dimension == "IFEMA_proximity"


def test_evidence_annotation_rejects_unknown_evidence_type(one_chunk: Chunk, one_information_need: InformationNeed) -> None:
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_type"] = "opinion"  # not a valid EvidenceType
    with pytest.raises(ValidationError):
        EvidenceAnnotation(**kwargs)


def test_evidence_annotation_rejects_unknown_evidence_scope(one_chunk: Chunk, one_information_need: InformationNeed) -> None:
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_scope"] = "country"  # not a valid EvidenceScope
    with pytest.raises(ValidationError):
        EvidenceAnnotation(**kwargs)


def test_evidence_annotation_rejects_unknown_evidence_polarity(one_chunk: Chunk, one_information_need: InformationNeed) -> None:
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_polarity"] = "maybe"  # not a valid EvidencePolarity
    with pytest.raises(ValidationError):
        EvidenceAnnotation(**kwargs)


def test_evidence_annotation_with_unknown_chunk_fails_validation(
    empty_dataset: Dataset, one_information_need: InformationNeed
) -> None:
    empty_dataset.information_needs = [one_information_need]
    empty_dataset.evidence_annotations = [
        EvidenceAnnotation(
            id="EVID_001",
            chunk_id="CHUNK_999",
            information_need_id=one_information_need.id,
            dimension="IFEMA_proximity",
            evidence_type="evidence",
            evidence_scope="property",
            evidence_polarity="exists",
            evidence_strength="high",
            relevance="high",
            evidence_text="some text",
            rationale="orphan annotation",
        )
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "referential_integrity" and "EVID_001" in i.message for i in issues)


def test_evidence_annotation_with_invalid_dimension_fails_validation(
    empty_dataset: Dataset, one_chunk: Chunk, one_information_need: InformationNeed
) -> None:
    empty_dataset.chunks = [one_chunk]
    empty_dataset.information_needs = [one_information_need]
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["dimension"] = "business"  # abstract-outcome dimension — never a valid target
    empty_dataset.evidence_annotations = [EvidenceAnnotation(**kwargs)]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "invalid_evidence_dimension" for i in issues)


def test_evidence_text_not_traceable_to_chunk_fails_validation(
    empty_dataset: Dataset, one_chunk: Chunk, one_information_need: InformationNeed
) -> None:
    empty_dataset.chunks = [one_chunk]
    empty_dataset.information_needs = [one_information_need]
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_text"] = "This text does not appear in the chunk at all."
    empty_dataset.evidence_annotations = [EvidenceAnnotation(**kwargs)]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "evidence_not_traceable" for i in issues)


def test_duplicate_evidence_annotation_id_fails_validation(
    empty_dataset: Dataset, one_chunk: Chunk, one_information_need: InformationNeed
) -> None:
    empty_dataset.chunks = [one_chunk]
    empty_dataset.information_needs = [one_information_need]
    kwargs = _base_kwargs(one_chunk, one_information_need)
    empty_dataset.evidence_annotations = [
        EvidenceAnnotation(id="EVID_001", **kwargs),
        EvidenceAnnotation(id="EVID_001", **kwargs),
    ]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "unique_id" and "EvidenceAnnotation" in i.message for i in issues)


def test_typical_polarity_with_property_scope_fails_validation(
    empty_dataset: Dataset, one_chunk: Chunk, one_information_need: InformationNeed
) -> None:
    """v0.3.1: 'typical' describes brand/format/locality generalizations —
    it can never legitimately describe a specific property."""
    empty_dataset.chunks = [one_chunk]
    empty_dataset.information_needs = [one_information_need]
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_scope"] = "property"
    kwargs["evidence_polarity"] = "typical"
    empty_dataset.evidence_annotations = [EvidenceAnnotation(**kwargs)]
    issues = validate_dataset(empty_dataset)
    assert any(i.rule == "invalid_scope_polarity_combination" for i in issues)


def test_typical_polarity_with_format_scope_is_valid(
    empty_dataset: Dataset, one_chunk: Chunk, one_information_need: InformationNeed
) -> None:
    """The same 'typical' polarity IS valid with a non-property scope."""
    empty_dataset.chunks = [one_chunk]
    empty_dataset.information_needs = [one_information_need]
    kwargs = _base_kwargs(one_chunk, one_information_need)
    kwargs["id"] = "EVID_001"
    kwargs["evidence_scope"] = "format"
    kwargs["evidence_polarity"] = "typical"
    empty_dataset.evidence_annotations = [EvidenceAnnotation(**kwargs)]
    issues = validate_dataset(empty_dataset)
    assert not any(i.rule == "invalid_scope_polarity_combination" for i in issues)
