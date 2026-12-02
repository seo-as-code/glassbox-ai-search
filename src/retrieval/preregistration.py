"""Pre-registration Record: typed structure and validation (Controlled Retrieval Specification 20, appendix B; owner decision C-10).

No **evaluation run** may start until the Pre-registration Record is complete, valid, dated and tagged in Git. The record has two
stages: (1) the **design record**, written after the dataset is frozen and before implementation, and (2) the **execution
addendum**, written after implementation and before the first evaluation run; the addendum may not change a stage-1 item.

The record is a **typed structure**, not a set of free strings. This module only *validates*: it never creates, fills, infers or
defaults a value; the values belong to the owner's pre-registration. Validation **fails closed** on:

* a missing field, an unknown field, a wrong type;
* an unknown id (retriever, model, entity, need, query) or a hash that does not match;
* an empty collection where it is not allowed (only ``stage1.additional_configurations``, ``stage1.comparison_protocol.control_need_ids``
  and ``stage2.deviations_log`` may be empty).

Two functions: ``validate_structure`` needs only the record; ``validate_against_dataset`` additionally checks every id and hash
against the frozen dataset and recomputes the peer sets from the Ground Truth.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence

REGISTRY = ("LEX-1", "DEN-1", "HYB-1")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_IDENTITY = re.compile(r"^[a-z][a-z0-9_]*@\d+\.\d+\.\d+#[0-9a-f]{64}$")

NEED_CLASSES = ("standard", "control_low_discrimination")
VARIATION_TYPES = ("formal_question", "colloquial_situated", "keyword_telegraphic")
EVIDENCE_RECALL_VARIANTS = ("entity_level_overall", "entity_level_per_subject_affirmative", "product_level")
STRATA = ("conditional", "absent_only", "source_class", "essential", "product_level")

STAGE1_FIELDS = (
    "record_id", "date", "author", "owner_approval_reference", "dataset", "as_of", "queries", "retrievers", "models", "parameters",
    "environment", "k_set", "primary_k", "thresholds", "metrics", "undefined_case_treatment", "competitive_position", "peer_sets",
    "evidence_recall_variant", "c2_evidence_recall_variant", "need_class", "variation_type", "entity_ids", "tie_breaking",
    "seeds_repetitions", "comparison_protocol", "black_box_gap_link", "additional_configurations", "git_tag",
)

#: Required in every record.
STAGE2_FIELDS = (
    "libraries", "lockfile_hash", "unicodedata_version", "artifact_sha256", "configuration_hashes", "thread_count", "hardware",
    "env1_conformance", "verification_run_report", "deviations_log", "git_tag",
)
#: Required exactly when a dense retriever (DEN-1 / HYB-1) is registered: the real M5 evidence and the M7 attestation.
STAGE2_DENSE_FIELDS = ("m5_evidence", "m7_attestation")

#: The three kinds of hash, so that none is invented (owner decision C-11).
HASH_CATEGORIES = {
    "mandatory (required by the specification)": (
        "dataset hash (C-4)", "SHA-256 of every query string", "SHA-256 of every weight file of a dense retriever",
        "configuration hash of every retriever", "lockfile hash", "SHA-256 of the whole Run Record",
    ),
    "execution (the Run Record needs them to reconstruct a run)": (
        "pre-registration record hash", "embedding-matrix SHA-256 (DEN-1/HYB-1; an identifier of reproducibility, never a metric)",
    ),
    "optional (recorded only if they can be, without changing the methodology)": (
        "SHA-256 of tokenizer and configuration files of the model (stage 2 may add them to artifact_sha256)",
    ),
}


# -- small type predicates -------------------------------------------------------------------------------------------------------


def _is_str(v: object) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _is_int(v: object, lo: int | None = None, hi: int | None = None) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and (lo is None or v >= lo) and (hi is None or v <= hi)


def _is_number01(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0.0 <= v <= 1.0


def _is_date(v: object) -> bool:
    if not isinstance(v, str):
        return False
    try:
        datetime.date.fromisoformat(v[:10])
        return True
    except ValueError:
        return False


def _is_hex64(v: object) -> bool:
    return isinstance(v, str) and bool(_HEX64.match(v))


def _id_list(v: object, allow_empty: bool = False) -> bool:
    return (
        isinstance(v, list)
        and (allow_empty or bool(v))
        and all(_is_str(x) for x in v)
        and len(set(v)) == len(v)
    )


def _mapping(v: object, allow_empty: bool = False) -> bool:
    return isinstance(v, Mapping) and (allow_empty or bool(v))


# -- field checks: each returns an error message or None ---------------------------------------------------------------------------


def _check_queries(v: object) -> str | None:
    if not _mapping(v):
        return "must be a non-empty mapping query id -> SHA-256 of the query string"
    bad = [k for k, h in v.items() if not _is_str(k) or not _is_hex64(h)]  # type: ignore[union-attr]
    return f"values must be 64 lowercase hex SHA-256 digests (bad: {sorted(map(str, bad))})" if bad else None


def _check_retrievers(v: object) -> str | None:
    if not _id_list(v):
        return "must be a non-empty list of unique retriever ids"
    unknown = [r for r in v if r not in REGISTRY]  # type: ignore[union-attr]
    if unknown:
        return f"unknown retriever ids {unknown}: the registry is closed {list(REGISTRY)}"
    if "HYB-1" in v and not {"LEX-1", "DEN-1"} <= set(v):  # type: ignore[operator]
        return "HYB-1 fuses LEX-1 and DEN-1: both must be registered"
    return None


def _check_parameters(v: object) -> str | None:
    from retrieval import lex, rrf

    if not _mapping(v):
        return "must be a non-empty mapping retriever id -> explicit parameters"
    unknown = sorted(set(v) - set(REGISTRY))  # type: ignore[arg-type]
    if unknown:
        return f"unknown retriever ids {unknown}"
    expected = {
        "LEX-1": {"k1": lex.K1, "b": lex.B, "preprocessing": "PRE-1", "stopwords": "none", "stemming": "none"},
        "DEN-1": {"dtype": "float32", "batch_size": 1, "truncation": "none", "pooling": None, "query_prefix": None,
                  "passage_prefix": None, "max_input_tokens": None, "dimension": None},
        "HYB-1": {"rrf_constant": rrf.RRF_K},
    }
    for retriever, params in v.items():  # type: ignore[union-attr]
        if not _mapping(params):
            return f"{retriever}: parameters must be a non-empty mapping"
        for name, value in expected[retriever].items():
            if name not in params:
                return f"{retriever}.{name}: missing"
            if value is not None and params[name] != value:
                return f"{retriever}.{name}: must be {value!r}, got {params[name]!r}"
    return None


def _check_environment(v: object) -> str | None:
    if not isinstance(v, Mapping):
        return "must be a mapping"
    required = {"policy": "ENV-1", "dtype": "float32", "batch_size": 1, "gpu": "none", "ram_target_gb": 8}
    for name, value in required.items():
        if v.get(name) != value:
            return f"{name} must be {value!r} (ENV-1), got {v.get(name)!r}"
    if not _is_int(v.get("threads"), 1, 8):
        return "threads must be an integer between 1 and 8"
    network = v.get("network")
    if not (isinstance(network, Mapping) and network.get("declared") == "disabled" and isinstance(network.get("verified"), bool)):
        return "network must be {'declared': 'disabled', 'verified': <bool>}: a declaration is not a verification"
    return None


def _check_metrics(v: object) -> str | None:
    if not isinstance(v, Mapping):
        return "must be a mapping"
    if v.get("gain_primary") != "linear" or v.get("gain_sensitivity") != "exponential":
        return "gain_primary must be 'linear' and gain_sensitivity 'exponential'"
    strata = v.get("strata")
    if not (isinstance(strata, list) and strata and set(strata) <= set(STRATA) and len(set(strata)) == len(strata)):
        return f"strata must be a non-empty list of unique values from {list(STRATA)}"
    return None


def _check_competitive_position(v: object) -> str | None:
    if not isinstance(v, Mapping):
        return "must be a mapping"
    if v.get("form") != "PeerPct":
        return "form must be 'PeerPct'"
    if not _is_str(v.get("variant_aggregation")):
        return "variant_aggregation must be a non-empty string"
    if not _is_str(v.get("peer_set_rule")):
        return "peer_set_rule must be a non-empty string"
    pi = v.get("pi")
    if pi is not None and not _is_number01(pi):
        return "pi must be a number in [0, 1] or null (null only when no Black-Box Gap study uses it)"
    return None


def _check_peer_sets(v: object) -> str | None:
    if not (isinstance(v, Mapping) and set(v) == {"2", "3"}):
        return "must be a mapping with exactly the thresholds '2' and '3'"
    for t, per_need in v.items():
        if not _mapping(per_need):
            return f"threshold {t}: must be a non-empty mapping need id -> list of entity ids"
        for need_id, entities in per_need.items():  # type: ignore[union-attr]
            if not _is_str(need_id) or not _id_list(entities, allow_empty=True):
                return f"threshold {t}, need {need_id}: must be a list of unique entity ids (may be empty)"
    return None


def _check_need_class(v: object) -> str | None:
    if not _mapping(v):
        return "must be a non-empty mapping need id -> need class"
    bad = {k: c for k, c in v.items() if c not in NEED_CLASSES}  # type: ignore[union-attr]
    return f"values must be in {list(NEED_CLASSES)} (bad: {bad})" if bad else None


def _check_variation_type(v: object) -> str | None:
    if not _mapping(v):
        return "must be a non-empty mapping query id -> variation type"
    bad = {k: c for k, c in v.items() if c not in VARIATION_TYPES}  # type: ignore[union-attr]
    return f"values must be in {list(VARIATION_TYPES)} (bad: {bad})" if bad else None


def _check_seeds(v: object) -> str | None:
    if not (isinstance(v, Mapping) and v.get("seed") == 0 and v.get("primary_runs") == 2 and v.get("nondeterminism_repetitions") == 10):
        return "must be {'seed': 0, 'primary_runs': 2, 'nondeterminism_repetitions': 10} (specification 10, 17)"
    return None


def _check_comparison(v: object) -> str | None:
    if not isinstance(v, Mapping):
        return "must be a mapping"
    if v.get("paired") is not True or v.get("with_and_without_control") is not True:
        return "paired and with_and_without_control must both be true (specification 11.3)"
    if not _id_list(v.get("control_need_ids"), allow_empty=True):
        return "control_need_ids must be a list of unique need ids (may be empty when no control need exists)"
    return None


def _check_black_box(v: object) -> str | None:
    if not (isinstance(v, Mapping) and isinstance(v.get("used"), bool)):
        return "must be a mapping with a boolean 'used'"
    if v["used"]:
        if not _is_number01(v.get("c2_threshold")) or not _is_str(v.get("comparator")):
            return "when used: c2_threshold in [0, 1] and a non-empty comparator are required"
    return None


def _check_models(v: object) -> str | None:
    from retrieval.model_selection import DENSE_UNAVAILABLE_MESSAGE, VERIFIED_CANDIDATES

    if not isinstance(v, Mapping):
        return "must be a mapping"
    status = v.get("status")
    if status == "unavailable":
        return None if v.get("message") == DENSE_UNAVAILABLE_MESSAGE else "an unavailable decision must carry the exact message"
    if status == "not_used":
        return None
    if status != "m4_materialised":
        return "status must be 'm4_materialised', 'unavailable' or 'not_used' (M5 is evidenced only in stage 2)"
    candidate = next((c for c in VERIFIED_CANDIDATES if c.repo_id == v.get("repo_id")), None)
    if candidate is None:
        return f"unknown model id {v.get('repo_id')!r}: the pool is closed {[c.repo_id for c in VERIFIED_CANDIDATES]}"
    if v.get("revision") != candidate.revision:
        return f"revision does not match the verified revision of {candidate.repo_id}"
    tokens = v.get("longest_input_tokens")
    if not _is_int(tokens, 1, candidate.max_input_tokens):
        return f"longest_input_tokens must be an integer in 1..{candidate.max_input_tokens} (M4 satisfied)"
    if v.get("m5") != "NOT MATERIALIZED":
        return "m5 must be the literal 'NOT MATERIALIZED' in stage 1: it is evidenced by a real ENV-1 run in stage 2"
    return None


STAGE1_CHECKS: dict[str, Callable[[object], str | None]] = {
    "record_id": lambda v: None if _is_str(v) else "must be a non-empty string",
    "date": lambda v: None if _is_date(v) else "must be an ISO 8601 date",
    "as_of": lambda v: None if _is_date(v) else "must be an ISO 8601 date",
    "author": lambda v: None if _is_str(v) else "must be a non-empty string",
    "owner_approval_reference": lambda v: None if _is_str(v) else "must be a non-empty string",
    "dataset": lambda v: None if isinstance(v, str) and _IDENTITY.match(v) else "must be dataset_id@version#<64 hex> (C-4)",
    "queries": _check_queries,
    "retrievers": _check_retrievers,
    "models": _check_models,
    "parameters": _check_parameters,
    "environment": _check_environment,
    "k_set": lambda v: None if v == [1, 3, 5, 10, 20] else "must be [1, 3, 5, 10, 20]",
    "primary_k": lambda v: None if v == 10 and not isinstance(v, bool) else "must be 10",
    "thresholds": lambda v: None if v == [2, 3] else "must be [2, 3]",
    "metrics": _check_metrics,
    "undefined_case_treatment": lambda v: None if _is_str(v) else "must be a non-empty string (the version of section 13)",
    "competitive_position": _check_competitive_position,
    "peer_sets": _check_peer_sets,
    "evidence_recall_variant": lambda v: None if v in EVIDENCE_RECALL_VARIANTS[:2] else
        f"the primary variant must be entity-level: one of {list(EVIDENCE_RECALL_VARIANTS[:2])}",
    "c2_evidence_recall_variant": lambda v: None if v in EVIDENCE_RECALL_VARIANTS else f"must be one of {list(EVIDENCE_RECALL_VARIANTS)}",
    "need_class": _check_need_class,
    "variation_type": _check_variation_type,
    "entity_ids": lambda v: None if _id_list(v) else "must be a non-empty list of unique entity ids (the reported entities are pre-registered)",
    "tie_breaking": lambda v: None if v == "TIE-1" else "must be 'TIE-1'",
    "seeds_repetitions": _check_seeds,
    "comparison_protocol": _check_comparison,
    "black_box_gap_link": _check_black_box,
    "additional_configurations": lambda v: None if _id_list(v, allow_empty=True) else
        "must be a list of unique configuration ids (empty only if none exists): every executed configuration is identified",
    "git_tag": lambda v: None if _is_str(v) else "must be a non-empty string",
}


def _check_libraries(v: object) -> str | None:
    ok = isinstance(v, list) and v and all(isinstance(x, Mapping) and _is_str(x.get("name")) and _is_str(x.get("version")) for x in v)
    return None if ok else "must be a non-empty list of {name, version}"


def _check_hardware(v: object) -> str | None:
    ok = (
        isinstance(v, Mapping) and _is_str(v.get("cpu_model")) and _is_int(v.get("cpu_count"), 1)
        and (v.get("ram_total_bytes") == "not_available" or _is_int(v.get("ram_total_bytes"), 1))
    )
    return None if ok else "must be {cpu_model, cpu_count, ram_total_bytes (integer or 'not_available')}"


def _check_env1_conformance(v: object) -> str | None:
    if not isinstance(v, Mapping):
        return "must be a mapping"
    network = v.get("network")
    if not (isinstance(network, Mapping) and network.get("declared") == "disabled" and isinstance(network.get("verified"), bool)):
        return "network must distinguish declared ('disabled') from verified (bool): a declaration is not a measurement"
    if v.get("threads_fixed") is not True or v.get("gpu") != "none":
        return "threads_fixed must be true and gpu 'none'"
    return None


def _check_verification_report(v: object) -> str | None:
    ok = isinstance(v, Mapping) and v.get("synthetic_only") is True and v.get("test_vectors_passed") is True and _is_int(v.get("n_tests"), 1)
    return None if ok else "must be {synthetic_only: true, test_vectors_passed: true, n_tests: int > 0}"


STAGE2_CHECKS: dict[str, Callable[[object], str | None]] = {
    "libraries": _check_libraries,
    "lockfile_hash": lambda v: None if _is_hex64(v) else "must be a 64 lowercase hex SHA-256",
    "unicodedata_version": lambda v: None if _is_str(v) else "must be a non-empty string",
    "thread_count": lambda v: None if _is_int(v, 1, 8) else "must be an integer between 1 and 8",
    "hardware": _check_hardware,
    "env1_conformance": _check_env1_conformance,
    "verification_run_report": _check_verification_report,
    "deviations_log": lambda v: None if isinstance(v, list) else "must be a list (empty before execution)",
    "git_tag": lambda v: None if _is_str(v) else "must be a non-empty string",
}


def validate_structure(record: object) -> list[str]:
    """Every structural problem of the record (empty list = structurally valid). Fails closed: a missing, unknown or mistyped
    field, an unknown id, a wrong hash or a forbidden empty collection is a problem."""
    from retrieval.model_selection import M7Attestation, VERIFIED_CANDIDATES

    problems: list[str] = []
    if not isinstance(record, Mapping):
        return ["record: must be a mapping with the sections stage1 and stage2"]
    for extra in sorted(set(record) - {"stage1", "stage2"}):
        problems.append(f"{extra}: unknown section")
    s1, s2 = record.get("stage1"), record.get("stage2")
    for name, section in (("stage1", s1), ("stage2", s2)):
        if not isinstance(section, Mapping):
            problems.append(f"{name}: section absent or not a mapping")
    if not isinstance(s1, Mapping) or not isinstance(s2, Mapping):
        return problems

    for name in STAGE1_FIELDS:
        if name not in s1:
            problems.append(f"stage1.{name}: missing")
        elif (message := STAGE1_CHECKS[name](s1[name])) is not None:
            problems.append(f"stage1.{name}: {message}")
    for extra in sorted(set(s1) - set(STAGE1_FIELDS)):
        problems.append(f"stage1.{extra}: unknown field")

    retrievers = s1.get("retrievers") if _id_list(s1.get("retrievers")) else []
    dense_registered = bool({"DEN-1", "HYB-1"} & set(retrievers))
    models = s1.get("models") if isinstance(s1.get("models"), Mapping) else {}
    if dense_registered and models.get("status") != "m4_materialised":
        problems.append("stage1.models: DEN-1/HYB-1 are registered but the model decision is not 'm4_materialised'")
    if not dense_registered and models.get("status") == "m4_materialised":
        problems.append("stage1.models: a model is selected but no dense retriever is registered")
    competitive = s1.get("competitive_position")
    black_box = s1.get("black_box_gap_link")
    if isinstance(competitive, Mapping) and competitive.get("pi") is None and isinstance(black_box, Mapping) and black_box.get("used") is True:
        problems.append("stage1.competitive_position.pi: a Black-Box Gap study is declared, so pi must be pre-registered")

    for name in STAGE2_FIELDS:
        if name == "artifact_sha256" or name == "configuration_hashes":
            continue
        if name not in s2:
            problems.append(f"stage2.{name}: missing")
        elif (message := STAGE2_CHECKS[name](s2[name])) is not None:
            problems.append(f"stage2.{name}: {message}")
    allowed = set(STAGE2_FIELDS) | (set(STAGE2_DENSE_FIELDS) if dense_registered else set())
    for extra in sorted(set(s2) - allowed):
        problems.append(f"stage2.{extra}: unknown field" + (" (only a dense retriever needs it)" if extra in STAGE2_DENSE_FIELDS else ""))

    hashes = s2.get("configuration_hashes")
    if not _mapping(hashes) or any(not _is_hex64(h) for h in hashes.values()):  # type: ignore[union-attr]
        problems.append("stage2.configuration_hashes: must be a non-empty mapping retriever id -> 64 hex SHA-256")
    elif retrievers and set(hashes) != set(retrievers):  # type: ignore[arg-type]
        problems.append("stage2.configuration_hashes: keys must be exactly the registered retrievers")

    artifacts = s2.get("artifact_sha256")
    if not isinstance(artifacts, Mapping) or any(not _is_str(k) or not _is_hex64(h) for k, h in artifacts.items()) or (dense_registered and not artifacts):
        problems.append("stage2.artifact_sha256: must be a mapping file name -> 64 hex SHA-256, non-empty when a dense retriever is registered")
    elif dense_registered and models.get("status") == "m4_materialised":
        candidate = next((c for c in VERIFIED_CANDIDATES if c.repo_id == models.get("repo_id")), None)
        if candidate is not None and artifacts.get(candidate.weight_file) != candidate.weight_sha256:
            problems.append(f"stage2.artifact_sha256: the SHA-256 of {candidate.weight_file} must equal the verified weight hash")

    if isinstance(s2.get("thread_count"), int) and isinstance(s1.get("environment"), Mapping) and s1["environment"].get("threads") != s2["thread_count"]:
        problems.append("stage2.thread_count: must equal stage1.environment.threads")

    if dense_registered:
        evidence = s2.get("m5_evidence")
        if not (isinstance(evidence, Mapping) and evidence.get("within_budget") is True and evidence.get("repo_id") == models.get("repo_id")
                and evidence.get("threads") == s2.get("thread_count") and evidence.get("dtype") == "float32"
                and evidence.get("batch_size") == 1 and evidence.get("cpu_only") is True and _is_int(evidence.get("peak_rss_bytes"), 1)):
            problems.append("stage2.m5_evidence: real ENV-1 evidence is required (within_budget true, measured peak_rss_bytes, the registered threads, float32, batch 1, CPU)")
        attestation = s2.get("m7_attestation")
        try:
            if not isinstance(attestation, Mapping) or attestation.get("result") is not True:
                raise ValueError("result must be true")
            M7Attestation(attestation["attested_by"], attestation["attested_at"], tuple(attestation["artifacts"]), attestation["result"])
        except (KeyError, TypeError, ValueError) as exc:
            problems.append(f"stage2.m7_attestation: must be {{attested_by, attested_at, artifacts, result: true}} ({exc})")
    return problems


def missing_fields(record: object) -> list[str]:
    """Alias of ``validate_structure`` (kept for callers that ask what is missing)."""
    return validate_structure(record)


def validate_against_dataset(record: Mapping, dataset: object) -> list[str]:
    """Check every id and hash of the record against the frozen dataset, and recompute the peer sets from the Ground Truth.

    Fails closed on an unknown or missing query / need / entity id, a query hash that does not equal the SHA-256 of the query
    string, a ``need_class`` or ``variation_type`` that does not cover exactly the dataset's needs / queries, an entity outside
    the subjects, control needs inconsistent with ``need_class``, and a peer set that differs from the one the Ground Truth gives."""
    from data.derivation import DerivedRelevance
    from retrieval.position import peer_set

    s1 = record["stage1"]
    problems: list[str] = []
    needs = {n.id for n in dataset.information_needs}  # type: ignore[attr-defined]
    queries = {q.id: q for q in dataset.queries}  # type: ignore[attr-defined]
    subjects = {e.id for e in dataset.entities if e.role == "subject"}  # type: ignore[attr-defined]

    registered = s1["queries"]
    if set(registered) != set(queries):
        problems.append(f"stage1.queries: ids must be exactly the dataset's queries (unknown {sorted(set(registered) - set(queries))}, missing {sorted(set(queries) - set(registered))})")
    for qid, digest in registered.items():
        if qid in queries and digest != hashlib.sha256(queries[qid].text.encode("utf-8")).hexdigest():
            problems.append(f"stage1.queries.{qid}: the hash is not the SHA-256 of the query string")
    if set(s1["need_class"]) != needs:
        problems.append("stage1.need_class: keys must be exactly the dataset's information needs")
    if set(s1["variation_type"]) != set(queries):
        problems.append("stage1.variation_type: keys must be exactly the dataset's queries")
    unknown_entities = sorted(set(s1["entity_ids"]) - subjects)
    if unknown_entities:
        problems.append(f"stage1.entity_ids: not subject entities of the dataset: {unknown_entities}")
    controls = sorted(n for n, c in s1["need_class"].items() if c == "control_low_discrimination")
    if sorted(s1["comparison_protocol"]["control_need_ids"]) != controls:
        problems.append("stage1.comparison_protocol.control_need_ids: must equal the needs classed control_low_discrimination")
    if set(s1["peer_sets"]["2"]) != needs or set(s1["peer_sets"]["3"]) != needs:
        problems.append("stage1.peer_sets: must cover exactly the dataset's needs at both thresholds")
    else:
        derived = DerivedRelevance(dataset)  # type: ignore[arg-type]
        for t in (2, 3):
            for need_id in sorted(needs):
                expected = peer_set(derived, dataset.entities, need_id, t)  # type: ignore[attr-defined]
                if list(s1["peer_sets"][str(t)][need_id]) != expected:
                    problems.append(f"stage1.peer_sets[{t}][{need_id}]: differs from the peer set of the frozen Ground Truth {expected}")
    return problems


def record_hash(record: Mapping) -> str:
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class PreregistrationIncomplete(ValueError):
    """An evaluation run was requested without a complete and valid Pre-registration Record."""


def require_complete(record: Mapping | None) -> str:
    """Return the record hash, or raise ``PreregistrationIncomplete`` listing every structural problem."""
    if not record:
        raise PreregistrationIncomplete("no Pre-registration Record: an evaluation run cannot start (specification 20)")
    problems = validate_structure(record)
    if problems:
        raise PreregistrationIncomplete("Pre-registration Record is incomplete or invalid: " + "; ".join(problems))
    return record_hash(record)


def require_consistent_with_dataset(record: Mapping, dataset: object) -> None:
    problems = validate_against_dataset(record, dataset)
    if problems:
        raise PreregistrationIncomplete("Pre-registration Record does not match the frozen dataset: " + "; ".join(problems))


def reporting_entities(record: Mapping) -> list[str]:
    """The entities the evaluation reports: the pre-registered ``entity_ids`` (C-13), in the order registered."""
    return list(record["stage1"]["entity_ids"])


class PreregistrationMismatch(ValueError):
    """The requested run does not match what was pre-registered (retriever, configuration, K, thresholds, environment)."""


def check_run_matches(
    record: Mapping,
    *,
    retrievers: Collection[str],
    configuration_hashes: Mapping[str, str],
    lockfile_hash: str,
    threads: int,
    k_set: Sequence[int],
    primary_k: int,
    thresholds: Sequence[int],
    tie_breaking: str,
) -> None:
    """Fail closed: the run must be exactly the pre-registered one. Compares the requested retrievers with
    ``stage1.retrievers`` (a list of ids), each computed Configuration Manifest hash with ``stage2.configuration_hashes``
    (a mapping id -> hash), and the lockfile hash, thread count, ``K`` set, primary ``K``, thresholds and tie-breaking rule
    with the record. Any difference is refused; nothing is substituted or defaulted."""
    stage1, stage2 = record.get("stage1", {}), record.get("stage2", {})
    registered = stage1.get("retrievers")
    if isinstance(registered, str) or not isinstance(registered, (list, tuple, set, frozenset)):
        raise PreregistrationMismatch("stage1.retrievers must be a list of retriever ids")
    problems: list[str] = []
    for retriever in sorted(retrievers):
        if retriever not in registered:
            problems.append(f"retriever {retriever} is not pre-registered")
    hashes = stage2.get("configuration_hashes")
    if not isinstance(hashes, Mapping):
        raise PreregistrationMismatch("stage2.configuration_hashes must map each retriever id to its configuration hash")
    for retriever, digest in sorted(configuration_hashes.items()):
        if hashes.get(retriever) != digest:
            problems.append(f"configuration hash of {retriever} differs from the pre-registered one")
    if stage2.get("lockfile_hash") != lockfile_hash:
        problems.append("lockfile hash differs from the pre-registered one")
    if stage2.get("thread_count") != threads:
        problems.append("thread count differs from the pre-registered one")
    if list(stage1.get("k_set") or []) != list(k_set) or stage1.get("primary_k") != primary_k:
        problems.append("K set / primary K differ from the pre-registered ones")
    if list(stage1.get("thresholds") or []) != list(thresholds):
        problems.append("thresholds differ from the pre-registered ones")
    if stage1.get("tie_breaking") != tie_breaking:
        problems.append("tie-breaking rule differs from the pre-registered one")
    if problems:
        raise PreregistrationMismatch("; ".join(problems))
