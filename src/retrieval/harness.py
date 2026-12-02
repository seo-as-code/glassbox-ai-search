"""Harness: ranking of every query, the separate evaluator, and the guarded evaluation run.

Two kinds of run exist (Controlled Retrieval Specification 19.1):

* a **verification run** uses synthetic corpora, synthetic vectors and unit cases, produces no metric on any real dataset,
  and needs no pre-registration. Its building blocks are ``rank_queries`` and ``evaluate_ranking``, which accept any
  in-memory ``Dataset``; nothing here limits them to synthetic data, so the *caller* is responsible for using synthetic
  data and the tests do;
* an **evaluation run** (``run_evaluation``) produces experimental results on a frozen dataset. It **cannot start** until
  (1) the Pre-registration Record is complete, (2) the dataset is frozen and eligible (C-1 to C-4) and (3) the record
  names exactly that dataset identity. ``run_evaluation`` enforces this and refuses otherwise. **No evaluation run has
  been executed.**

Metrics are computed by ``evaluate_ranking`` from the stored rankings and the frozen Ground Truth only (``DerivedRelevance``);
nothing else about a retriever is read. Every value is a value of our controlled ranking: never of an Answer Engine.
"""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from pathlib import Path

from data.derivation import DerivedRelevance
from data.loader import Dataset
from data.models import CaptureAttempt
from retrieval import dense, evidence, lex, metrics, position, rrf
from retrieval.corpus import Eligibility, check_corpus_eligibility, corpus_texts
from retrieval.environment import check_threads, snapshot, utc_now
from retrieval.model_selection import ModelDecision
from retrieval.neutrality import check_query_strings
from retrieval.preregistration import check_run_matches, require_complete, require_consistent_with_dataset
from retrieval.runindex import append_event, register_start
from retrieval.ranking import Ranking
from retrieval.runrecord import (
    TIE_BREAKING_ID,
    RunRecord,
    compare_runs,
    configuration_hash,
    den1_manifest,
    hyb1_manifest,
    input_entry,
    instrument_section,
    lex1_manifest,
    output_entry,
    write_run_record,
)
from retrieval.undefined import Metric, Undefined


class EvaluationNotAllowed(RuntimeError):
    """An evaluation run was requested before its preconditions hold (specification 19.1, 20)."""


class ConfigurationNotRegistered(ValueError):
    """A cut-off or threshold outside the registered set was requested: a new experimental configuration (8.1)."""


def serialise(value: object) -> object:
    """JSON-able form of a metric: an ``Undefined`` becomes ``{"undefined": reason}``, never a number."""
    if isinstance(value, Undefined):
        return {"undefined": value.reason}
    return value


# -- ranking ---------------------------------------------------------------------------------------


def rank_queries(
    dataset: Dataset, dataset_hash: str, retriever: str, dense_index: dense.DenseIndex | None = None
) -> tuple[dict[str, Ranking], dict[str, int]]:
    """``{query_id: L(q, retriever)}`` over **all** chunks, and, for LEX-1, ``{query_id: n chunks with score > 0}``.

    The string passed to a retriever is exactly ``Query.text`` (``Query.context`` is never added; no expansion, no
    rewriting; the dense side adds only the model's own prefix)."""
    texts = corpus_texts(dataset)
    rankings: dict[str, Ranking] = {}
    positives: dict[str, int] = {}
    if retriever == lex.RETRIEVER_ID:
        index = lex.LexIndex(texts)
        for q in dataset.queries:
            rankings[q.id], positives[q.id] = index.rank(q.text, dataset_hash)
    elif retriever == dense.RETRIEVER_ID:
        if dense_index is None:
            raise ValueError("DEN-1 needs a DenseIndex")
        for q in dataset.queries:
            rankings[q.id] = dense_index.rank(q.text, dataset_hash)
    elif retriever == rrf.RETRIEVER_ID:
        if dense_index is None:
            raise ValueError("HYB-1 fuses DEN-1 and needs a DenseIndex")
        index = lex.LexIndex(texts)
        for q in dataset.queries:
            lex_ranking, positives[q.id] = index.rank(q.text, dataset_hash)
            rankings[q.id] = rrf.fuse(lex_ranking, dense_index.rank(q.text, dataset_hash), dataset_hash)
    else:
        raise ValueError(f"unknown retriever {retriever!r}: the registry is closed (LEX-1, DEN-1, HYB-1)")
    return rankings, positives


