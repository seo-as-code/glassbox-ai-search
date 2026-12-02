"""Implementation audit G4.1 (static and regression checks).

These tests pin properties that the audit established, so that a later change cannot reintroduce them silently:

* no silent default: every default value of the instrument's public functions is on an explicit allowlist with its justification;
* no source of non-determinism: no ``random``, ``locale``, ``secrets``, no builtin ``hash``; no entity/document in the tie-break;
* arithmetic that does not depend on the Python version (no built-in ``sum`` over floats);
* the layers stay separate and the Lab uses no Answer-Engine vocabulary as identifiers;
* F-1: the derivation still computes ``g``, ``g_e``, ``D``, ``S`` and ``absent_stated`` exactly as the specification formulas say
  (checked against an independent reference implementation written from the formulas), and ``AnnotationFact`` exposes exactly the
  attributes of the contract.
"""
from __future__ import annotations

import ast
import dataclasses
import itertools
import random
import re
from pathlib import Path

import pytest

from data.capture import failed_capture_slots
from data.derivation import AnnotationFact, DerivedRelevance
from retrieval import dense, metrics, model_selection, numeric
from retrieval.environment import Env1Violation
from retrieval.evidence import entity_evidence_recall
from retrieval.model_selection import CandidateFacts, VERIFIED_CANDIDATES, apply_msr1
from retrieval.ranking import Ranking
from retrieval.model_selection import M7Attestation
from tests.retrieval_support import M7, N1, ann, capture, dataset, doc, entity, need, ranking_of, world

SRC = Path(__file__).resolve().parents[1] / "src"
FILES = sorted((SRC / "retrieval").glob("*.py")) + [SRC / "data" / n for n in ("capture.py", "derivation.py", "textnorm.py")]


