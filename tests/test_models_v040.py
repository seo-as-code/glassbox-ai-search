"""v0.4.0 model extensions and the manifest-conditional validation rules.

Every new field is optional (so dataset v0.3.2 loads unchanged — covered in
test_hospitality_baseline.py); the rules below only fire when the new
fields/roles are used or when a manifest requires them.
"""
from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from data.loader import Dataset
from data.manifest import DatasetManifest, ValidationProfile
from data.models import Document, Entity, EvidenceAnnotation, RelevanceLabel
from data.validation import validate_dataset

SHA = "a" * 64


def _manifest(*, require_provenance: bool = False, **profile) -> DatasetManifest:
    relaxed = {
        "min_entities": 0,
        "min_information_needs": 0,
        "min_documents_per_entity": 0,
        "min_distinct_themes_per_entity": 0,
        "min_entities_with_distributed_evidence_share": 0.0,
    }
    relaxed.update(profile)
    return DatasetManifest(
        dataset_id="test_domain",
        version="0.0.1",
        domain="test_domain",
        description="synthetic",
        status="draft",
        language="es",
        chunking_policy="condition_complete",
        require_document_provenance=require_provenance,
        validation=ValidationProfile(**relaxed),
    )


def _subject(i: int = 1) -> Entity:
    return Entity(id=f"WEB_{i:03d}", name=f"Banco Ejemplo {i}", category="bank", location="España")


def _source(i: int = 1) -> Entity:
    return Entity(id=f"SRC_{i:03d}", name=f"Regulador Ejemplo {i}", category="regulator", location="España", role="source")


def _doc(i: int, entity_id: str, **kwargs) -> Document:
    return Document(
        id=f"DOC_{i:03d}", entity_id=entity_id, source="official_website", title="t", content="c", **kwargs
    )


def _dataset(entities=(), documents=(), labels=()) -> Dataset:
    return Dataset(
        entities=list(entities), documents=list(documents), chunks=[], information_needs=[], queries=[],
        relevance_labels=list(labels), evidence_annotations=[],
    )


def _rules(dataset: Dataset, manifest: DatasetManifest) -> set[str]:
    return {i.rule for i in validate_dataset(dataset, manifest)}


# --- model-level extensions ---------------------------------------------------


def test_entity_role_defaults_to_subject_and_accepts_source() -> None:
    assert _subject().role == "subject"
    assert _source().role == "source"
    with pytest.raises(ValidationError):
        Entity(id="X_001", name="n", category="c", location="l", role="regulator")  # type: ignore[arg-type]


def test_document_capture_fields_are_optional_and_typed() -> None:
    bare = _doc(1, "WEB_001")
    assert bare.source_class is None and bare.retrieved_at is None and bare.content_sha256 is None
    full = _doc(
        2, "SRC_001", source_class="REGULATORY_PUBLIC", source_authority="primary_regulator",
        retrieved_at=date(2026, 10, 1), content_sha256=SHA, published_at=date(2026, 1, 5),
        valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31), document_status="current",
    )
    assert full.valid_until == date(2026, 12, 31)


@pytest.mark.parametrize(
    "bad",
    [
        {"content_sha256": "XYZ"},
        {"content_sha256": "A" * 64},  # must be lowercase hex
        {"valid_from": date(2026, 5, 1), "valid_until": date(2026, 4, 1)},
        {"source_class": "PRESS"},
        {"source_authority": "official"},
        {"document_status": "stale"},
    ],
)
def test_document_rejects_invalid_capture_fields(bad: dict) -> None:
    with pytest.raises(ValidationError):
        _doc(1, "WEB_001", **bad)


def _annotation(**overrides) -> dict:
    base = dict(
        id="EVID_001", chunk_id="CHUNK_001", information_need_id="IN_101", dimension="monthly_fee",
        evidence_type="evidence", evidence_scope="product", evidence_polarity="conditional",
        evidence_strength="high", relevance="high", evidence_text="x", rationale="r",
    )
    base.update(overrides)
    return base


@pytest.mark.parametrize("scope", ["property", "brand", "format", "locality", "product", "sector"])
def test_every_approved_scope_is_accepted(scope: str) -> None:
    assert EvidenceAnnotation(**_annotation(evidence_scope=scope)).evidence_scope == scope


@pytest.mark.parametrize("polarity", ["exists", "absent", "typical", "conditional"])
def test_every_polarity_including_conditional_is_accepted(polarity: str) -> None:
    assert EvidenceAnnotation(**_annotation(evidence_polarity=polarity)).evidence_polarity == polarity


def test_annotation_basis_is_optional_and_controlled() -> None:
    assert EvidenceAnnotation(**_annotation()).annotation_basis is None
    for value in ("human", "llm_drafted_human_reviewed", "llm_drafted", "not_recorded"):
        assert EvidenceAnnotation(**_annotation(annotation_basis=value)).annotation_basis == value
    with pytest.raises(ValidationError):
        EvidenceAnnotation(**_annotation(annotation_basis="robot"))


def test_manifest_provenance_defaults_to_not_recorded_and_rejects_unknown_layers() -> None:
    base = dict(dataset_id="t", version="0.0.1", domain="t", description="d", status="draft", language="es",
                chunking_policy="condition_complete")
    manifest = DatasetManifest(**base)
    for layer in ("entities", "documents", "chunks", "information_needs", "queries", "relevance_labels",
                  "evidence_annotations"):
        assert manifest.provenance_for(layer) == "not_recorded"
    declared = DatasetManifest(**base, annotation_basis="human", record_provenance={"queries": "llm_drafted"})
    assert declared.provenance_for("evidence_annotations") == "human"
    assert declared.provenance_for("queries") == "llm_drafted"
    assert declared.provenance_for("documents") == "not_recorded"
    with pytest.raises(ValidationError):
        DatasetManifest(**base, record_provenance={"hotels": "human"})
    with pytest.raises(ValidationError):
        DatasetManifest(**base, record_provenance={"queries": "guessed"})