# -- evaluator ---------------------------------------------------------------------------------------


def evaluate_ranking(
    dataset: Dataset,
    derived: DerivedRelevance,
    ranking: Ranking,
    need_id: str,
    ks: Sequence[int] = metrics.REPORTED_K,
    thresholds: Sequence[int] = metrics.THRESHOLDS,
    capture_attempts: Iterable[CaptureAttempt] | None = None,
    slot_needs: Mapping[str, Collection[str]] | None = None,
    entity_ids: Sequence[str] | None = None,
) -> dict:
    """All metrics of one ranked list for one need. Every ``K`` must satisfy ``1 <= K <= N`` (U11), otherwise the call
    is refused; an undefined value is reported as ``{"undefined": reason}``.

    The primary threshold is ``t = 2`` and ``t = 3`` is reported alongside; the primary ``K`` is 10 (specification 11).
    Fail closed: ``ks`` and ``thresholds`` must be subsets of the registered values (``metrics.REPORTED_K``,
    ``metrics.THRESHOLDS``: no other cut-off or threshold is registered); the ranking must cover **exactly** the corpus
    (depth ``N``); ``capture_attempts`` defaults to the dataset's own CaptureAttempt records, never to "none" (a failed capture
    must not silently become an absent entity); a failed capture needs ``slot_needs``, otherwise the call is refused."""
    unregistered_k = sorted(set(ks) - set(metrics.REPORTED_K))
    unregistered_t = sorted(set(thresholds) - set(metrics.THRESHOLDS))
    if unregistered_k or unregistered_t:
        raise ConfigurationNotRegistered(
            f"K {unregistered_k} / thresholds {unregistered_t} are not registered (K in {metrics.REPORTED_K}, "
            f"t in {metrics.THRESHOLDS}); another value is a new experimental configuration (specification 8.1)"
        )
    if set(ranking.order) != set(derived.chunk_ids):
        raise ValueError("the ranking must cover exactly the chunks of the corpus (depth N, specification 9)")
    unknown_entities = sorted(set(entity_ids or ()) - {e.id for e in dataset.entities})
    if unknown_entities:
        raise ValueError(f"unknown entity ids {unknown_entities}")
    for k in ks:
        metrics.check_k(k, ranking.n)
    attempts = list(dataset.capture_attempts if capture_attempts is None else capture_attempts)
    grades = {cid: derived.chunk_grade(cid, need_id) for cid in derived.chunk_ids}
    subjects = [e for e in dataset.entities if e.role == "subject"]
    wanted = list(entity_ids) if entity_ids is not None else [e.id for e in subjects]
    has_labels = evidence.dataset_has_product_labels(derived, [n.id for n in dataset.information_needs])
    result: dict = {
        "need_id": need_id,
        "n_chunks": ranking.n,
        "ndcg": {
            "linear": {k: serialise(metrics.ndcg_at_k(ranking, grades, k, metrics.gain_linear)) for k in ks},
            "exponential": {k: serialise(metrics.ndcg_at_k(ranking, grades, k, metrics.gain_exponential)) for k in ks},
        },
        "tie_straddles_k": {k: ranking.tie_straddles(k) for k in ks},
        "by_threshold": {},
    }
    for t in thresholds:
        relevant = derived.relevant_chunks(need_id, t)
        cells = evidence.build_entity_cells(derived, need_id, t)
        section: dict = {
            "n_relevant": len(relevant),
            "n_cells": len(cells),
            "stale_only_cells": [list(key) for key in evidence.stale_only_cells(derived, need_id, t)],  # U10, reason stale_only
            "mrr": serialise(metrics.reciprocal_rank(ranking, relevant)),
            "hit_rate": {k: serialise(metrics.hit_rate_at_k(ranking, relevant, k)) for k in ks},
            "precision": {k: serialise(metrics.precision_at_k(ranking, relevant, k)) for k in ks},
            "recall": {k: serialise(metrics.recall_at_k(ranking, relevant, k)) for k in ks},
            "recall_ceiling": {k: serialise(metrics.recall_ceiling(len(relevant), k)) for k in ks},
            "evidence_recall": {k: serialise(evidence.evidence_recall(cells, ranking, k)) for k in ks},
            "strata": {
                "conditional": {k: serialise(evidence.conditional_stratum(cells, ranking, k)) for k in ks},
                "absent_only": {k: serialise(evidence.absent_only_stratum(cells, ranking, k)) for k in ks},
                "source_class": {
                    sc: {k: serialise(evidence.source_class_stratum(cells, ranking, k, sc)) for k in ks}
                    for sc in sorted({c for cell in cells.values() for c in cell.chunks_by_class})
                },
                "product_level": {
                    k: serialise(evidence.product_level_recall(derived, need_id, t, ranking, k, has_labels)) for k in ks
                },
            },
            "entities": {},
        }
        for entity_id in wanted:
            er = {k: evidence.entity_evidence_recall(derived, need_id, entity_id, t, ranking, k, attempts, slot_needs) for k in ks}
            pp = position.peer_position(derived, dataset.entities, ranking, need_id, entity_id, t, attempts, slot_needs)
            section["entities"][entity_id] = {
                "er_aff": {k: serialise(v.value) for k, v in er.items()},
                "flags": sorted({f for v in er.values() for f in v.flags}),
                "peer_pct": serialise(pp.value),
                "n_peers": pp.n_peers,
                "n_qualifying_chunks": pp.n_qualifying_chunks,
                "position": pp.position,
                "peer_rank": pp.peer_rank,
            }
        result["by_threshold"][t] = section
    return result