def _tree(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"))


# --- defaults ------------------------------------------------------------------------------------------------------------------


#: Every default value of a function of the instrument, with the reason it is permitted. Anything not listed fails the test: a new
#: default must be added here consciously (and, if it could change a result, pre-registered).
ALLOWED_DEFAULTS = {
    ("retrieval/evidence.py", "entity_undefined_reason", "slot_needs"): "None = mapping not supplied; a failed capture then FAILS CLOSED",
    ("retrieval/evidence.py", "entity_evidence_recall", "slot_needs"): "None = mapping not supplied; a failed capture then FAILS CLOSED",
    ("retrieval/position.py", "peer_position", "slot_needs"): "None = mapping not supplied; a failed capture then FAILS CLOSED",
    ("data/derivation.py", "DerivedRelevance.support_status", "slot_needs"): "None = mapping not supplied; a failed capture then FAILS CLOSED",
    ("retrieval/harness.py", "rank_queries", "dense_index"): "None = no dense index; DEN-1/HYB-1 without one are refused",
    ("retrieval/harness.py", "evaluate_ranking", "ks"): "the registered cut-offs (specification 10); any other value is refused",
    ("retrieval/harness.py", "evaluate_ranking", "thresholds"): "the registered thresholds (specification 11); any other value is refused",
    ("retrieval/harness.py", "evaluate_ranking", "capture_attempts"): "None = the dataset's own CaptureAttempt records (never 'none')",
    ("retrieval/harness.py", "evaluate_ranking", "slot_needs"): "None = mapping not supplied; a failed capture then FAILS CLOSED",
    ("retrieval/harness.py", "evaluate_ranking", "entity_ids"): "None = every subject entity is reported (specification 15)",
    ("retrieval/harness.py", "run_evaluation", "model_decision"): "None = no dense retriever; DEN-1/HYB-1 are refused without it",
    ("retrieval/harness.py", "run_evaluation", "encoder_factory"): "None = no dense retriever; DEN-1/HYB-1 are refused without it",
    ("retrieval/model_selection.py", "apply_msr1", "candidates"): "the closed candidate pool of the specification",
    ("retrieval/model_selection.py", "apply_msr1", "longest_input_tokens"): "None = M4 not yet evaluated: the decision is PROVISIONAL",
    ("retrieval/model_selection.py", "apply_msr1", "m5_evidence"): "None = M5 NOT MATERIALIZED: the decision stops at m4_materialised; DEN-1/HYB-1 cannot run",
    ("retrieval/model_selection.py", "evaluate_criteria", "m5_evidence"): "None = M5 NOT MATERIALIZED (the weight size is never evidence)",
    ("retrieval/preregistration.py", "_id_list", "allow_empty"): "type predicate: emptiness is allowed only where the schema says so",
    ("retrieval/preregistration.py", "_mapping", "allow_empty"): "type predicate: emptiness is allowed only where the schema says so",
    ("retrieval/preregistration.py", "_is_int", "lo"): "type predicate: optional lower bound",
    ("retrieval/preregistration.py", "_is_int", "hi"): "type predicate: optional upper bound",
    ("retrieval/runrecord.py", "output_entry", "extra"): "optional extra per-query fields",
    ("retrieval/runrecord.py", "compare_runs", "embedding_hash_a"): "None for retrievers without embeddings; a DEN-1 record needs a hash",
    ("retrieval/runrecord.py", "compare_runs", "embedding_hash_b"): "None for retrievers without embeddings; a DEN-1 record needs a hash",
    ("data/derivation.py", "DerivedRelevance.relevant_chunks", "threshold"): "t = 2, the primary threshold of FS 13.3 / specification 11",
}


def _defaults() -> dict[tuple[str, str, str], str]:
    found: dict[tuple[str, str, str], str] = {}
    for path in FILES:
        rel = path.relative_to(SRC).as_posix()

        class Visitor(ast.NodeVisitor):
            def __init__(self) -> None:
                self.stack: list[str] = []

            def visit_ClassDef(self, node):
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            def visit_FunctionDef(self, node):
                qualname = ".".join(self.stack + [node.name])
                args = node.args
                positional = args.posonlyargs + args.args
                for arg, default in zip(positional[len(positional) - len(args.defaults):], args.defaults):
                    found[(rel, qualname, arg.arg)] = ast.unparse(default)
                for arg, default in zip(args.kwonlyargs, args.kw_defaults):
                    if default is not None:
                        found[(rel, qualname, arg.arg)] = ast.unparse(default)
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

        Visitor().visit(_tree(path))
    return found


def test_every_default_of_the_instrument_is_on_the_allowlist() -> None:
    found = _defaults()
    unlisted = sorted(set(found) - set(ALLOWED_DEFAULTS))
    assert unlisted == [], f"defaults without a justification: {unlisted}"
    stale = sorted(set(ALLOWED_DEFAULTS) - set(found))
    assert stale == [], f"allowlist entries that no longer exist: {stale}"


def test_the_defaults_that_would_hide_a_failed_capture_or_an_unattested_criterion_do_not_exist() -> None:
    found = _defaults()
    for name in ("capture_attempts", "m7", "lockfile_hash", "seeds"):
        assert not [k for k in found if k[2] == name and k[1] not in {"evaluate_ranking"}], name
    import inspect

    assert inspect.signature(apply_msr1).parameters["m7"].default is inspect.Parameter.empty
    assert inspect.signature(entity_evidence_recall).parameters["capture_attempts"].default is inspect.Parameter.empty
    assert inspect.signature(DerivedRelevance.support_status).parameters["capture_attempts"].default is inspect.Parameter.empty


def test_a_candidate_fact_can_never_be_assumed() -> None:
    fields = {f.name: f for f in dataclasses.fields(CandidateFacts)}
    for name in ("has_immutable_revision", "reproducible_tokenizer", "hosted_api_only", "spanish_on_card", "multilingual_on_card"):
        assert fields[name].default is dataclasses.MISSING
    with pytest.raises(TypeError):
        CandidateFacts(repo_id="x/y", revision="r", licence="mit", multilingual_on_card=True, spanish_on_card=True, max_input_tokens=512,
                       dimension=8, pooling="mean", normalisation="l2", query_prefix="", passage_prefix="", weight_file="w",
                       weight_sha256="0" * 64, weight_bytes=1)  # type: ignore[call-arg]


def test_m7_is_an_explicit_recorded_attestation_and_false_makes_every_candidate_ineligible() -> None:
    decision = apply_msr1(m7=M7Attestation("tests", "2026-10-06", ("x",), False))
    assert decision.status == "unavailable" and decision.selected is None
    assert not any(c.m7 for c in decision.criteria)


# --- no non-determinism ----------------------------------------------------------------------------------------------------------


def test_no_module_imports_a_source_of_randomness_or_locale() -> None:
    forbidden = {"random", "secrets", "locale", "numpy", "torch", "transformers", "requests", "urllib", "socket", "http", "httpx"}
    for path in FILES:
        for node in ast.walk(_tree(path)):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            # torch / transformers appear only inside TransformersEncoder.__init__ (lazy), never at module level
            if isinstance(node, (ast.Import, ast.ImportFrom)) and path.name == "dense.py" and set(names) <= {"torch", "transformers"}:
                continue
            assert not (set(names) & forbidden), (path.name, names)


def test_the_dense_stack_is_imported_only_inside_the_encoder_constructor() -> None:
    tree = _tree(SRC / "retrieval" / "dense.py")
    for node in tree.body:  # module level
        assert not (isinstance(node, (ast.Import, ast.ImportFrom)) and getattr(node, "module", "") in {"torch", "transformers"})
        if isinstance(node, ast.Import):
            assert not {a.name for a in node.names} & {"torch", "transformers"}


def test_the_builtin_hash_and_id_ordering_are_never_used() -> None:
    for path in FILES:
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"hash", "id", "eval", "exec"}, (path.name, node.func.id)


