"""Regression tests proving Hospitality v0.3.2 is still FROZEN and reproducible.

The expected values come from tests/hospitality_baseline.py, an independent
oracle of the frozen baseline (public edition) — not from the dataset's own
manifest. See that module's docstring.
"""
from __future__ import annotations

import shutil

import pytest

from config.settings import DEFAULT_DATASET_REF, DEFAULT_SETTINGS, settings_for
from data.integrity import main as integrity_main
from data.loader import load_dataset
from data.manifest import (
    HASH_MANIFEST_NAME,
    ValidationProfile,
    compute_hashes,
    read_hash_manifest,
    verify_hash_manifest,
)
from data.validation import classify_evidence_coverage, validate_dataset
from tests.hospitality_baseline import (
    BASELINE_DIR,
    BASELINE_REF,
    COUNTS,
    DIMENSIONS_BY_NEED,
    SHA256,
    TANGENTIAL_THEMES,
    THRESHOLDS,
)


def test_frozen_files_match_the_independent_sha256_oracle() -> None:
    assert compute_hashes(BASELINE_DIR) == SHA256, "the frozen Hospitality dataset changed — this is forbidden"


def test_recorded_hash_manifest_matches_the_oracle_and_verifies() -> None:
    assert read_hash_manifest(BASELINE_DIR) == SHA256
    assert verify_hash_manifest(BASELINE_DIR) == []


def test_hash_verification_detects_tampering(tmp_path) -> None:
    copy = tmp_path / "v0.3.2"
    shutil.copytree(BASELINE_DIR, copy)
    assert verify_hash_manifest(copy) == []
    queries = copy / "queries" / "queries.jsonl"
    queries.write_bytes(queries.read_bytes() + b" ")
    (copy / "stray.txt").write_text("x", encoding="utf-8")
    (copy / "entities" / "entities.jsonl").unlink()
    problems = verify_hash_manifest(copy)
    assert "hash mismatch: queries/queries.jsonl" in problems
    assert "unlisted file: stray.txt" in problems
    assert "missing file: entities/entities.jsonl" in problems


def test_integrity_cli_refuses_to_overwrite_a_recorded_manifest(capsys) -> None:
    assert integrity_main(["write", str(BASELINE_DIR)]) == 1
    assert "refusing to overwrite" in capsys.readouterr().out
    assert integrity_main(["verify", str(BASELINE_DIR)]) == 0


def test_baseline_is_the_default_dataset_and_is_registered() -> None:
    assert DEFAULT_DATASET_REF == BASELINE_REF
    assert DEFAULT_SETTINGS.data_dir == BASELINE_DIR
    assert settings_for(BASELINE_REF).data_dir == BASELINE_DIR


def test_baseline_record_counts_and_identity() -> None:
    ds = load_dataset(settings_for(BASELINE_REF))
    for name, expected in COUNTS.items():
        assert len(getattr(ds, name)) == expected, name
    assert ds.manifest is not None
    assert ds.manifest.ref == BASELINE_REF
    assert ds.manifest.status == "frozen"
    assert all(e.role == "subject" for e in ds.entities)


def test_manifest_reproduces_the_legacy_v032_validation_constants_exactly() -> None:
    ds = load_dataset()
    manifest = ds.manifest
    assert manifest is not None
    assert manifest.validation.model_dump() == THRESHOLDS
    assert manifest.dimension_sets() == DIMENSIONS_BY_NEED
    assert set(manifest.tangential_themes) == TANGENTIAL_THEMES
    assert manifest.validation == ValidationProfile()  # library defaults == the v0.3.2 numbers
    assert manifest.chunking_policy == "sentence_per_chunk"
    assert manifest.require_document_provenance is False


def test_baseline_validates_with_zero_issues_implicitly_and_explicitly() -> None:
    ds = load_dataset()
    assert validate_dataset(ds) == []
    assert validate_dataset(ds, ds.manifest) == []


def test_baseline_evidence_coverage_is_unchanged() -> None:
    coverage = classify_evidence_coverage(load_dataset())
    assert len(coverage) == 16
    assert {k for k, v in coverage.items() if v == "not_covered"} == {("IN_001", "quiet_room"), ("IN_004", "safety")}
    assert {k for k, v in coverage.items() if v == "partially_covered"} == {
        ("IN_003", "privacy"),
        ("IN_004", "room_size"),
        ("IN_005", "shuttle_or_transfer"),
    }
    assert sum(1 for v in coverage.values() if v == "covered") == 11


def test_annotation_provenance_is_recorded_without_touching_the_frozen_annotations() -> None:
    """Decision 7: v0.3.2 annotations are 'llm_drafted_human_reviewed'. The 62 annotations
    themselves are byte-frozen (no per-annotation field), so the provenance lives in the manifest."""
    ds = load_dataset()
    assert ds.manifest is not None
    assert ds.manifest.annotation_basis == "llm_drafted_human_reviewed"
    assert all(a.annotation_basis is None for a in ds.evidence_annotations)


def test_dataset_id_and_version_are_separate_and_compose_the_full_identifier() -> None:
    ds = load_dataset()
    assert ds.manifest is not None
    assert ds.manifest.dataset_id == "hospitality_es_hotels"
    assert ds.manifest.version == "0.3.2"
    assert ds.manifest.ref == "hospitality_es_hotels@0.3.2" == BASELINE_REF


def test_provenance_is_declared_only_where_it_is_documented() -> None:
    """Only the annotations' provenance is declared (by the project owner). Everything else —
    entities, documents, chunks, needs, queries, relevance labels — is 'not_recorded':
    provenance is never inferred where no evidence of it exists."""
    manifest = load_dataset().manifest
    assert manifest is not None
    assert manifest.provenance_for("evidence_annotations") == "llm_drafted_human_reviewed"
    for layer in ("entities", "documents", "chunks", "information_needs", "queries", "relevance_labels"):
        assert manifest.record_provenance[layer] == "not_recorded", layer  # explicit in the file
        assert manifest.provenance_for(layer) == "not_recorded"


def test_manifest_thresholds_are_honoured_not_hardcoded() -> None:
    """Same data, stricter manifest -> new issues; looser manifest -> fewer. Proves validation
    reads the manifest instead of module constants."""
    ds = load_dataset()
    assert ds.manifest is not None
    stricter = ds.manifest.model_copy(
        update={"validation": ds.manifest.validation.model_copy(update={"min_entities": 11})}
    )
    issues = validate_dataset(ds, stricter)
    assert [i.rule for i in issues] == ["dataset_scope"]
    assert "Expected >= 11 entities, found 10" in issues[0].message


def test_frozen_baseline_directory_holds_no_financial_services_material() -> None:
    names = " ".join(compute_hashes(BASELINE_DIR))
    assert "financial" not in names.lower()
    assert HASH_MANIFEST_NAME not in compute_hashes(BASELINE_DIR)


@pytest.mark.parametrize("name", sorted(SHA256))
def test_each_frozen_file_exists(name: str) -> None:
    assert (BASELINE_DIR / name).is_file()