def ranking_from_output(retriever_id: str, entry: Mapping) -> Ranking:
    """Rebuild a ranking from its Run Record entry (the evaluator reads stored rankings only)."""
    order = tuple(entry["ranked_chunk_ids"])
    return Ranking(retriever_id, order, dict(zip(order, entry["scores"])))


# -- guarded evaluation run ----------------------------------------------------------------------------


def require_evaluation_conditions(dataset_dir: Path, preregistration: Mapping | None) -> tuple[Eligibility, str]:
    """The preconditions of an evaluation run: a complete, typed and valid pre-registration; a frozen eligible dataset; the record
    naming exactly this dataset identity; and every id and hash of the record (queries, needs, entities, peer sets) matching the
    frozen dataset. Raises ``EvaluationNotAllowed`` otherwise."""
    try:
        record_digest = require_complete(preregistration)
    except ValueError as exc:
        raise EvaluationNotAllowed(str(exc)) from exc
    try:
        eligibility = check_corpus_eligibility(dataset_dir)
    except ValueError as exc:
        raise EvaluationNotAllowed(f"the corpus is not eligible: {exc}") from exc
    declared = (preregistration or {}).get("stage1", {}).get("dataset")
    if declared != eligibility.identity:
        raise EvaluationNotAllowed(
            f"the Pre-registration Record names dataset {declared!r}, but the corpus is {eligibility.identity!r}"
        )
    try:
        require_consistent_with_dataset(preregistration, eligibility.dataset)  # type: ignore[arg-type]
    except ValueError as exc:
        raise EvaluationNotAllowed(str(exc)) from exc
    return eligibility, record_digest


DENSE_TOKENIZER_NOTE = "model's own tokenizer at the pinned revision"


def retriever_manifests(retrievers: Collection[str], model_decision: ModelDecision | None) -> dict[str, dict]:
    """The Configuration Manifest of each requested retriever (and of the retrievers HYB-1 fuses). The same function
    produces the manifests whose hashes the execution addendum pre-registers, so the two cannot drift apart."""
    wanted = set(retrievers)
    if rrf.RETRIEVER_ID in wanted:
        wanted |= {lex.RETRIEVER_ID, dense.RETRIEVER_ID}
    manifests: dict[str, dict] = {}
    if lex.RETRIEVER_ID in wanted:
        manifests[lex.RETRIEVER_ID] = lex1_manifest()
    if dense.RETRIEVER_ID in wanted:
        if model_decision is None or model_decision.selected is None:
            raise EvaluationNotAllowed("DEN-1 has no materialised model decision")
        manifests[dense.RETRIEVER_ID] = den1_manifest(
            dense.DenseConfig.from_candidate(model_decision.selected),
            DENSE_TOKENIZER_NOTE,
            {model_decision.selected.weight_file: model_decision.selected.weight_sha256},
        )
    if rrf.RETRIEVER_ID in wanted:
        manifests[rrf.RETRIEVER_ID] = hyb1_manifest()
    return manifests