def test_the_tie_break_reads_no_entity_document_or_position() -> None:
    names = {n.id for n in ast.walk(_tree(SRC / "retrieval" / "tie.py")) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(_tree(SRC / "retrieval" / "tie.py")) if isinstance(n, ast.Attribute)}
    assert not {n for n in names if re.search(r"entity|document|doc_id|owner|position|index|random", n.lower()) or n == "hash"}
    source = (SRC / "retrieval" / "tie.py").read_text(encoding="utf-8")
    assert 'f"{dataset_hash}:{item_id}"' in source and "sha256" in source


def test_every_float_sum_of_the_instrument_is_a_fixed_order_sum() -> None:
    """The built-in ``sum`` is compensated for floats from Python 3.12 (version-dependent); the instrument uses it only for integers."""
    for path in FILES:
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sum":
                arg = node.args[0]
                counts_ones = isinstance(arg, ast.GeneratorExp) and isinstance(arg.elt, ast.Constant) and arg.elt.value == 1
                assert counts_ones, (path.name, ast.unparse(node))             # only ``sum(1 for ...)``: an integer count


def test_sequential_sum_is_plain_left_to_right_and_the_version_dependent_builtin_is_not_used_for_scores() -> None:
    assert numeric.sequential_sum([0.1] * 10) == 0.9999999999999999            # what Python <= 3.11's sum() gives, on every version
    assert numeric.sequential_sum([]) == 0.0
    a, b = [0.1] * 10, [1.0] * 10
    assert dense.dot(a, b) == 0.9999999999999999
    assert dense.l2_normalise([3.0, 4.0]) == [0.6, 0.8]
    from retrieval.undefined import aggregate

    assert aggregate([0.1] * 10).mean == numeric.sequential_sum([0.1] * 10) / 10


# --- ENV-1 and DEN-1 configuration ---------------------------------------------------------------------------------------------------


def test_the_dense_configuration_cannot_record_something_other_than_env_1() -> None:
    base = dict(repo_id="m", revision="r", dimension=8, pooling="mean", normalisation="l2", query_prefix="", passage_prefix="",
                max_input_tokens=512)
    assert dense.DenseConfig(**base).dtype == "float32"
    with pytest.raises(Env1Violation):
        dense.DenseConfig(**base, dtype="float64")
    with pytest.raises(Env1Violation):
        dense.DenseConfig(**base, batch_size=8)
    with pytest.raises(ValueError):
        dense.DenseConfig(**{**base, "pooling": "max"})
    with pytest.raises(ValueError):
        dense.DenseConfig(**{**base, "normalisation": "none"})


def test_verifying_zero_artefacts_is_refused(tmp_path) -> None:
    with pytest.raises(dense.ArtifactMismatch, match="nothing would be verified"):
        dense.verify_artifacts(tmp_path, {})


def test_the_selector_never_changes_model_when_m4_fails() -> None:
    too_long = {c.repo_id: 513 for c in VERIFIED_CANDIDATES}
    decision = apply_msr1(longest_input_tokens=too_long, m7=M7)
    assert decision.selected is None and decision.message == model_selection.DENSE_UNAVAILABLE_MESSAGE
    # a candidate that satisfied M4 but fails M2 is not a fallback
    only_bge_holds = {**too_long, "BAAI/bge-m3": 600}
    again = apply_msr1(longest_input_tokens=only_bge_holds, m7=M7)
    assert again.selected is None and again.status == "unavailable"
    # a missing measurement is an error, never a pass
    with pytest.raises(KeyError):
        apply_msr1(longest_input_tokens={"BAAI/bge-m3": 10}, m7=M7)


