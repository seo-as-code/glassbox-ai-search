"""IP-4: ``CaptureAttempt`` (Financial Services 15, 24.3, H-2; D-18) and the state S3.

A failed capture means the (entity, need) pair is *unknown*, not a retrieval failure. The absence of a CaptureAttempt is never
read as a number; ``states_not_offered`` is S2 (``absent_stated``), not S3; the slot -> need mapping is an explicit input.
"""
from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from config.settings import Settings
from data.capture import (
    CAPTURE_ATTEMPT_ID_PATTERN,
    capture_attempt_issues,
    failed_capture_slots,
    is_failed_capture,
    unresolved_slots,
)
from data.loader import load_capture_attempts, load_dataset
from data.models import CaptureAttempt
from data.validation import validate_dataset
from tests.retrieval_support import N1, ann, capture, dataset, doc, entity, world

FAILURES = ["not_found", "blocked", "paywalled", "requires_login", "timeout", "js_unrenderable", "pdf_unextractable", "withdrawn"]


# --- the record ---------------------------------------------------------------------------


def test_an_ok_attempt_needs_a_document_and_a_failure_must_not_have_one() -> None:
    assert capture("CAP_001", "E1", "fees", "ok", "dE1").document_id == "dE1"
    with pytest.raises(ValidationError):
        capture("CAP_001", "E1", "fees", "ok", None)
    for outcome in FAILURES:
        assert capture("CAP_002", "E1", "fees", outcome).document_id is None
        with pytest.raises(ValidationError):
            capture("CAP_002", "E1", "fees", outcome, "dE1")


def test_states_not_offered_may_link_the_page_that_states_the_absence() -> None:
    assert capture("CAP_003", "E1", "mortgage", "states_not_offered", "dE1").document_id == "dE1"
    assert capture("CAP_003", "E1", "mortgage", "states_not_offered").document_id is None


def test_unknown_outcomes_and_extra_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        capture("CAP_004", "E1", "fees", "silently_skipped")
    with pytest.raises(ValidationError):
        CaptureAttempt(id="CAP_005", entity_id="E1", slot="s", attempted_at="2026-11-04", outcome="ok",
                       document_id="d", secret="x")  # type: ignore[call-arg]


def test_only_failed_captures_are_failures() -> None:
    assert not is_failed_capture(capture("CAP_006", "E1", "fees", "ok", "dE1"))
    assert not is_failed_capture(capture("CAP_007", "E1", "fees", "states_not_offered", "dE1"))
    assert all(is_failed_capture(capture("CAP_008", "E1", "fees", o)) for o in FAILURES)


# --- loading -----------------------------------------------------------------------------


def test_a_dataset_directory_without_the_layer_has_no_capture_attempts(tmp_path) -> None:
    assert load_capture_attempts(Settings(data_dir=tmp_path)) == []


