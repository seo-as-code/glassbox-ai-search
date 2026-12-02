"""Financial Services rules (specification 24.9.2, 27.1; H-1 ... H-15) on a SYNTHETIC world (tests/fs_support.py)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from tests.fs_support import AS_OF, RETRIEVED, build_world, clone, review

from data.fs_rules import candidate_conflicts, external_composition, fs_issues, lint_report, required_slot_pairs
from data.fs_thresholds import LOCKED_ACCEPTANCE_THRESHOLDS
from data.models import CandidateRecord, CaptureAttempt, Chunk, EvidenceAnnotation, SourceConflict
from data.validation import validate_dataset


def rules(ds, completeness=True) -> set[str]:
    return {r for r, _ in fs_issues(ds, ds.manifest, completeness=completeness)}


def messages(ds, rule, completeness=True) -> list[str]:
    return [m for r, m in fs_issues(ds, ds.manifest, completeness=completeness) if r == rule]


@pytest.fixture
def world():
    return build_world()


def test_the_synthetic_world_is_valid_in_both_tiers(world) -> None:
    assert validate_dataset(world) == []
    assert fs_issues(world, world.manifest, completeness=True) == []


def test_the_rules_are_inert_for_a_manifest_that_is_not_a_financial_services_profile() -> None:
    from config.settings import settings_for
    from data.loader import load_dataset

    ds = load_dataset(settings_for("hospitality_es_hotels@0.3.2"))
    assert not ds.manifest.is_financial_services_profile
    assert fs_issues(ds, ds.manifest, completeness=True) == []
    assert validate_dataset(ds) == []


# --- manifest / thresholds -----------------------------------------------------------------------------------------------------------


def test_h15_a_manifest_that_changes_a_locked_threshold_is_rejected(world) -> None:
    thresholds = dict(world.manifest.acceptance_thresholds)
    thresholds["min_cohen_kappa"] = 0.50  # relaxing a locked threshold
    assert "fs_thresholds_locked" not in rules(world)
    ds = clone(world)
    ds.manifest = ds.manifest.model_copy(update={"acceptance_thresholds": thresholds})
    assert "fs_thresholds_locked" in rules(ds)


def test_h15_a_missing_threshold_or_wrong_lock_is_rejected(world) -> None:
    ds = clone(world)
    ds.manifest = ds.manifest.model_copy(update={"acceptance_thresholds": {}})
    assert "fs_thresholds_locked" in rules(ds)
    ds = clone(world)
    ds.manifest = ds.manifest.model_copy(update={"acceptance_thresholds_lock": "other"})
    assert "fs_thresholds_locked" in rules(ds)


def test_the_locked_thresholds_cannot_be_edited_at_run_time() -> None:
    with pytest.raises(TypeError):
        LOCKED_ACCEPTANCE_THRESHOLDS["min_cohen_kappa"] = 0.5  # type: ignore[index]


def test_a_pilot_is_never_a_freeze_candidate(world) -> None:
    ds = clone(world)
    ds.manifest = ds.manifest.model_copy(update={"status": "freeze_candidate"})
    assert any("pilot is never frozen" in m for m in messages(ds, "fs_manifest"))


def test_the_manifest_requires_the_protocol_basis_and_the_raw_archive_policy(world) -> None:
    for update in ({"judgment_protocol": "unspecified"}, {"raw_source_archive": None}, {"grade_rule_version": "grade-v0"}, {"max_excerpt_words": 1000}):
        ds = clone(world)
        ds.manifest = ds.manifest.model_copy(update=update)
        assert "fs_manifest" in rules(ds), update


def test_every_dimension_has_criteria_text(world) -> None:
    ds = clone(world)
    criteria = dict(ds.manifest.dimension_criteria)
    criteria.pop("IN_101/fee_waiver_conditions")
    ds.manifest = ds.manifest.model_copy(update={"dimension_criteria": criteria})
    assert any("missing criteria" in m for m in messages(ds, "fs_manifest"))


# --- entities, needs, queries (H-1, H-2) ------------------------------------------------------------------------------------------------------


def test_h2_the_subject_list_is_the_closed_list(world) -> None:
    ds = clone(world)
    ds.entities = [e for e in ds.entities if e.id != "WEB_010"]
    assert "fs_entities" in rules(ds, False)


def test_a_subject_needs_a_segment_and_the_bank_category(world) -> None:
    ds = clone(world)
    ds.entities[0] = ds.entities[0].model_copy(update={"segment": None, "category": "hotel"})
    assert len(messages(ds, "fs_entities", False)) == 2


def test_h1_each_need_has_one_query_of_each_variation_type(world) -> None:
    ds = clone(world)
    ds.queries[1] = ds.queries[1].model_copy(update={"variation_type": "formal_question"})
    assert "fs_queries" in rules(ds, False)
    ds = clone(world)
    ds.queries[0] = ds.queries[0].model_copy(update={"variation_type": None})
    assert any("no variation_type" in m for m in messages(ds, "fs_queries", False))


def test_a_need_without_class_or_answer_type_is_rejected(world) -> None:
    ds = clone(world)
    ds.information_needs[0] = ds.information_needs[0].model_copy(update={"need_class": None, "expected_answer_type": None})
    assert len(messages(ds, "fs_needs", False)) == 2


# --- documents (H-4, H-5, H-11) ---------------------------------------------------------------------------------------------------------------


def test_h4_every_required_document_field_is_checked(world) -> None:
    for field in ("document_type", "access_method", "representation_kind", "verification_status", "url", "retrieved_at", "content_sha256", "document_status", "source_authority", "source_class"):
        ds = clone(world)
        ds.documents[0] = ds.documents[0].model_copy(update={field: None})
        assert "fs_document_fields" in rules(ds, False), field


def test_the_type_class_authority_matrix_is_enforced(world) -> None:
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"document_type": "comparison_page"})
    assert "fs_document_type_matrix" in rules(ds, False)
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"source_authority": "secondary_editorial"})
    assert "fs_document_type_matrix" in rules(ds, False)


def test_an_external_document_must_belong_to_an_external_publisher_and_an_authority_is_never_external(world) -> None:
    ds = clone(world)
    external = next(d for d in ds.documents if d.source_class == "EXTERNAL")
    ds.documents[ds.documents.index(external)] = external.model_copy(update={"entity_id": "SRC_001"})
    assert "fs_document_type_matrix" in rules(ds, False)


def test_h5_a_document_retrieved_after_as_of_or_outside_the_window_is_rejected(world) -> None:
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"retrieved_at": AS_OF + timedelta(days=1)})
    assert "fs_capture_window" in rules(ds, False)
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"retrieved_at": RETRIEVED - timedelta(days=31)})
    assert any("spans" in m for m in messages(ds, "fs_capture_window", False))


def test_h5_superseded_iff_valid_until_before_retrieved_at(world) -> None:
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"valid_until": RETRIEVED - timedelta(days=1)})
    assert "fs_superseded_consistency" in rules(ds, False)  # expired but still 'current'
    ds.documents[0] = ds.documents[0].model_copy(update={"document_status": "superseded"})
    assert "fs_superseded_consistency" not in rules(ds, False)
    ds = clone(world)
    ds.documents[0] = ds.documents[0].model_copy(update={"document_status": "superseded"})
    assert "fs_superseded_consistency" in rules(ds, False)  # 'superseded' with no stated end


def test_as_of_is_required_before_freeze(world) -> None:
    ds = clone(world)
    ds.manifest = ds.manifest.model_copy(update={"as_of": None})
    assert "fs_capture_window" in rules(ds, True)
    assert "fs_capture_window" not in rules(ds, False)


def test_h11_the_excerpt_cap_applies_to_excerpt_and_mixed_but_not_to_a_paraphrase(world) -> None:
    long_text = ("palabra " * 801).strip()
    for kind, flagged in (("excerpt", True), ("mixed", True), ("paraphrase", False)):
        ds = clone(world)
        ds.documents[0] = ds.documents[0].model_copy(update={"content": long_text, "representation_kind": kind})
        assert ("fs_excerpt_cap" in rules(ds, False)) is flagged, kind


def test_duplicate_content_under_one_owner_or_among_external_documents_is_rejected(world) -> None:
    ds = clone(world)
    ds.documents[1] = ds.documents[1].model_copy(update={"content_sha256": ds.documents[0].content_sha256})
    assert "fs_duplicate_content" in rules(ds, False)  # same owner
    ds = clone(world)
    external = [d for d in ds.documents if d.source_class == "EXTERNAL"]
    ds.documents[ds.documents.index(external[1])] = external[1].model_copy(update={"content_sha256": external[0].content_sha256})
    assert "fs_duplicate_content" in rules(ds, False)


def test_identical_content_across_two_subjects_is_allowed_and_reported_not_rejected(world) -> None:
    ds = clone(world)
    first = ds.documents[0]  # WEB_001
    other = next(d for d in ds.documents if d.entity_id == "WEB_005" and d.document_type == first.document_type)
    ds.documents[ds.documents.index(other)] = other.model_copy(update={"content_sha256": first.content_sha256})
    assert "fs_duplicate_content" not in rules(ds, False)  # 18.5: shared group text is a finding, not an error


# --- capture and slots (H-2) -------------------------------------------------------------------------------------------------------------------


def test_h2_every_mandatory_slot_of_every_pilot_entity_must_resolve(world) -> None:
    ds = clone(world)
    ds.capture_attempts = [a for a in ds.capture_attempts if not (a.entity_id == "WEB_005" and a.slot == "fees")]
    assert any("WEB_005" in m and "fees" in m for m in messages(ds, "fs_slot_unresolved"))
    assert "fs_slot_unresolved" not in rules(ds, False)  # a completeness rule: reported while draft, never silently skipped


def test_h2_a_failed_capture_resolves_the_slot_and_is_not_a_construction_error(world) -> None:
    ds = clone(world)
    ds.capture_attempts = [a for a in ds.capture_attempts if not (a.entity_id == "WEB_005" and a.slot == "fees")]
    ds.documents = [d for d in ds.documents if not (d.entity_id == "WEB_005" and d.document_type == "fee_schedule")]
    ds.chunks = [c for c in ds.chunks if c.document_id in {d.id for d in ds.documents}]
    ds.annotations = []
    ds.capture_attempts.append(CaptureAttempt(id="CAP_900", entity_id="WEB_005", slot="fees", attempted_at=RETRIEVED, outcome="not_found"))
    kept = {c.id for c in ds.chunks}
    ds.review_log = [review("REV_001", "lint_review", "chunks", sorted(kept))]
    ds.evidence_annotations = [a for a in ds.evidence_annotations if a.chunk_id in kept]
    ds.candidates = [c for c in ds.candidates if any(c.url in (d.url, d.final_url) for d in ds.documents)]
    assert fs_issues(ds, ds.manifest, completeness=True) == []


def test_an_attempt_for_an_unknown_slot_or_the_wrong_owner_kind_is_rejected(world) -> None:
    ds = clone(world)
    ds.capture_attempts.append(CaptureAttempt(id="CAP_901", entity_id="WEB_001", slot="not_a_slot", attempted_at=RETRIEVED, outcome="not_found"))
    ds.capture_attempts.append(CaptureAttempt(id="CAP_902", entity_id="SRC_001", slot="fees", attempted_at=RETRIEVED, outcome="not_found"))
    assert len(messages(ds, "fs_capture_slot", False)) == 2


def test_a_document_in_the_wrong_slot_is_not_satisfied(world) -> None:
    ds = clone(world)
    attempt = next(a for a in ds.capture_attempts if a.slot == "fees" and a.entity_id == "WEB_001")
    other = next(d for d in ds.documents if d.entity_id == "WEB_001" and d.document_type == "help_faq")
    ds.capture_attempts[ds.capture_attempts.index(attempt)] = attempt.model_copy(update={"document_id": other.id})
    assert any("requires 'fee_schedule'" in m for m in messages(ds, "fs_capture_slot", False))


def test_the_sector_minimum_is_two_documents_per_slot(world) -> None:
    ds = clone(world)
    victim = next(d for d in ds.documents if d.document_type == "regulatory_text")
    ds.capture_attempts = [a for a in ds.capture_attempts if a.document_id != victim.id]
    assert any("regulatory_text" in m for m in messages(ds, "fs_slot_unresolved"))


def test_a_document_linked_by_no_capture_attempt_is_an_orphan(world) -> None:
    ds = clone(world)
    victim = ds.documents[0].id
    ds.capture_attempts = [a for a in ds.capture_attempts if a.document_id != victim]
    assert any(victim in m for m in messages(ds, "fs_orphan_document"))


def test_states_not_offered_requires_an_absent_annotation_in_the_linked_page(world) -> None:
    ds = clone(world)
    attempt = next(a for a in ds.capture_attempts if a.slot == "mortgage_requirements" and a.entity_id == "WEB_001")
    ds.capture_attempts[ds.capture_attempts.index(attempt)] = attempt.model_copy(update={"outcome": "states_not_offered"})
    assert "fs_states_not_offered" in rules(ds)
    chunk = next(c for c in ds.chunks if c.document_id == attempt.document_id)
    ds.evidence_annotations.append(
        EvidenceAnnotation(id="EVID_900", chunk_id=chunk.id, information_need_id="IN_103", dimension="financing_limits", evidence_type="evidence",
                           evidence_scope="property", evidence_polarity="absent", evidence_strength="high", relevance="high",
                           evidence_text=chunk.text, rationale="invented: states the product is not offered")
    )
    assert "fs_states_not_offered" not in rules(ds)


def test_a_document_that_was_never_a_logged_candidate_is_rejected(world) -> None:
    ds = clone(world)
    ds.candidates = ds.candidates[1:]
    assert "fs_candidate_log" in rules(ds)
    assert "fs_candidate_log" not in rules(ds, False)


def test_a_rejected_candidate_is_kept_and_cannot_be_an_include_with_a_reason(world) -> None:
    CandidateRecord(id="CAND_900", scope="subject_slot", slot="fees", entity_id="WEB_001", url="https://example.invalid/x", date_seen=RETRIEVED, decision="exclude", reason_code="not_canonical_for_slot")
    with pytest.raises(ValueError):
        CandidateRecord(id="CAND_901", scope="subject_slot", slot="fees", entity_id="WEB_001", url="https://example.invalid/x", date_seen=RETRIEVED, decision="include", reason_code="not_spanish")
    with pytest.raises(ValueError):
        CandidateRecord(id="CAND_902", scope="subject_slot", slot="fees", entity_id="WEB_001", date_seen=RETRIEVED, decision="exclude", reason_code="ok")
    with pytest.raises(ValueError):
        CandidateRecord(id="EXT_C001", scope="subject_slot", slot="fees", entity_id="WEB_001", date_seen=RETRIEVED, decision="exclude", reason_code="no_date")


def test_required_slot_pairs_come_from_the_manifest_and_follow_the_pilot_scope(world) -> None:
    pairs = required_slot_pairs(world, world.manifest)
    assert {e for e, _ in pairs} == {"WEB_001", "WEB_005", "WEB_008"}
    assert {s for _, s in pairs} == {"product_account", "fees", "mortgage_requirements", "opening_help", "self_employed_product", "corporate"}
    full = build_world(10, stage="full")
    assert len(required_slot_pairs(full, full.manifest)) == 60  # slot matrix 9: 10 x 6 mandatory subject slots


# --- chunks (H-6, H-13) -------------------------------------------------------------------------------------------------------------------------


def test_h6_offsets_must_reproduce_the_text(world) -> None:
    ds = clone(world)
    chunk = ds.chunks[0]
    ds.chunks[0] = chunk.model_copy(update={"char_start": chunk.char_start + 1, "char_end": chunk.char_end + 1})
    assert "fs_chunk_offsets" in rules(ds, False)
    ds = clone(world)
    ds.chunks[0] = ds.chunks[0].model_copy(update={"char_end": 10**6})
    assert "fs_chunk_offsets" in rules(ds, False)
    ds = clone(world)
    ds.chunks[0] = ds.chunks[0].model_copy(update={"char_start": None, "char_end": None})
    assert any("no char_start" in m for m in messages(ds, "fs_chunk_offsets", False))


def test_a_chunk_offset_pair_must_be_given_together_and_ordered() -> None:
    with pytest.raises(ValueError):
        Chunk(id="CHUNK_001", document_id="DOC_001", entity_id="E", text="x", char_start=1)
    with pytest.raises(ValueError):
        Chunk(id="CHUNK_001", document_id="DOC_001", entity_id="E", text="x", char_start=5, char_end=5)


def test_h13_a_chunk_above_350_words_is_rejected(world) -> None:
    ds = clone(world)
    doc = ds.documents[0]
    big = ("palabra " * 351).strip()
    ds.documents[0] = doc.model_copy(update={"content": big, "representation_kind": "paraphrase"})
    first = next(c for c in ds.chunks if c.document_id == doc.id)
    ds.chunks[ds.chunks.index(first)] = first.model_copy(update={"text": big, "char_start": 0, "char_end": len(big)})
    assert "fs_chunk_size" in rules(ds, False)


def test_h13_the_lint_must_be_reviewed_for_every_chunk(world) -> None:
    ds = clone(world)
    ds.review_log = [review("REV_001", "lint_review", "chunks", [c.id for c in ds.chunks][:-1])]
    assert any(ds.chunks[-1].id in m for m in messages(ds, "fs_lint_review"))
    assert "fs_lint_review" not in rules(ds, False)


def test_overlapping_chunks_of_one_document_are_rejected(world) -> None:
    ds = clone(world)
    doc = ds.documents[0]
    first, second = [c for c in ds.chunks if c.document_id == doc.id][:2]
    ds.chunks[ds.chunks.index(second)] = second.model_copy(update={"char_start": first.char_start + 1, "char_end": first.char_start + 1 + len(second.text), "text": doc.content[first.char_start + 1 : first.char_start + 1 + len(second.text)]})
    assert "fs_chunk_overlap" in rules(ds, False)


def test_the_lint_flags_are_the_documented_ones() -> None:
    from data.fs_lint import LINT_FLAGS, lint_chunk

    def chunk(text):
        return Chunk(id="CHUNK_001", document_id="DOC_001", entity_id="E", text=text)

    assert "begins_with_conjunction_or_anaphor" in lint_chunk(chunk("En otro caso, 5 euros al mes."), max_words=350)
    assert "begins_with_conjunction_or_anaphor" in lint_chunk(chunk("Esta cuenta no tiene límite."), max_words=350)
    assert "ends_unfinished" in lint_chunk(chunk("Documentación necesaria:"), max_words=350)
    assert "marker_without_legend" in lint_chunk(chunk("Cuenta sin comisiones*"), max_words=350)
    assert "marker_without_legend" not in lint_chunk(chunk("Cuenta sin comisiones* (*si domicilias nómina)"), max_words=350)
    assert "unconditioned_fee_claim" in lint_chunk(chunk("Cuenta gratis."), max_words=350)
    assert "unconditioned_fee_claim" not in lint_chunk(chunk("Cuenta gratis sin condiciones."), max_words=350)
    assert "unconditioned_fee_claim" not in lint_chunk(chunk("Cuenta sin comisión si domicilias una nómina."), max_words=350)
    assert "over_size_bound" in lint_chunk(chunk("palabra " * 5), max_words=4)
    assert lint_chunk(chunk("Financiación de hasta el 80 por ciento del valor de tasación."), max_words=350) == []
    assert set(LINT_FLAGS) >= {"over_size_bound", "ends_unfinished"}


def test_lint_flags_are_reported_never_fixed(world) -> None:
    ds = clone(world)
    first = ds.chunks[0]
    report_before = lint_report(ds, ds.manifest)
    assert ds.chunks[0].text == first.text
    assert isinstance(report_before, dict)


# --- annotations (H-6, D-8, 24.9.2 item 5) -------------------------------------------------------------------------------------------------------


def _annotation(world):
    return world.evidence_annotations[0]


def test_conditional_requires_a_condition_text_that_is_a_substring_of_the_chunk(world) -> None:
    ds = clone(world)
    ds.evidence_annotations[0] = _annotation(ds).model_copy(update={"condition_text": None})
    assert "fs_condition_text" in rules(ds, False)
    ds.evidence_annotations[0] = _annotation(ds).model_copy(update={"condition_text": "texto que no está en el chunk"})
    assert "fs_condition_text" in rules(ds, False)


def test_exists_must_not_carry_a_condition_text(world) -> None:
    ds = clone(world)
    ds.evidence_annotations[0] = _annotation(ds).model_copy(update={"evidence_polarity": "exists"})
    assert any("must not carry" in m for m in messages(ds, "fs_condition_text", False))


def test_the_same_chunk_need_dimension_subject_and_product_is_judged_once(world) -> None:
    ds = clone(world)
    ds.evidence_annotations.append(_annotation(ds).model_copy(update={"id": "EVID_800"}))
    assert "fs_duplicate_annotation" in rules(ds, False)


def test_two_subjects_may_annotate_one_chunk_of_a_source_document(world) -> None:
    ds = clone(world)
    external = next(c for c in ds.chunks if ds.documents[[d.id for d in ds.documents].index(c.document_id)].document_type == "comparison_page")
    for index, subject in enumerate(("WEB_001", "WEB_005")):
        ds.evidence_annotations.append(
            EvidenceAnnotation(id=f"EVID_81{index}", chunk_id=external.id, information_need_id="IN_102", dimension="account_features", evidence_type="evidence",
                               evidence_scope="property", evidence_polarity="exists", evidence_strength="medium", relevance="high",
                               evidence_text=external.text, rationale="invented", subject_entity_id=subject)
        )
    assert "fs_duplicate_annotation" not in rules(ds, False)


def test_h9_a_document_with_a_grade_two_chunk_must_be_verified_against_raw(world) -> None:
    ds = clone(world)
    annotated = ds.evidence_annotations[0].chunk_id
    doc_id = next(c.document_id for c in ds.chunks if c.id == annotated)
    ds.documents[[d.id for d in ds.documents].index(doc_id)] = next(d for d in ds.documents if d.id == doc_id).model_copy(update={"verification_status": "partially_verified"})
    assert any(doc_id in m for m in messages(ds, "fs_verification", False))
    # an unannotated document may stay unverified: the gate is about documents that contribute grade >= 2
    ds2 = clone(world)
    unannotated = next(d for d in ds2.documents if d.id != doc_id and d.document_type == "corporate_information")
    ds2.documents[ds2.documents.index(unannotated)] = unannotated.model_copy(update={"verification_status": "unverified"})
    assert not messages(ds2, "fs_verification", False)


# --- provenance (H-8) ------------------------------------------------------------------------------------------------------------------------------


def test_h8_provenance_must_be_declared_for_every_layer(world) -> None:
    ds = clone(world)
    provenance = dict(ds.manifest.record_provenance)
    provenance.pop("documents")
    ds.manifest = ds.manifest.model_copy(update={"record_provenance": provenance, "annotation_basis": None})
    assert len(messages(ds, "fs_provenance", False)) == 2


def test_h8_a_reviewed_claim_needs_a_review_log_entry(world) -> None:
    ds = clone(world)
    ds.evidence_annotations[0] = _annotation(ds).model_copy(update={"annotation_basis": "llm_drafted_human_reviewed"})
    assert any("no annotation_review entry" in m for m in messages(ds, "fs_provenance", False))
    ds.review_log.append(review("REV_002", "annotation_review", "evidence_annotations", [_annotation(ds).id]))
    assert not any("no annotation_review" in m for m in messages(ds, "fs_provenance", False))


def test_a_review_entry_must_reference_existing_records(world) -> None:
    ds = clone(world)
    ds.review_log.append(review("REV_003", "annotation_review", "evidence_annotations", ["EVID_999"]))
    assert "fs_review_log" in rules(ds, False)


# --- conflicts (H-12, 24.10) -----------------------------------------------------------------------------------------------------------------------


def _conflict_world():
    ds = build_world()
    official = next(c for c in ds.chunks if ds.documents[[d.id for d in ds.documents].index(c.document_id)].document_type == "product_page" and ds.documents[[d.id for d in ds.documents].index(c.document_id)].entity_id == "WEB_001" and c.metadata["position"] == 2)
    external = next(c for c in ds.chunks if ds.documents[[d.id for d in ds.documents].index(c.document_id)].document_type == "comparison_page")
    common = dict(information_need_id="IN_101", dimension="account_maintenance_fee", evidence_type="evidence", evidence_strength="high", relevance="high", rationale="invented")
    ds.evidence_annotations.append(EvidenceAnnotation(id="EVID_820", chunk_id=official.id, evidence_scope="product", evidence_polarity="exists", evidence_text=official.text, product_label="Cuenta Alfa", **common))
    ds.evidence_annotations.append(EvidenceAnnotation(id="EVID_821", chunk_id=external.id, evidence_scope="product", evidence_polarity="absent", evidence_text=external.text, product_label="Cuenta Alfa", subject_entity_id="WEB_001", **common))
    return ds


def test_h12_an_opposite_polarity_pair_on_the_same_basis_needs_a_source_conflict() -> None:
    ds = _conflict_world()
    assert candidate_conflicts(ds) == [("EVID_820", "EVID_821")]
    assert "fs_unrecorded_conflict" in rules(ds)
    ds.source_conflicts.append(SourceConflict(id="CONF_001", information_need_id="IN_101", dimension="account_maintenance_fee", subject_entity_id="WEB_001", annotation_ids=["EVID_820", "EVID_821"], condition_relation="both_unconditional"))
    assert rules(ds) == set()  # recorded: both sources are kept, none removed, no grade changed
    assert len(ds.evidence_annotations) == len(_conflict_world().evidence_annotations)


def test_a_different_product_is_not_a_same_basis_conflict() -> None:
    ds = _conflict_world()
    ds.evidence_annotations[-1] = ds.evidence_annotations[-1].model_copy(update={"product_label": "Cuenta Beta"})
    assert candidate_conflicts(ds) == []


def test_a_superseded_or_disjoint_source_is_not_a_same_basis_conflict() -> None:
    ds = _conflict_world()
    external = next(d for d in ds.documents if d.document_type == "comparison_page")
    ds.documents[ds.documents.index(external)] = external.model_copy(update={"document_status": "superseded", "valid_until": RETRIEVED - timedelta(days=5)})
    assert candidate_conflicts(ds) == []


def test_a_conflict_record_is_validated_against_the_annotations_it_links() -> None:
    ds = _conflict_world()
    base = dict(information_need_id="IN_101", dimension="account_maintenance_fee", subject_entity_id="WEB_001", annotation_ids=["EVID_820", "EVID_821"], condition_relation="both_unconditional")
    for update, fragment in (
        ({"annotation_ids": ["EVID_820", "EVID_999"]}, "unknown annotation"),
        ({"dimension": "other_account_charges"}, "share the need and dimension"),
        ({"subject_entity_id": "WEB_005"}, "attrib(a)"),
        ({"condition_relation": "equivalent"}, "'equivalent' requires"),
    ):
        trial = clone(ds)
        trial.source_conflicts = [SourceConflict(id="CONF_002", **{**base, **update})]
        assert any(fragment in m for m in messages(trial, "fs_conflict")), fragment


def test_a_conflict_that_links_one_document_twice_is_rejected() -> None:
    ds = _conflict_world()
    chunk = next(c for c in ds.chunks if c.id == ds.evidence_annotations[-2].chunk_id)
    ds.evidence_annotations[-1] = ds.evidence_annotations[-1].model_copy(update={"chunk_id": chunk.id, "evidence_text": chunk.text})
    ds.source_conflicts.append(SourceConflict(id="CONF_003", information_need_id="IN_101", dimension="account_maintenance_fee", subject_entity_id="WEB_001", annotation_ids=["EVID_820", "EVID_821"], condition_relation="both_unconditional"))
    assert any("two distinct documents" in m for m in messages(ds, "fs_conflict"))


def test_the_explanation_of_a_non_same_basis_conflict_is_determined_by_the_facets() -> None:
    ds = _conflict_world()
    ds.evidence_annotations[-1] = ds.evidence_annotations[-1].model_copy(update={"product_label": "Cuenta Beta"})
    record = dict(id="CONF_004", information_need_id="IN_101", dimension="account_maintenance_fee", subject_entity_id="WEB_001", annotation_ids=["EVID_820", "EVID_821"], condition_relation="both_unconditional")
    ds.source_conflicts = [SourceConflict(**record, likely_explanation="unresolved")]
    assert any("expected 'different_product'" in m for m in messages(ds, "fs_conflict"))
    ds.source_conflicts = [SourceConflict(**record, likely_explanation="different_product")]
    assert not messages(ds, "fs_conflict")


def test_a_same_basis_conflict_may_stay_unresolved() -> None:
    ds = _conflict_world()
    ds.source_conflicts = [SourceConflict(id="CONF_005", information_need_id="IN_101", dimension="account_maintenance_fee", subject_entity_id="WEB_001", annotation_ids=["EVID_820", "EVID_821"], condition_relation="both_unconditional", likely_explanation="unresolved")]
    assert not messages(ds, "fs_conflict")


# --- H-10 ---------------------------------------------------------------------------------------------------------------------------------------------


def test_h10_the_external_limits_use_integer_exact_shares_over_all_documents_and_chunks() -> None:
    ds = build_world(10, stage="full")
    c = external_composition(ds)
    assert (c["N_docs"], c["E_docs"]) == (68, 4)
    assert 5 * c["E_docs"] <= c["N_docs"] and 5 * c["E_chunks"] <= c["N_chunks"]
    assert not messages(ds, "fs_external_limits")


def test_h10_a_pilot_slice_is_not_gated_by_the_external_limits_but_a_full_build_is() -> None:
    pilot = build_world()
    c = external_composition(pilot)
    assert (c["N_docs"], c["E_docs"]) == (26, 4)  # 4 of 26 is 15 %: inside the limit, but a pilot is never gated by it (18.6)
    ds = build_world(10, stage="full")
    publisher = next(d for d in ds.documents if d.source_class == "EXTERNAL")
    for i in range(3):
        extra = publisher.model_copy(update={"id": f"DOC_90{i}", "content_sha256": f"{i}" * 64})
        ds.documents.append(extra)
    assert any("exceeds" in m or "owns" in m for m in messages(ds, "fs_external_limits"))


def test_h10_publisher_count_and_categories_are_required() -> None:
    ds = build_world(10, stage="full", with_externals=False)
    msgs = messages(ds, "fs_external_limits")
    assert any("0 external publisher" in m for m in msgs)
    assert any("comparator" in m for m in msgs)


def test_the_stage_pilot_skips_h10_and_checks_only_the_pilot_subjects(world) -> None:
    ds = clone(world)
    assert "fs_external_limits" not in rules(ds)


def test_status_freeze_candidate_turns_the_completeness_tier_on_by_default() -> None:
    ds = build_world(10, stage="full", status="freeze_candidate", lint_reviewed=False)
    assert "fs_lint_review" in {i.rule for i in validate_dataset(ds)}  # validate_dataset follows the manifest status
    draft = build_world(10, stage="full", status="draft", lint_reviewed=False)
    assert "fs_lint_review" not in {i.rule for i in validate_dataset(draft)}