def test_the_pool_is_exactly_the_three_verified_candidates_and_the_decision_has_no_environment_input() -> None:
    assert [c.repo_id for c in VERIFIED_CANDIDATES] == ["BAAI/bge-m3", "intfloat/multilingual-e5-base", "intfloat/multilingual-e5-large"]
    import inspect

    assert set(inspect.signature(apply_msr1).parameters) == {"candidates", "longest_input_tokens", "m7", "m5_evidence"}


# --- ranking guards ---------------------------------------------------------------------------------------------------------------------


def test_a_ranking_with_a_non_finite_score_is_refused() -> None:
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="non-finite"):
            Ranking("T", ("a", "b"), {"a": bad, "b": 1.0})


# --- fail closed on missing mappings (support_status / S3) --------------------------------------------------------------------------------


def test_a_failed_capture_whose_slot_is_not_in_the_mapping_is_refused_not_ignored() -> None:
    attempts = [capture("CAP_001", "E1", "unmapped_slot", "timeout")]
    with pytest.raises(ValueError, match="not in the supplied slot_needs"):
        failed_capture_slots("E1", N1, attempts, {"fees": {N1}})
    with pytest.raises(ValueError, match="slot_needs"):
        failed_capture_slots("E1", N1, attempts, None)
    assert failed_capture_slots("E1", N1, [capture("CAP_001", "E2", "unmapped_slot", "timeout")], {"fees": {N1}}) == []  # another entity's slot


def test_the_slot_mapping_is_never_inferred_from_names() -> None:
    _, d = world([])
    attempts = [capture("CAP_001", "E1", "fees_schedule", "timeout")]            # approximately named: NOT matched to "fees"
    with pytest.raises(ValueError):
        d.support_status("E1", N1, attempts, {"fees": {N1}})


def test_states_not_offered_is_s2_and_never_a_capture_failure() -> None:
    """S2 (absent_stated): the page exists and states the product is not offered. It is neither S3 nor missing nor unavailable."""
    ds, d = world([ann("A1", "cE1", evidence_polarity="absent")])
    attempts = [capture("CAP_001", "E1", "fees", "states_not_offered", "dE1")]
    slot_needs = {"fees": {N1}}
    assert failed_capture_slots("E1", N1, attempts, slot_needs) == []
    assert d.support_status("E1", N1, attempts, slot_needs) == "absent_stated"
    from retrieval.undefined import ABSENT_STATED_ONLY, Undefined

    result = entity_evidence_recall(d, N1, "E1", 2, ranking_of(["cE1", "cE2", "cP", "cE1b", "cR", "cOLD"]), 1, attempts, slot_needs)
    assert result.value == Undefined(ABSENT_STATED_ONLY) and result.flags == ()
    # next to a genuinely failed capture of another slot of the same need, S2 still prevails (support_status order)
    both = attempts + [capture("CAP_002", "E1", "opening_help", "timeout")]
    assert d.support_status("E1", N1, both, {"fees": {N1}, "opening_help": {N1}}) == "absent_stated"


# --- layer separation / black-box boundary ---------------------------------------------------------------------------------------------------


FORBIDDEN_VOCABULARY = re.compile(r"engine|citation|cited|recommend|chatgpt|gemini|perplexity|openai|llm|answer|completion|prompt", re.I)


def _identifiers(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(_tree(path)):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(a.name for a in node.names)
            if isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module)
    return names


def test_no_identifier_of_the_instrument_speaks_of_an_answer_engine() -> None:
    for path in sorted((SRC / "retrieval").glob("*.py")) + [SRC / "data" / "capture.py"]:
        offending = {n for n in _identifiers(path) if FORBIDDEN_VOCABULARY.search(n)}
        assert not offending, (path.name, offending)


def test_every_docstring_that_names_an_answer_engine_denies_the_equivalence() -> None:
    """The words appear only to state the boundary (never as a claim): each such module docstring contains a negation."""
    negations = re.compile(r"\b(no|not|never|nothing|neither|without|!=)\b", re.I)
    for path in sorted((SRC / "retrieval").glob("*.py")):
        docstring = ast.get_docstring(_tree(path)) or ""
        for sentence in re.split(r"(?<=[.!?])\s+", docstring):
            if re.search(r"answer engine|chatgpt|gemini|perplexity", sentence, re.I):
                assert negations.search(sentence) or "!=" in sentence, (path.name, sentence)