# --- dataset-level rules ------------------------------------------------------


def test_relevance_label_cannot_target_a_source_entity() -> None:
    label = RelevanceLabel(id="REL_001", entity_id="SRC_001", information_need_id="IN_101", score=2, rationale="r")
    assert "relevance_label_for_source_entity" in _rules(_dataset([_subject(), _source()], labels=[label]), _manifest())
    ok = RelevanceLabel(id="REL_002", entity_id="WEB_001", information_need_id="IN_101", score=2, rationale="r")
    assert "relevance_label_for_source_entity" not in _rules(_dataset([_subject(), _source()], labels=[ok]), _manifest())


def test_regulatory_documents_must_belong_to_a_source_entity_never_a_subject() -> None:
    manifest = _manifest()
    on_subject = _dataset([_subject(), _source()], [_doc(1, "WEB_001", source_class="REGULATORY_PUBLIC")])
    assert "source_class_entity_role" in _rules(on_subject, manifest)
    on_source = _dataset([_subject(), _source()], [_doc(1, "SRC_001", source_class="REGULATORY_PUBLIC")])
    assert "source_class_entity_role" not in _rules(on_source, manifest)


def test_official_documents_cannot_belong_to_a_source_entity() -> None:
    bad = _dataset([_subject(), _source()], [_doc(1, "SRC_001", source_class="OFFICIAL")])
    assert "source_class_entity_role" in _rules(bad, _manifest())
    good = _dataset([_subject(), _source()], [_doc(1, "WEB_001", source_class="OFFICIAL")])
    assert "source_class_entity_role" not in _rules(good, _manifest())


def test_external_documents_may_belong_to_either_role() -> None:
    ds = _dataset([_subject(), _source()], [_doc(1, "WEB_001", source_class="EXTERNAL"), _doc(2, "SRC_001", source_class="EXTERNAL")])
    assert "source_class_entity_role" not in _rules(ds, _manifest())


def test_capture_provenance_is_enforced_only_when_the_manifest_requires_it() -> None:
    ds = _dataset([_subject()], [_doc(1, "WEB_001")])
    assert "document_provenance_required" not in _rules(ds, _manifest(require_provenance=False))
    issues = [i for i in validate_dataset(ds, _manifest(require_provenance=True)) if i.rule == "document_provenance_required"]
    assert len(issues) == 1
    for field in ("source_class", "source_authority", "retrieved_at", "content_sha256"):
        assert field in issues[0].message
    complete = _dataset(
        [_subject()],
        [_doc(1, "WEB_001", source_class="OFFICIAL", source_authority="primary_issuer",
              retrieved_at=date(2026, 10, 1), content_sha256=SHA)],
    )
    assert "document_provenance_required" not in _rules(complete, _manifest(require_provenance=True))


def test_per_subject_rules_ignore_source_entities() -> None:
    """A role=source entity owns documents but is not held to the per-subject minimums."""
    manifest = _manifest(min_documents_per_entity=5)
    docs = [_doc(i, "WEB_001") for i in range(1, 6)]
    ds = _dataset([_subject(), _source()], docs)
    flagged = [i.message for i in validate_dataset(ds, manifest) if i.rule == "min_documents_per_entity"]
    assert flagged == []
    only_subject_short = _dataset([_subject(), _source()], docs[:2])
    flagged = [i.message for i in validate_dataset(only_subject_short, manifest) if i.rule == "min_documents_per_entity"]
    assert len(flagged) == 1 and "WEB_001" in flagged[0]


def test_minimum_entity_count_counts_subjects_only() -> None:
    manifest = _manifest(min_entities=2)
    assert "dataset_scope" in _rules(_dataset([_subject(), _source()]), manifest)
    assert "dataset_scope" not in _rules(_dataset([_subject(1), _subject(2), _source()]), manifest)


def test_empty_tangential_themes_disable_the_negative_evidence_rule() -> None:
    ds = _dataset([_subject()], [_doc(1, "WEB_001", metadata={"theme": "x"})])
    assert "negative_evidence_presence" not in _rules(ds, _manifest())
    with_themes = _manifest().model_copy(update={"tangential_themes": ["corporate"]})
    assert "negative_evidence_presence" in _rules(ds, with_themes)


def test_typical_is_rejected_for_product_scope_but_conditional_is_fine() -> None:
    from data.models import Chunk, InformationNeed

    def run(polarity: str, scope: str) -> set[str]:
        need = InformationNeed(
            id="IN_101", name="n", description="d", intent="i", context="c", dimensions=["a", "b", "c"]
        )
        chunk = Chunk(id="CHUNK_001", document_id="DOC_001", entity_id="WEB_001", text="x")
        ann = EvidenceAnnotation(**_annotation(evidence_polarity=polarity, evidence_scope=scope))
        ds = Dataset(
            entities=[_subject()], documents=[_doc(1, "WEB_001")], chunks=[chunk], information_needs=[need],
            queries=[], relevance_labels=[], evidence_annotations=[ann],
        )
        manifest = _manifest().model_copy(update={"dimensions_by_need": {"IN_101": ["monthly_fee"]}})
        return _rules(ds, manifest)

    assert "invalid_scope_polarity_combination" in run("typical", "product")
    assert "invalid_scope_polarity_combination" in run("typical", "property")
    assert "invalid_scope_polarity_combination" not in run("typical", "sector")
    assert "invalid_scope_polarity_combination" not in run("conditional", "product")
    assert "invalid_scope_polarity_combination" not in run("conditional", "property")