def test_capture_attempts_are_loaded_from_jsonl(tmp_path) -> None:
    path = tmp_path / "capture_attempts"
    path.mkdir()
    rows = [
        {"id": "CAP_001", "entity_id": "E1", "slot": "fees", "attempted_at": "2026-11-04", "outcome": "not_found"},
        {"id": "CAP_002", "entity_id": "E1", "slot": "product_account", "attempted_at": "2026-11-04", "outcome": "ok",
         "document_id": "dE1", "access_method": "manual_copy"},
    ]
    (path / "capture_attempts.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    loaded = load_capture_attempts(Settings(data_dir=tmp_path))
    assert [a.id for a in loaded] == ["CAP_001", "CAP_002"] and loaded[1].access_method == "manual_copy"


def test_the_frozen_baseline_has_no_capture_attempts_and_validates_unchanged() -> None:
    ds = load_dataset()
    assert ds.capture_attempts == []
    assert validate_dataset(ds) == []


# --- referential checks ------------------------------------------------------------------------


def test_referential_issues_are_reported() -> None:
    ds = dataset(
        [entity("E1"), entity("E2")], [doc("dE1", "E1")], [],
        captures=[
            capture("CAP_001", "E1", "s", "ok", "dE1"),           # fine
            capture("CAP_002", "E9", "s", "not_found"),           # unknown entity
            capture("CAP_003", "E2", "s", "ok", "dE1"),           # document owned by another entity
            capture("CAP_004", "E1", "s", "ok", "dNOPE"),         # unknown document
            capture("BAD_5", "E1", "s", "not_found"),             # id convention
            capture("CAP_001", "E1", "t", "not_found"),           # duplicate id
        ],
    )
    by_id = {}
    for attempt_id, message in capture_attempt_issues(ds):
        by_id.setdefault(attempt_id, []).append(message)
    assert any("unknown entity" in m for m in by_id["CAP_002"])
    assert any("owned by" in m for m in by_id["CAP_003"])
    assert any("unknown document_id" in m for m in by_id["CAP_004"])
    assert any("does not match" in m for m in by_id["BAD_5"])
    assert any("duplicate" in m for m in by_id["CAP_001"])
    assert CAPTURE_ATTEMPT_ID_PATTERN.match("CAP_031")


def test_validate_dataset_reports_capture_problems_as_issues() -> None:
    ds, _ = world([])
    ds.capture_attempts = [capture("CAP_001", "E9", "s", "not_found")]
    assert "capture_attempt" in {i.rule for i in validate_dataset(ds)}


# --- H-2 -----------------------------------------------------------------------------------------


def test_unresolved_slots_are_those_with_neither_document_nor_attempt() -> None:
    ds, _ = world([])
    ds.capture_attempts = [
        capture("CAP_001", "E1", "fees", "ok", "dE1"),
        capture("CAP_002", "E1", "mortgage", "not_found"),
        capture("CAP_003", "E2", "mortgage", "states_not_offered", "dE2"),
    ]
    required = [("E1", "fees"), ("E1", "mortgage"), ("E2", "mortgage"), ("E2", "fees"), ("E1", "corporate")]
    assert unresolved_slots(ds, required) == [("E1", "corporate"), ("E2", "fees")]
    assert unresolved_slots(ds, []) == []


# --- S3 / support_status -----------------------------------------------------------------------


SLOT_NEEDS = {"fees": {N1}, "opening_help": {"N2"}}


def test_failed_capture_slots_use_the_supplied_slot_need_mapping() -> None:
    attempts = [capture("CAP_001", "E1", "fees", "timeout"), capture("CAP_002", "E1", "opening_help", "blocked"),
                capture("CAP_003", "E2", "fees", "not_found"), capture("CAP_004", "E1", "fees", "ok", "dE1")]
    assert failed_capture_slots("E1", N1, attempts, SLOT_NEEDS) == ["fees"]
    assert failed_capture_slots("E1", "N2", attempts, SLOT_NEEDS) == ["opening_help"]
    assert failed_capture_slots("E9", N1, attempts, SLOT_NEEDS) == []


def test_a_failed_capture_without_a_slot_need_mapping_is_refused_not_guessed() -> None:
    with pytest.raises(ValueError, match="slot_needs"):
        failed_capture_slots("E1", N1, [capture("CAP_001", "E1", "fees", "timeout")], None)
    assert failed_capture_slots("E1", N1, [capture("CAP_001", "E1", "fees", "ok", "dE1")], None) == []  # nothing failed


def test_support_status_order_supported_absent_unretrieved_not_in_corpus() -> None:
    _, d = world([
        ann("A1", "cE1"),                                                       # E1 supported
        ann("A2", "cE2", evidence_polarity="absent"),                           # E2 absent_stated
    ])
    failed = [capture("CAP_001", "E1", "fees", "not_found"), capture("CAP_002", "E2", "fees", "not_found")]
    assert d.support_status("E1", N1, failed, SLOT_NEEDS) == "supported"          # supported beats a failed capture
    assert d.support_status("E2", N1, failed, SLOT_NEEDS) == "absent_stated"      # absent_stated beats a failed capture
    _, d2 = world([])
    assert d2.support_status("E1", N1, failed, SLOT_NEEDS) == "source_unretrieved"
    assert d2.support_status("E1", N1, [], SLOT_NEEDS) == "not_in_corpus"
    assert d2.support_status("E1", N1, ()) == "not_in_corpus"


def test_a_failed_capture_for_a_slot_that_does_not_serve_the_need_does_not_make_the_pair_unknown() -> None:
    _, d = world([])
    attempts = [capture("CAP_001", "E1", "opening_help", "not_found")]
    assert d.support_status("E1", N1, attempts, SLOT_NEEDS) == "not_in_corpus"


def test_states_not_offered_is_not_a_failed_capture() -> None:
    _, d = world([])
    attempts = [capture("CAP_001", "E1", "fees", "states_not_offered", "dE1")]
    assert d.support_status("E1", N1, attempts, SLOT_NEEDS) == "not_in_corpus"  # S2 needs its annotation (absent_stated)


def test_weak_support_is_reported_as_not_in_corpus() -> None:
    _, d = world([ann("A1", "cE1", evidence_type="claim")])  # base 1: S = 1
    assert d.entity_support("E1", N1) == 1
    assert d.support_status("E1", N1, ()) == "not_in_corpus"