def test_the_instrument_does_not_import_the_research_site_or_any_experiment_layer() -> None:
    for path in FILES:
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(("research", "experiments")), (path.name, node.module)


def test_the_evaluator_reads_the_ground_truth_and_a_ranking_and_nothing_else() -> None:
    import inspect

    from retrieval import harness

    assert list(inspect.signature(harness.evaluate_ranking).parameters)[:4] == ["dataset", "derived", "ranking", "need_id"]
    # no retriever internals (scores of another system, engine data) enter the evaluator: only a Ranking over the corpus
    assert "retriever" not in inspect.signature(harness.evaluate_ranking).parameters


# --- F-1: regression of g, g_e, D, S, absent_stated against an independent reference ---------------------------------------------------------


STRENGTH = {"high": 3, "medium": 2, "low": 1}
RELEVANCE = {"high": 3, "medium": 2, "low": 1, "none": 0}


def _ref_base(a) -> int:
    if a.evidence_type == "evidence":
        return min(STRENGTH[a.evidence_strength], RELEVANCE[a.relevance])
    if a.evidence_type in {"claim", "inference"}:
        return min(1, RELEVANCE[a.relevance])
    return 0


def _reference(ds):
    """g, g_e, D, S, absent_stated straight from Financial Services 13.2 / 14.2, written independently of ``DerivedRelevance``."""
    entities = {e.id: e for e in ds.entities}
    documents = {d.id: d for d in ds.documents}
    chunk_doc = {c.id: documents[c.document_id] for c in ds.chunks}

    def attrib(a):
        owner = entities[chunk_doc[a.chunk_id].entity_id]
        if a.evidence_scope not in {"property", "brand", "product"}:
            return None
        return owner.id if owner.role == "subject" else a.subject_entity_id

    def g(c, n):
        if chunk_doc[c].document_status == "superseded":
            return 0
        return max([_ref_base(a) for a in ds.evidence_annotations if a.chunk_id == c and a.information_need_id == n], default=0)

    def g_e(c, n, e):
        if chunk_doc[c].document_status == "superseded":
            return 0
        return max([_ref_base(a) for a in ds.evidence_annotations if a.chunk_id == c and a.information_need_id == n and attrib(a) == e
                    and a.evidence_scope in {"property", "product"} and a.evidence_polarity in {"exists", "conditional"}], default=0)

    def absent(e, n):
        return any(a.information_need_id == n and attrib(a) == e and a.evidence_scope in {"property", "product"}
                   and a.evidence_type == "evidence" and a.evidence_polarity == "absent" and _ref_base(a) >= 2
                   and chunk_doc[a.chunk_id].document_status != "superseded" for a in ds.evidence_annotations)

    return g, g_e, absent


def _random_annotations(seed: int):
    chunks = ["cE1", "cE1b", "cE2", "cP", "cOLD", "cR"]
    kinds = list(itertools.product(["evidence", "claim", "inference", "noise"], ["high", "medium", "low"],
                                   ["high", "medium", "low", "none"], ["property", "product", "brand", "sector", "format"]))
    rng = random.Random(seed)
    annotations = []
    for i in range(18):
        etype, strength, relevance, scope = rng.choice(kinds)
        chunk_id = rng.choice(chunks)
        extra = {}
        if scope in {"property", "product", "brand"}:
            polarity = rng.choice(["exists", "absent", "conditional"] if scope != "brand" else ["exists", "typical"])
            if chunk_id in {"cP", "cR"}:
                extra["subject_entity_id"] = rng.choice(["E1", "E2", "E3"])
            if scope == "product":
                extra["product_label"] = rng.choice(["P1", "P2"])
        else:
            polarity = "typical"
        annotations.append(ann(f"A{i}", chunk_id, information_need_id=rng.choice([N1, "N2"]), dimension=rng.choice(["d1", "d2"]),
                               evidence_type=etype, evidence_strength=strength, relevance=relevance, evidence_scope=scope,
                               evidence_polarity=polarity, **extra))
    return annotations


