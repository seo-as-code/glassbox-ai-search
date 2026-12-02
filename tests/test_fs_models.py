"""The Financial Services fields of the data model (specification 24) are optional, so frozen v0.3.2 loads unchanged."""
from __future__ import annotations

import json
from datetime import date

import pytest
from pydantic import ValidationError

from data.fs_freeze import AgreementReport
from data.manifest import DatasetManifest, GateRecord, SlotSpec
from data.models import (
    CandidateRecord,
    Chunk,
    Document,
    Entity,
    EvidenceAnnotation,
    InformationNeed,
    Query,
    ReviewLogEntry,
    SourceConflict,
)


def test_the_new_fields_default_to_none_so_a_v0_3_2_record_is_unchanged() -> None:
    entity = Entity(id="HOTEL_001", name="H", category="hotel", location="Madrid")
    assert (entity.segment, entity.parent_group) == (None, None)
    doc = Document(id="DOC_001", entity_id="HOTEL_001", source="official_website", title="t", content="c")
    for field in ("document_type", "final_url", "data_as_of", "source_version", "access_method", "extraction_method", "language", "representation_kind", "verification_status"):
        assert getattr(doc, field) is None
    chunk = Chunk(id="CHUNK_001", document_id="DOC_001", entity_id="HOTEL_001", text="x")
    assert (chunk.char_start, chunk.char_end) == (None, None)
    need = InformationNeed(id="IN_001", name="n", description="d", intent="i", context="c")
    assert (need.expected_answer_type, need.need_class) == (None, None)
    assert Query(id="Q_001", information_need_id="IN_001", text="t", language="es", context="c").variation_type is None
    ann = EvidenceAnnotation(id="EVID_001", chunk_id="CHUNK_001", information_need_id="IN_001", dimension="d", evidence_type="evidence", evidence_scope="property",
                             evidence_polarity="exists", evidence_strength="high", relevance="high", evidence_text="x", rationale="r")
    assert ann.condition_text is None


@pytest.mark.parametrize(
    "model,field,value",
    [
        (Entity, "segment", "mid_market"),
        (Document, "document_type", "press_release"),
        (Document, "representation_kind", "summary"),
        (Document, "verification_status", "checked"),
        (Document, "access_method", "scraped"),
    ],
)
def test_the_new_vocabularies_are_closed(model, field, value) -> None:
    base = {
        Entity: dict(id="WEB_001", name="n", category="bank", location="España"),
        Document: dict(id="DOC_001", entity_id="WEB_001", source="official_website", title="t", content="c"),
    }[model]
    with pytest.raises(ValidationError):
        model(**base, **{field: value})


def test_the_new_records_reject_unknown_fields_and_bad_shapes() -> None:
    with pytest.raises(ValidationError):
        SourceConflict(id="CONF_001", information_need_id="IN_101", dimension="d", subject_entity_id="WEB_001", annotation_ids=["EVID_001"], condition_relation="equivalent")
    with pytest.raises(ValidationError):
        SourceConflict(id="CONF_001", information_need_id="IN_101", dimension="d", subject_entity_id="WEB_001", annotation_ids=["EVID_001", "EVID_001"], condition_relation="equivalent")
    with pytest.raises(ValidationError):
        SourceConflict(id="CONF_001", information_need_id="IN_101", dimension="d", subject_entity_id="WEB_001", annotation_ids=["A", "B"], condition_relation="equivalent", verdict="false")
    assert SourceConflict(id="CONF_001", information_need_id="IN_101", dimension="d", subject_entity_id="WEB_001", annotation_ids=["A", "B"], condition_relation="equivalent").likely_explanation == "unresolved"
    with pytest.raises(ValidationError):
        ReviewLogEntry(id="REV_001", kind="annotation_review", layer="chunks", record_ids=[], reviewer="r", reviewed_at=date(2026, 11, 1), outcome="confirmed")
    with pytest.raises(ValidationError):
        ReviewLogEntry(id="REV_001", kind="opinion", layer="chunks", record_ids=["C"], reviewer="r", reviewed_at=date(2026, 11, 1), outcome="confirmed")
    with pytest.raises(ValidationError):
        CandidateRecord(id="CAND_001", scope="external_page", date_seen=date(2026, 11, 1), decision="exclude", reason_code="vibes", url="https://x.invalid", need_id="IN_101", term="t")


def test_a_gate_is_approved_only_with_a_name_a_date_a_tag_and_the_hash_of_the_text() -> None:
    assert not GateRecord(document="d").approved
    assert not GateRecord(document="d", approved_by="owner", approved_on=date(2026, 11, 1), git_tag="t").approved  # no hash
    assert GateRecord(document="d", sha256="a" * 64, approved_by="owner", approved_on=date(2026, 11, 1), git_tag="t").approved


def test_the_manifest_statuses_include_freeze_candidate_and_it_is_not_frozen() -> None:
    base = dict(dataset_id="t", version="0.0.1", domain="t", description="d", language="es", chunking_policy="condition_complete")
    assert DatasetManifest(status="freeze_candidate", **base).status != "frozen"
    with pytest.raises(ValidationError):
        DatasetManifest(status="approved", **base)


def test_the_evaluation_corpus_check_accepts_only_frozen_not_freeze_candidate() -> None:
    from retrieval import corpus

    source = (corpus.__file__ and open(corpus.__file__, encoding="utf-8").read()) or ""
    assert 'manifest.status != "frozen"' in source


def test_the_agreement_report_is_a_closed_typed_record() -> None:
    ok = dict(judged_pairs=10, double_annotated_pairs=3, cohen_kappa={"evidence_type": 0.8, "evidence_scope": None, "evidence_polarity": 0.9},
              weighted_kappa_grade=0.75, weighted_kappa_weights="quadratic", independence_note="n")
    assert AgreementReport(**ok).cohen_kappa["evidence_scope"] is None  # undefined, not 0
    with pytest.raises(ValidationError):
        AgreementReport(**{**ok, "weighted_kappa_weights": "cubic"})
    with pytest.raises(ValidationError):
        AgreementReport(**{k: v for k, v in ok.items() if k != "weighted_kappa_weights"})
    with pytest.raises(ValidationError):
        SlotSpec(slot="Bad Slot", scope="subject", document_type="product_page", obligation="mandatory")


def test_the_loader_rejects_a_dataset_file_with_an_unknown_field(tmp_path) -> None:
    from data.loader import _load_jsonl

    path = tmp_path / "x.jsonl"
    path.write_text(json.dumps({"id": "Q_001", "information_need_id": "IN_001", "text": "t", "language": "es", "context": "c", "variation": "x"}) + "\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        _load_jsonl(path, Query)


# --- scope guards of IP-1 --------------------------------------------------------------------------------------------------------------------


def test_the_financial_services_modules_never_import_retrieval_or_run_a_metric() -> None:
    import ast
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src" / "data"
    for path in sorted(src.glob("fs_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | {
            a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
        }
        assert "retrieval" not in imported, path.name  # IP-1 is Ground Truth construction: no retrieval, no metric, no evaluation
