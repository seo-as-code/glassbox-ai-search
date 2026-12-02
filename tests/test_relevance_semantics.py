"""LEGACY BASELINE INCONSISTENCY (Hospitality v0.3.2) and its non-replication in v0.4.0.

Five frozen v0.3.2 annotations are coded ``relevance="none"`` although they are
explicit, on-topic ``evidence`` statements, which contradicts the strict
topical-relevance semantics (relevance is never polarity or entity fit). The
frozen dataset is NOT corrected; v0.4.0 declares strict semantics and the
validator enforces them. See docs/methodology.md and specification 12.5.
"""
from __future__ import annotations

from collections import Counter

from config.settings import DATASETS_ROOT
from data.loader import Dataset, load_dataset
from data.manifest import DatasetManifest, ValidationProfile, load_manifest
from data.models import EvidenceAnnotation, RelevanceLabel
from data.validation import find_legacy_relevance_anomalies, validate_dataset

LEGACY_ANOMALY_IDS = ["EVID_011", "EVID_023", "EVID_055", "EVID_057", "EVID_058"]


def _manifest(**overrides) -> DatasetManifest:
    base = dict(
        dataset_id="t", version="0.0.1", domain="t", description="d", status="draft", language="es",
        chunking_policy="condition_complete",
        validation=ValidationProfile(min_entities=0, min_information_needs=0, min_documents_per_entity=0,
                                     min_distinct_themes_per_entity=0,
                                     min_entities_with_distributed_evidence_share=0.0),
    )
    base.update(overrides)
    return DatasetManifest(**base)


def _annotation(ann_id: str, evidence_type: str, relevance: str) -> EvidenceAnnotation:
    return EvidenceAnnotation(
        id=ann_id, chunk_id="CHUNK_001", information_need_id="IN_101", dimension="d",
        evidence_type=evidence_type, evidence_scope="property", evidence_polarity="exists",
        evidence_strength="low", relevance=relevance, evidence_text="x", rationale="r",
    )


def _dataset(annotations=(), labels=()) -> Dataset:
    return Dataset(entities=[], documents=[], chunks=[], information_needs=[], queries=[],
                   relevance_labels=list(labels), evidence_annotations=list(annotations))


def _rules(ds: Dataset, manifest: DatasetManifest) -> list[str]:
    return [i.rule for i in validate_dataset(ds, manifest)]


# --- the legacy anomaly is documented exactly, and the frozen data is untouched --------


def test_legacy_baseline_inconsistency_is_exactly_the_documented_five() -> None:
    ds = load_dataset()
    assert find_legacy_relevance_anomalies(ds) == LEGACY_ANOMALY_IDS
    rows = [a for a in ds.evidence_annotations if a.id in LEGACY_ANOMALY_IDS]
    assert {a.evidence_type for a in rows} == {"evidence"}
    assert {a.relevance for a in rows} == {"none"}
    assert Counter(a.evidence_polarity for a in rows) == {"absent": 3, "typical": 1, "exists": 1}
    assert len(ds.evidence_annotations) == 62


def test_every_other_none_row_in_the_baseline_is_noise() -> None:
    ds = load_dataset()
    none_rows = [a for a in ds.evidence_annotations if a.relevance == "none"]
    assert len(none_rows) == 16
    assert {a.evidence_type for a in none_rows if a.id not in LEGACY_ANOMALY_IDS} == {"noise"}


def test_the_baseline_keeps_legacy_semantics_and_still_validates() -> None:
    ds = load_dataset()
    assert ds.manifest is not None and ds.manifest.relevance_semantics == "legacy_v0_3"
    assert validate_dataset(ds) == []


def test_judged_by_strict_semantics_the_baseline_would_show_exactly_those_five() -> None:
    ds = load_dataset()
    assert ds.manifest is not None
    strict = ds.manifest.model_copy(update={"relevance_semantics": "strict_topical"})
    flagged = [i for i in validate_dataset(ds, strict) if i.rule == "relevance_polarity_conflation"]
    assert len(flagged) == 5
    assert [i.message.split()[1] for i in flagged] == LEGACY_ANOMALY_IDS


# --- v0.4.0 does not replicate it --------------------------------------------------------


def test_strict_semantics_reject_relevance_none_on_non_noise_rows() -> None:
    strict = _manifest(relevance_semantics="strict_topical")
    for evidence_type in ("evidence", "claim", "inference"):
        assert "relevance_polarity_conflation" in _rules(_dataset([_annotation("EVID_001", evidence_type, "none")]), strict)


def test_strict_semantics_accept_none_on_noise_and_any_other_relevance() -> None:
    strict = _manifest(relevance_semantics="strict_topical")
    ok = [_annotation("EVID_001", "noise", "none")] + [
        _annotation(f"EVID_0{i}", t, r) for i, (t, r) in enumerate(
            [("evidence", "high"), ("evidence", "low"), ("claim", "low"), ("inference", "medium")], start=2)
    ]
    assert "relevance_polarity_conflation" not in _rules(_dataset(ok), strict)


def test_legacy_semantics_do_not_flag_anything() -> None:
    legacy = _manifest(relevance_semantics="legacy_v0_3")
    assert "relevance_polarity_conflation" not in _rules(_dataset([_annotation("EVID_001", "evidence", "none")]), legacy)


# --- D-6: entity x need relevance is derived, never stored ------------------------------


def test_a_derived_dataset_must_not_store_relevance_labels() -> None:
    label = RelevanceLabel(id="REL_001", entity_id="WEB_001", information_need_id="IN_101", score=2, rationale="r")
    derived = _manifest(entity_level_relevance="derived")
    assert "stored_relevance_label_in_derived_dataset" in _rules(_dataset(labels=[label]), derived)
    assert "stored_relevance_label_in_derived_dataset" not in _rules(_dataset(), derived)
    stored = _manifest(entity_level_relevance="stored")
    assert "stored_relevance_label_in_derived_dataset" not in _rules(_dataset(labels=[label]), stored)