@pytest.mark.parametrize("seed", range(40))
def test_g_ge_D_S_and_absent_stated_equal_the_specification_formulas(seed: int) -> None:
    ds, d = world(_random_annotations(seed))
    g, g_e, absent = _reference(ds)
    documents = {c.id: c.document_id for c in ds.chunks}
    for n in (N1, "N2"):
        for c in d.chunk_ids:
            assert d.chunk_grade(c, n) == g(c, n)
            for e in ("E1", "E2", "E3", "P", "R"):
                assert d.entity_chunk_grade(c, n, e) == g_e(c, n, e)
        for doc_id in set(documents.values()):
            assert d.document_relevance(doc_id, n) == max([g(c, n) for c in d.chunk_ids if documents[c] == doc_id], default=0)
        for e in ("E1", "E2", "E3", "P", "R"):
            assert d.entity_support(e, n) == max([g_e(c, n, e) for c in d.chunk_ids], default=0)
            assert d.absent_stated(e, n) == absent(e, n)
        for t in (1, 2, 3):
            assert d.relevant_chunks(n, t) == [c for c in d.chunk_ids if g(c, n) >= t]


def test_annotation_fact_exposes_exactly_the_contract_attributes() -> None:
    names = {f.name for f in dataclasses.fields(AnnotationFact)}
    contract = {"dimension", "subject", "polarity", "scope", "base", "stale", "source_class", "product_label"}
    assert contract <= names                                                   # every attribute the evaluator needs
    # the remaining fields are identifiers and derived forms of the same stored data, not new judgments
    assert names - contract == {"annotation_id", "chunk_id", "document_id", "need_id", "evidence_type", "product_key"}
    # ``subject`` is attrib(a) (FS 10.3): the stored subject_entity_id, or the owner when it is omitted
    _, d = world([ann("A1", "cE1"), ann("A2", "cP", subject_entity_id="E2")])
    assert {f.annotation_id: f.subject for f in d.annotation_facts(N1)} == {"A1": "E1", "A2": "E2"}


# --- C-7: H-2 and support_status keep their architecture ------------------------------------------------------------------------------


SLOT_MATRIX_NAMES = {"product_account", "fees", "mortgage_requirements", "opening_help", "self_employed_product", "corporate",
                     "general_conditions", "regulatory_text", "consumer_guidance", "comparison", "editorial"}