def run_evaluation(
    *,
    dataset_dir: Path,
    preregistration: Mapping | None,
    run_id: str,
    output_root: Path,
    retrievers: Sequence[str],
    threads: int,
    lockfile_hash: str,
    model_decision: ModelDecision | None = None,
    encoder_factory: Callable[[], dense.Encoder] | None = None,
) -> Path:
    """Execute a pre-registered evaluation run and write its write-once Run Record. **Fails closed**: it refuses to start
    unless every precondition holds, in this order:

    1. a complete Pre-registration Record (both stages);
    2. a frozen, eligible corpus (C-1 to C-4);
    3. the record names exactly this dataset identity;
    4. every requested retriever belongs to the closed registry **and** is pre-registered;
    5. DEN-1 / HYB-1 have a **materialised** model decision (M4 evaluated on the frozen corpus) and an encoder; HYB-1 also needs
       LEX-1 and DEN-1 pre-registered;
    6. the computed Configuration Manifest hashes, the lockfile hash, the thread count, ``K`` set, primary ``K``, thresholds and
       tie-breaking rule equal the pre-registered ones;
    7. every retriever input passes the entity-neutrality gate.

    No parameter, model, ``K``, threshold or retriever can be passed that is not the pre-registered one, and no result of an
    earlier run is an input. Every primary run is executed **twice** in the same environment; a difference invalidates it."""
    eligibility, record_digest = require_evaluation_conditions(dataset_dir, preregistration)
    check_threads(threads)
    dataset = eligibility.dataset
    registry = {lex.RETRIEVER_ID, dense.RETRIEVER_ID, rrf.RETRIEVER_ID}
    for retriever in retrievers:
        if retriever not in registry:
            raise EvaluationNotAllowed(f"unknown retriever {retriever!r}: the registry is closed")
    if not retrievers:
        raise EvaluationNotAllowed("no retriever requested")
    needs_dense = {dense.RETRIEVER_ID, rrf.RETRIEVER_ID} & set(retrievers)
    if needs_dense and (model_decision is None or not model_decision.hybrid_available or encoder_factory is None):
        raise EvaluationNotAllowed(
            "DEN-1/HYB-1 need a materialised model decision and an encoder; "
            + (model_decision.message if model_decision and model_decision.message else "")
        )
    if min(metrics.REPORTED_K) < 1 or max(metrics.REPORTED_K) > len(dataset.chunks):
        raise EvaluationNotAllowed(f"invalid_k: reported K {metrics.REPORTED_K} does not fit N={len(dataset.chunks)}")
    manifests = retriever_manifests(retrievers, model_decision)
    try:
        check_run_matches(
            preregistration or {},
            retrievers=set(retrievers) | ({lex.RETRIEVER_ID, dense.RETRIEVER_ID} if rrf.RETRIEVER_ID in retrievers else set()),
            configuration_hashes={r: configuration_hash(m) for r, m in manifests.items()},
            lockfile_hash=lockfile_hash,
            threads=threads,
            k_set=metrics.REPORTED_K,
            primary_k=metrics.PRIMARY_K,
            thresholds=metrics.THRESHOLDS,
            tie_breaking=TIE_BREAKING_ID,
        )
    except ValueError as exc:
        raise EvaluationNotAllowed(f"the run does not match its pre-registration: {exc}") from exc

    if needs_dense:
        # the registered model is the materialised one (identity, revision, M4 token length): nothing is substituted
        registered_model = (preregistration or {}).get("stage1", {}).get("models", {})
        selected = model_decision.selected  # type: ignore[union-attr]
        if (registered_model.get("repo_id") != selected.repo_id or registered_model.get("revision") != selected.revision  # type: ignore[union-attr]
                or registered_model.get("longest_input_tokens") != model_decision.longest_input_tokens.get(selected.repo_id)):  # type: ignore[union-attr]
            raise EvaluationNotAllowed("the model decision differs from the pre-registered model (identity, revision or M4 token length)")

    # run-time neutrality gate: the exact string passed to each retriever, prefixes included
    config = dense.DenseConfig.from_candidate(model_decision.selected) if needs_dense and model_decision and model_decision.selected else None
    strings: dict[str, list[str]] = {}
    for q in dataset.queries:
        strings[f"{q.id}/LEX-1"] = [q.text]
        if config is not None:
            strings[f"{q.id}/DEN-1"] = [dense.query_input(config, q.text)]
    check_query_strings(dataset, strings)

    # C-13: the run is recorded in the append-only index BEFORE any ranking exists, so it can never be hidden by omission
    stage1_record = (preregistration or {}).get("stage1", {})
    register_start(output_root, run_id, {
        "dataset_identity": eligibility.identity, "preregistration_id": stage1_record.get("record_id"),
        "preregistration_hash": record_digest, "retrievers": list(retrievers), "timestamp_utc": utc_now(),
        "additional_configurations": list(stage1_record.get("additional_configurations", [])),
    })

    # every primary run is executed twice in the same environment (specification 17)
    environment = snapshot(threads)
    passes: list[tuple[dict[str, list], str | None]] = []
    for _ in range(2):
        dense_index = None
        if config is not None and encoder_factory is not None:
            encoder = encoder_factory()
            # the only encoder that verifies the pre-registered SHA-256 of every artefact and runs under ENV-1 is the reference
            # encoder; a stand-in or another model cannot be passed off as the pre-registered one
            if not isinstance(encoder, dense.TransformersEncoder) or encoder.config != config:
                append_event(output_root, "invalid", {"run_id": run_id, "reason": "encoder is not the pre-registered one", "timestamp_utc": utc_now()})
                raise EvaluationNotAllowed(
                    "the encoder is not the pre-registered one: an evaluation run needs a TransformersEncoder built from "
                    "exactly the materialised model configuration"
                )
            dense_index = dense.DenseIndex(encoder, config, corpus_texts(dataset))
        outputs: dict[str, list] = {}
        for retriever in retrievers:
            rankings, _ = rank_queries(dataset, eligibility.dataset_hash, retriever, dense_index)
            outputs[retriever] = [output_entry(qid, r) for qid, r in rankings.items()]
        passes.append((outputs, dense_index.embedding_hash if dense_index else None))
    environment["timestamp_utc_end"] = utc_now()

    stage1 = (preregistration or {}).get("stage1", {})
    run_dir = output_root / run_id
    for retriever in retrievers:
        uses_dense = retriever != lex.RETRIEVER_ID
        determinism = compare_runs(
            passes[0][0][retriever],
            passes[1][0][retriever],
            passes[0][1] if uses_dense else None,
            passes[1][1] if uses_dense else None,
        )
        if not determinism["identical"]:
            append_event(output_root, "invalid", {"run_id": run_id, "retriever": retriever, "reason": determinism["differences"], "timestamp_utc": utc_now()})
            raise EvaluationNotAllowed(f"{retriever}: the two runs differ, the run is invalid: {determinism['differences']}")
        passed = {
            q.id: (
                q.text if retriever == lex.RETRIEVER_ID or config is None
                else dense.query_input(config, q.text) if retriever == dense.RETRIEVER_ID
                else f"LEX-1:{q.text}|DEN-1:{dense.query_input(config, q.text)}"
            )
            for q in dataset.queries
        }
        record = RunRecord(
            identity={
                "run_id": run_id,
                "dataset_id": eligibility.dataset_id,
                "dataset_version": eligibility.version,
                "dataset_hash": eligibility.dataset_hash,
                "dataset_identity": eligibility.identity,
                "preregistration_id": stage1.get("record_id"),
                "preregistration_hash": record_digest,
            },
            instrument={
                **instrument_section(
                    manifests[retriever], seeds={dense.RETRIEVER_ID: dense.SEED} if uses_dense else {}, lockfile_hash=lockfile_hash
                ),
                **({"model_selection": model_decision.to_record()} if uses_dense and model_decision else {}),
            },
            inputs=[input_entry(q.id, q.text, passed[q.id]) for q in dataset.queries],
            environment=environment,
            outputs=passes[0][0][retriever],
            determinism=determinism,
            output_summary=(
                {"embedding_matrix_sha256": passes[0][1], "embedding_hash_definition": dense.EMBEDDING_HASH_DEFINITION}
                if uses_dense else {}
            ),
        ).finalize()
        write_run_record(record, run_dir / retriever)
    append_event(output_root, "completed", {"run_id": run_id, "retrievers": list(retrievers), "timestamp_utc": utc_now()})
    return run_dir
