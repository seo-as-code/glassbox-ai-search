"""Ground Truth Freeze Review §6 — Evidence Coverage classification.

Synthetic fixtures exercise the three-state classify_evidence_coverage()
boundary conditions directly (not part of validate_dataset()'s issue
list, since not_covered is an accepted corpus property, not a defect —
see docs/methodology.md, "Evidence Coverage classification"). A second
test locks in the real dataset's known gap dimensions so a future
change to the corpus or the classifier surfaces here instead of only
being noticed by eye in the audit report.
"""
from __future__ import annotations

from data.loader import Dataset, load_dataset
from data.models import EvidenceAnnotation
from data.validation import classify_evidence_coverage
from tests.hospitality_baseline import DIMENSIONS_BY_NEED

# IN_001's real observable dimensions (data.validation.DIMENSIONS_BY_NEED) —
# reused so this test exercises genuinely valid (need, dimension) pairs
# rather than placeholder strings.
_IFEMA = "IFEMA_proximity"
_MEETING = "meeting_facilities"
_AIRPORT = "airport_access"
_QUIET = "quiet_room"


def _annotation(
    ann_id: str,
    dimension: str,
    evidence_type: str,
    evidence_strength: str = "medium",
) -> EvidenceAnnotation:
    return EvidenceAnnotation(
        id=ann_id,
        chunk_id="CHUNK_001",
        information_need_id="IN_001",
        dimension=dimension,
        evidence_type=evidence_type,  # type: ignore[arg-type]
        evidence_scope="property",
        evidence_polarity="exists",
        evidence_strength=evidence_strength,  # type: ignore[arg-type]
        relevance="high",
        evidence_text="synthetic text for testing",
        rationale="synthetic rationale for testing",
    )


def _dataset_with(annotations: list[EvidenceAnnotation]) -> Dataset:
    return Dataset(
        entities=[], documents=[], chunks=[], information_needs=[], queries=[],
        relevance_labels=[], evidence_annotations=annotations,
    )


def test_covered_requires_evidence_type_and_high_or_medium_strength() -> None:
    ds = _dataset_with([_annotation("EVID_001", _IFEMA, "evidence", "high")])
    coverage = classify_evidence_coverage(ds)
    assert coverage[("IN_001", _IFEMA)] == "covered"


def test_low_strength_evidence_is_only_partially_covered() -> None:
    """A low-strength `evidence`-typed annotation is a real, on-topic
    signal — but not strong enough to call the dimension evidence-grade
    on its own (mirrors the real IN_005/shuttle_or_transfer gap)."""
    ds = _dataset_with([_annotation("EVID_001", _MEETING, "evidence", "low")])
    coverage = classify_evidence_coverage(ds)
    assert coverage[("IN_001", _MEETING)] == "partially_covered"


def test_inference_only_is_partially_covered() -> None:
    ds = _dataset_with([_annotation("EVID_001", _AIRPORT, "inference", "high")])
    coverage = classify_evidence_coverage(ds)
    assert coverage[("IN_001", _AIRPORT)] == "partially_covered"


def test_claim_and_noise_never_count_toward_coverage() -> None:
    """claim/noise annotations demonstrate nothing about the dimension
    by definition (see docs/methodology.md, "Evidence, claim,
    inference, noise") — a pair with only these stays not_covered."""
    ds = _dataset_with([
        _annotation("EVID_001", _QUIET, "claim", "high"),
        _annotation("EVID_002", _QUIET, "noise", "high"),
    ])
    coverage = classify_evidence_coverage(ds)
    assert coverage[("IN_001", _QUIET)] == "not_covered"


def test_pair_with_zero_annotations_is_not_covered() -> None:
    coverage = classify_evidence_coverage(_dataset_with([]))
    assert coverage[("IN_001", _QUIET)] == "not_covered"


def test_covered_wins_over_a_weaker_partial_signal_on_the_same_pair() -> None:
    ds = _dataset_with([
        _annotation("EVID_001", _IFEMA, "inference", "high"),
        _annotation("EVID_002", _IFEMA, "evidence", "high"),
    ])
    coverage = classify_evidence_coverage(ds)
    assert coverage[("IN_001", _IFEMA)] == "covered"


def test_covers_every_need_dimension_pair_in_dimensions_by_need() -> None:
    coverage = classify_evidence_coverage(_dataset_with([]))
    expected_keys = {(need_id, dim) for need_id, dims in DIMENSIONS_BY_NEED.items() for dim in dims}
    assert set(coverage) == expected_keys


def test_real_dataset_gaps_match_the_ground_truth_freeze_review_audit() -> None:
    """Locks in the exact classification the v0.3.2 Ground Truth Freeze
    Review found and froze — see docs/methodology.md, "Evidence
    Coverage classification" and "v0.3.1 -> v0.3.2". If this test ever
    fails, either the corpus changed (which the Freeze Review forbids
    without a documented, deliberate reason) or the classifier's
    thresholds changed — both are reasons to stop and re-review, not to
    just update the expected values.
    """
    dataset = load_dataset()
    coverage = classify_evidence_coverage(dataset)

    not_covered = {k for k, v in coverage.items() if v == "not_covered"}
    partially_covered = {k for k, v in coverage.items() if v == "partially_covered"}

    assert not_covered == {("IN_001", "quiet_room"), ("IN_004", "safety")}
    assert partially_covered == {
        ("IN_003", "privacy"),
        ("IN_004", "room_size"),
        ("IN_005", "shuttle_or_transfer"),
    }
    # Everything else observable in the real dataset is covered.
    covered = {k for k, v in coverage.items() if v == "covered"}
    assert len(covered) + len(not_covered) + len(partially_covered) == len(coverage)
    assert len(covered) == 11