def _string_constants(path: Path) -> set[str]:
    return {n.value for n in ast.walk(_tree(path)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def test_c7_h2_is_a_pure_function_over_explicit_pairs_and_does_not_read_the_manifest() -> None:
    import inspect

    from data.capture import unresolved_slots
    from data.loader import Dataset

    # C-7 architecture, unchanged: ``unresolved_slots`` is pure over the pairs the caller supplies. IP-1 note: the manifest
    # *schema* now has ``required_document_slots`` because specification 24.8 defines it; ``unresolved_slots`` still does not
    # read it (``data.fs_rules`` derives the pairs from the manifest and passes them in), and the Dataset has no slot field.
    assert list(inspect.signature(unresolved_slots).parameters) == ["dataset", "required_slots"]       # the caller supplies the pairs
    assert not {"required_document_slots", "slot_matrix", "slots"} & {f.name for f in dataclasses.fields(Dataset)}
    ds, _ = world([])
    ds.capture_attempts = [capture("CAP_001", "E1", "x_slot", "not_found")]
    assert unresolved_slots(ds, [("E1", "x_slot"), ("E1", "y_slot")]) == [("E1", "y_slot")]           # only the pairs it was given
    assert unresolved_slots(ds, []) == []                                                             # nothing is invented when none is given


def test_c7_no_slot_id_slot_matrix_or_need_mapping_is_invented_in_the_code() -> None:
    for path in [SRC / "data" / "capture.py", SRC / "data" / "derivation.py", *sorted((SRC / "retrieval").glob("*.py"))]:
        assert not (_string_constants(path) & SLOT_MATRIX_NAMES), (path.name, _string_constants(path) & SLOT_MATRIX_NAMES)


def test_c7_support_status_receives_the_mapping_explicitly_and_fails_closed_without_it() -> None:
    import inspect

    assert list(inspect.signature(DerivedRelevance.support_status).parameters) == ["self", "entity_id", "need_id", "capture_attempts", "slot_needs"]
    _, d = world([])
    failed = [capture("CAP_001", "E1", "fees", "timeout")]
    with pytest.raises(ValueError, match="slot_needs"):
        d.support_status("E1", N1, failed)                                       # mapping missing: FAIL CLOSED
    with pytest.raises(ValueError, match="slot_needs"):
        d.support_status("E1", N1, failed, None)
    with pytest.raises(ValueError, match="not in the supplied slot_needs"):
        d.support_status("E1", N1, failed, {"fees_schedule": {N1}})              # not inferred by name, not approximated
    with pytest.raises(ValueError):
        d.support_status("E1", N1, failed, {})                                   # an empty mapping is not "no slot serves a need"
    assert d.support_status("E1", N1, failed, {"fees": {N1}}) == "source_unretrieved"
    assert d.support_status("E1", N1, [], None) == "not_in_corpus"               # nothing failed: no mapping is needed


# --- C-8: need_class and variation_type are inputs of the aggregator -------------------------------------------------------------------


def test_c8_the_aggregator_receives_need_class_and_variation_type_and_defaults_nothing() -> None:
    import inspect

    from data.models import InformationNeed, Query
    from retrieval import aggregation

    # IP-1 note (reading of C-8): the Financial Services specification 24.5/24.6 -- the normative reference of the dataset build --
    # defines ``need_class`` and ``variation_type`` as dataset fields (optional in the model, required for FS by ``data.fs_rules``).
    # C-8 is unchanged where it matters for the evaluator: the AGGREGATOR receives both as explicit inputs from the pre-registration,
    # holds no assignment of any need or query, never reads them from the data model and infers nothing.
    assert {"need_class", "variation_type"} <= set(InformationNeed.model_fields) | set(Query.model_fields)
    assert "data.models" not in {n.module for n in ast.walk(_tree(SRC / "retrieval" / "aggregation.py")) if isinstance(n, ast.ImportFrom)}
    for name in ("per_need", "overall", "by_group"):
        parameters = inspect.signature(getattr(aggregation, name)).parameters
        assert all(p.default is inspect.Parameter.empty for p in parameters.values()), name   # no methodological default
    assert list(inspect.signature(aggregation.overall).parameters) == ["per_need_values", "control_need_ids"]
    constants = _string_constants(SRC / "retrieval" / "aggregation.py")
    assert not constants & {"IN_104", "control_low_discrimination", "formal_question", "colloquial_situated", "keyword_telegraphic"}


def test_c8_the_values_come_from_the_preregistration_and_are_never_inferred() -> None:
    from retrieval import preregistration

    assert preregistration.NEED_CLASSES == ("standard", "control_low_discrimination")
    assert preregistration.VARIATION_TYPES == ("formal_question", "colloquial_situated", "keyword_telegraphic")
    # the vocabularies live only where the record is validated; the evaluator and the aggregator hold no assignment of any need or query
    for module in ("metrics.py", "evidence.py", "position.py", "aggregation.py", "harness.py"):
        assert not _string_constants(SRC / "retrieval" / module) & {"IN_104", "control_low_discrimination"}, module


# --- C-9: the platform's own math functions ----------------------------------------------------------------------------------------------


def test_c9_math_log_and_log2_are_the_standard_library_functions_not_own_implementations() -> None:
    import math

    from retrieval import lex as lex_module

    source = (SRC / "retrieval" / "lex.py").read_text(encoding="utf-8")
    metrics_source = (SRC / "retrieval" / "metrics.py").read_text(encoding="utf-8")
    assert "math.log(1.0 + (self.n - n_w + 0.5) / (n_w + 0.5))" in source
    assert "math.log2(i + 1)" in metrics_source
    for text in (source, metrics_source):                                         # no replacement by series, tables or approximations
        assert "def log" not in text and "def ln" not in text and "log1p" not in text and "numpy" not in text
    assert lex_module.math is math


# --- C-12: declared versus verified -------------------------------------------------------------------------------------------------------


def test_c12_nothing_in_the_instrument_claims_to_have_proved_the_absence_of_network() -> None:
    from retrieval.environment import snapshot

    env = snapshot(4)
    assert env["network"] == {"declared": "disabled", "verified": False}
    for path in sorted((SRC / "retrieval").glob("*.py")):
        tree = _tree(path)
        docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                      if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)
                      and isinstance(n.body[0].value, ast.Constant)}
        for node in ast.walk(tree):                                              # values the code can emit; docstrings may deny a claim
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                assert not re.search(r"verified (offline|disabled)|proved|demonstrated", node.value, re.I), (path.name, node.value)
