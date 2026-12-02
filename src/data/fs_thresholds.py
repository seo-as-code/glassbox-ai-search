"""The acceptance thresholds of the Financial Services specification, section 27, **locked**.

Specification 27.0: "These thresholds are fixed now (revision 2, 2026-10-03), before any data is
built or annotated. They are copied unchanged into the manifest (``acceptance_thresholds``) ...
They cannot be modified to accommodate observed results. A failed criterion is resolved by a
documented revision of the *data or the protocol*, never by relaxing the threshold." H-15 requires
the manifest copy to be identical to this one.

This module is the single place the numbers live in code. Nothing here is tuned: every value is
copied from section 27 (hard criteria 27.1, experimental criteria 27.2), 18.6 (external limits),
11.3 (chunk size), 18.7 (excerpt cap), 16 (capture window) and 19 / D-23 (review scope). A value that
the specification states as a count, a share or a coefficient is a number here; qualitative
requirements stay in ``fs_rules``.
"""
from __future__ import annotations

import hashlib
import json
from types import MappingProxyType

#: Identifier of the lock, recorded in the manifest with the thresholds.
THRESHOLDS_LOCK_ID = "fs-v0.4.0-thresholds-lock-1"

_THRESHOLDS: dict[str, int | float] = {
    # --- hard criteria (27.1) and the rules they cite
    "queries_per_need": 3,  # H-1
    "subject_entities": 10,  # H-2
    "capture_window_days": 30,  # H-5, 16
    "max_excerpt_words": 800,  # H-11, 18.7
    "max_chunk_words": 350,  # H-13, 11.3 rule 6 (D-5)
    "target_chunk_words_min": 60,  # 11.3 rule 6: target 60-250 words (lint, not a gate)
    "target_chunk_words_max": 250,
    "min_chunks_per_document": 2,  # 27.0.1: replaces the v0.3.2 minimum of 3
    "external_max_document_share": 0.20,  # H-10, 18.6: 5 * E_docs <= N_docs
    "external_max_chunk_share": 0.20,  # H-10, 18.6: 5 * E_chunks <= N_chunks
    "external_max_documents_per_publisher": 3,  # H-10
    "external_min_publishers": 4,  # H-10
    "external_max_publishers": 6,  # H-10
    "min_grade_requiring_raw_verification": 2,  # H-9
    # --- review and annotation protocol (19, D-23, 27.2 Q-Annotation consistency)
    "review_share_conditional": 1.0,
    "review_share_evidence_type": 1.0,
    "review_share_other_random": 0.25,
    "double_annotation_share_of_reviewed": 0.20,
    "double_annotation_share_of_judged_pairs": 0.20,
    "min_cohen_kappa": 0.70,
    "min_weighted_kappa": 0.70,
    # --- experimental criteria (27.2): judged separately, never merged into one number
    "q_coverage_min_relevant_chunks_per_need": 20,
    "q_coverage_min_subjects_with_support_ge_1": 5,
    "q_coverage_min_subjects_with_support_ge_2": 3,
    "q_coverage_min_subjects_with_support_eq_1": 2,
    "q_coverage_min_nontrivial_subjects_ge_2": 2,
    "q_coverage_min_need_dimension_pairs_covered_share": 0.60,
    "q_spread_min_distinct_support_values": 3,
    "q_spread_min_range": 2,
    "q_entity_min_needs_with_support": 3,
    "q_entity_min_captured_documents": 4,
    "q_entity_min_distinct_document_types": 4,
    "q_need_min_subjects": 6,
    "q_need_min_source_classes": 2,
    "q_dominance_max_document_share_of_relevant_set": 0.15,
    "q_dominance_max_entity_share_of_attributable_chunks": 0.25,
    "q_dominance_max_source_class_share_of_relevant_set": 0.60,
    "q_dominance_max_external_share_of_relevant_set": 0.30,
    "q_dominance_max_external_share_of_relevant_set_IN_102": 0.50,
    "q_cases_min_positives_per_need": 20,
    "q_cases_min_hard_negatives_per_need": 40,
    "q_cases_min_subjects_with_support_eq_0": 2,
    "q_discrimination_min_subjects_with_support_eq_3": 2,
    "q_discrimination_max_pairwise_jaccard_of_relevant_sets": 0.35,
    "q_discrimination_max_within_need_token_jaccard": 0.6,
    "q_evidence_context_independence_sample_share": 0.10,
    "q_evidence_min_unchanged_share": 0.95,
    "q_temporal_min_recapture_share": 0.10,
}

#: Read-only view: a threshold cannot be edited at run time.
LOCKED_ACCEPTANCE_THRESHOLDS = MappingProxyType(_THRESHOLDS)


def thresholds_sha256() -> str:
    """SHA-256 of the canonical JSON of the locked thresholds (recorded with the lock)."""
    canonical = json.dumps(dict(_THRESHOLDS), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
