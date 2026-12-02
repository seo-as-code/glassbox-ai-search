"""Dense model selection rule ``MSR-1`` (Controlled Retrieval Specification 8.4; owner decisions BD-1a, BD-1b).

The model is **not** chosen because it performs well on Lab data or on any benchmark. It is the output of criteria
fixed before any retrieval result exists, applied exactly as written:

* M1 open weights, permissive licence (MIT, Apache-2.0, BSD), local research use;
* M2 multilingual by training design, **including Spanish, as documented on its model card** (the card's text or
  metadata; the primary publication is **not** a substitute -- BD-1a);
* M3 public immutable revision (commit hash) and a reproducible tokenizer;
* M4 maximum input length >= the longest input of the **frozen corpus** in tokens under the model's own tokenizer
  (exact string passed to the model, prefix and special tokens included; no truncation);
* M5 CPU float32 within the ENV-1 budget -- **NOT MATERIALIZED** until the model has really run under ENV-1 (owner decision C-2);
* M6 not hosted / API only;
* M7 decided without any retrieval result -- an explicit, recorded attestation (owner decision C-3).

The candidate pool is **closed**. Among candidates satisfying M1-M7 the tie-break is: largest maximum input length,
then alphabetical order of the repository id. The decision has three stages (BD-1b): the rule; the **provisional**
identity (facts verified without a corpus); the **materialisation** of M4 on the frozen corpus. If no candidate
satisfies M4, DEN-1 (and HYB-1) is not executed and the report states ``DENSE_UNAVAILABLE_MESSAGE``; no alternative
model, truncation, re-chunking or relaxed criterion is introduced afterwards.

``VERIFIED_CANDIDATES`` holds the facts verified against the primary model files on 2026-10-05
(``docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md``). They are data, not code: when the model files are downloaded, any
difference invalidates the provisional values and is reported, never silently corrected.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from retrieval.environment import RAM_TARGET_BYTES

DENSE_UNAVAILABLE_MESSAGE = "Dense retrieval unavailable under the preregistered model-selection protocol"
PERMISSIVE_LICENCES = frozenset({"mit", "apache-2.0", "bsd", "bsd-2-clause", "bsd-3-clause"})
VERIFIED_ON = "2026-10-05"


@dataclass(frozen=True)
class CandidateFacts:
    """The facts MSR-1 uses, as verified against the primary model files."""

    repo_id: str
    revision: str
    licence: str
    #: the model card text or metadata documents multilinguality
    multilingual_on_card: bool
    #: the model card text or metadata documents Spanish (a language code ``es`` or the word)
    spanish_on_card: bool
    max_input_tokens: int
    dimension: int
    pooling: str
    normalisation: str
    query_prefix: str
    passage_prefix: str
    weight_file: str
    weight_sha256: str
    weight_bytes: int
    # no defaults: a criterion fact must be stated for every candidate, never assumed
    has_immutable_revision: bool
    reproducible_tokenizer: bool
    hosted_api_only: bool


VERIFIED_CANDIDATES: tuple[CandidateFacts, ...] = (
    CandidateFacts(
        repo_id="BAAI/bge-m3",
        revision="5617a9f61b028005a4858fdac845db406aefb181",
        licence="mit",
        multilingual_on_card=True,  # "more than 100 working languages"
        spanish_on_card=False,  # no language named, no language metadata
        max_input_tokens=8192,
        dimension=1024,
        pooling="cls",
        normalisation="l2",
        query_prefix="",
        passage_prefix="",
        weight_file="pytorch_model.bin",
        weight_sha256="b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38",
        weight_bytes=2_271_145_830,
        has_immutable_revision=True,
        reproducible_tokenizer=True,
        hosted_api_only=False,
    ),
    CandidateFacts(
        repo_id="intfloat/multilingual-e5-base",
        revision="d128750597153bb5987e10b1c3493a34e5a4502a",
        licence="mit",
        multilingual_on_card=True,
        spanish_on_card=True,  # language metadata lists ``es``
        max_input_tokens=512,
        dimension=768,
        pooling="mean",
        normalisation="l2",
        query_prefix="query: ",
        passage_prefix="passage: ",
        weight_file="model.safetensors",
        weight_sha256="a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7",
        weight_bytes=1_112_201_288,
        has_immutable_revision=True,
        reproducible_tokenizer=True,
        hosted_api_only=False,
    ),
    CandidateFacts(
        repo_id="intfloat/multilingual-e5-large",
        revision="3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3",
        licence="mit",
        multilingual_on_card=True,
        spanish_on_card=True,
        max_input_tokens=512,
        dimension=1024,
        pooling="mean",
        normalisation="l2",
        query_prefix="query: ",
        passage_prefix="passage: ",
        weight_file="model.safetensors",
        weight_sha256="020afdebf2762b29fcaf286629a96c3b3b65af241f6a08226b1cfee60a21def6",
        weight_bytes=2_239_611_368,
        has_immutable_revision=True,
        reproducible_tokenizer=True,
        hosted_api_only=False,
    ),
)


@dataclass(frozen=True)
class M7Attestation:
    """The explicit attestation of M7 (the decision is made without any retrieval result on Lab data), owner decision C-3.

    There is no automatic verification: the attestation is a recorded act. The Run Record keeps who (or which process) made it,
    when, the identity of the artefacts it covers and the result."""

    attested_by: str
    attested_at: str
    artifacts: tuple[str, ...]
    result: bool

    def __post_init__(self) -> None:
        import datetime

        if not self.attested_by.strip():
            raise ValueError("M7 attestation needs the person or process that made it")
        try:
            datetime.datetime.fromisoformat(self.attested_at)
        except ValueError as exc:
            raise ValueError("M7 attestation needs an ISO 8601 date or datetime") from exc
        if not self.artifacts or any(not a.strip() for a in self.artifacts):
            raise ValueError("M7 attestation needs the identity of the artefacts it covers (for example the dataset identity and the specification revision)")
        if not isinstance(self.result, bool):
            raise ValueError("M7 attestation result must be a boolean")

    def to_record(self) -> dict:
        return {"attested_by": self.attested_by, "attested_at": self.attested_at, "artifacts": list(self.artifacts), "result": self.result}


@dataclass(frozen=True)
class M5Evidence:
    """Real evidence that a model ran under ENV-1 on the frozen corpus (M5), owner decision C-2.

    M5 is **NOT MATERIALIZED** until such evidence exists: the size of the weight file is only a prior sanity check and never a
    pass. Evidence is produced by ``retrieval.dense.materialise_m5`` (it encodes the corpus; no query, ranking or metric)."""

    repo_id: str
    completed: bool
    peak_rss_bytes: int | None
    threads: int
    dtype: str
    batch_size: int
    cpu_only: bool
    chunks_encoded: int

    @property
    def within_budget(self) -> bool:
        """Completed on CPU, float32, batch 1, at most 8 threads, and a **measured** peak memory within the 8 GB target.
        An unmeasured peak is not a pass."""
        return (
            self.completed
            and self.cpu_only
            and self.dtype == "float32"
            and self.batch_size == 1
            and 1 <= self.threads <= 8
            and self.peak_rss_bytes is not None
            and self.peak_rss_bytes <= RAM_TARGET_BYTES
        )

    def to_record(self) -> dict:
        return {
            "repo_id": self.repo_id, "completed": self.completed, "peak_rss_bytes": self.peak_rss_bytes,
            "ram_target_bytes": RAM_TARGET_BYTES, "threads": self.threads, "dtype": self.dtype, "batch_size": self.batch_size,
            "cpu_only": self.cpu_only, "chunks_encoded": self.chunks_encoded, "within_budget": self.within_budget,
        }


@dataclass(frozen=True)
class CriteriaResult:
    """M1..M7 for one candidate. ``m4`` is ``None`` while the frozen corpus is not available (pending); ``m5`` is ``None``
    (**NOT MATERIALIZED**) until real ENV-1 evidence exists, ``False`` when the evidence fails or when the float32 weights alone
    exceed the budget (an impossibility, never a pass)."""

    repo_id: str
    m1: bool
    m2: bool
    m3: bool
    m4: bool | None
    m5: bool | None
    m6: bool
    m7: bool
    #: prior sanity check only: the weight file is smaller than the RAM target. It never makes ``m5`` true.
    m5_sanity: bool = True

    @property
    def eligible_without_m4(self) -> bool:
        return self.m1 and self.m2 and self.m3 and self.m5_sanity and self.m6 and self.m7

    @property
    def eligible(self) -> bool:
        return self.eligible_without_m4 and self.m4 is True

    def to_record(self) -> dict:
        return {"repo_id": self.repo_id, "m1": self.m1, "m2": self.m2, "m3": self.m3, "m4": self.m4,
                "m5": "NOT MATERIALIZED" if self.m5 is None else self.m5, "m5_sanity": self.m5_sanity, "m6": self.m6, "m7": self.m7}


@dataclass(frozen=True)
class ModelDecision:
    """The three stages of the DEN-1 decision (BD-1b) plus the materialisation of M5:

    * ``provisional``: M4 not yet evaluated (no frozen corpus);
    * ``m4_materialised``: M4 evaluated on the frozen corpus; M5 **NOT MATERIALIZED** (the model has not run under ENV-1);
    * ``materialised``: M4 and M5 are both evidenced for the selected model: the only status from which DEN-1/HYB-1 can run;
    * ``unavailable``: no candidate satisfies M4, or the selected model cannot run within ENV-1. DEN-1 and HYB-1 are not executed
      and no replacement is chosen (specification 8.4)."""

    status: str
    selected: CandidateFacts | None
    criteria: tuple[CriteriaResult, ...]
    m7: M7Attestation
    message: str | None = None
    longest_input_tokens: Mapping[str, int] = field(default_factory=dict)
    m5_evidence: M5Evidence | None = None

    @property
    def dense_available(self) -> bool:
        return self.status in {"provisional", "m4_materialised", "materialised"} and self.selected is not None

    @property
    def hybrid_available(self) -> bool:
        """DEN-1 and HYB-1 (which fuses DEN-1) run only from ``materialised``."""
        return self.status == "materialised" and self.selected is not None

    def to_record(self) -> dict:
        """What the Run Record keeps of the decision: the criteria, M4 token lengths, M5 evidence and the M7 attestation."""
        return {
            "status": self.status,
            "selected": self.selected.repo_id if self.selected else None,
            "message": self.message,
            "criteria": [c.to_record() for c in self.criteria],
            "longest_input_tokens": dict(self.longest_input_tokens),
            "m5_status": "materialised" if self.status == "materialised" else "NOT MATERIALIZED" if self.status != "unavailable" else "unavailable",
            "m5_evidence": self.m5_evidence.to_record() if self.m5_evidence else None,
            "m7_attestation": self.m7.to_record(),
        }


def evaluate_criteria(
    candidate: CandidateFacts,
    longest_input_tokens: int | None,
    *,
    m7: M7Attestation,
    m5_evidence: M5Evidence | None = None,
) -> CriteriaResult:
    sanity = candidate.weight_bytes < RAM_TARGET_BYTES
    if not sanity:
        m5: bool | None = False  # the float32 weights alone exceed the budget: an impossibility
    elif m5_evidence is None:
        m5 = None  # NOT MATERIALIZED: the weight size is not evidence
    else:
        m5 = m5_evidence.repo_id == candidate.repo_id and m5_evidence.within_budget
    return CriteriaResult(
        repo_id=candidate.repo_id,
        m1=candidate.licence.lower() in PERMISSIVE_LICENCES,
        m2=candidate.multilingual_on_card and candidate.spanish_on_card,
        m3=candidate.has_immutable_revision and candidate.reproducible_tokenizer,
        m4=None if longest_input_tokens is None else longest_input_tokens <= candidate.max_input_tokens,
        m5=m5,
        m6=not candidate.hosted_api_only,
        # M7 cannot be derived from the facts: it is the recorded attestation, and its result is whatever the attestation says
        m7=m7.result,
        m5_sanity=sanity,
    )


def apply_msr1(
    candidates: Iterable[CandidateFacts] = VERIFIED_CANDIDATES,
    longest_input_tokens: Mapping[str, int] | None = None,
    *,
    m7: M7Attestation,
    m5_evidence: Mapping[str, M5Evidence] | None = None,
) -> ModelDecision:
    """Apply MSR-1 to the closed pool.

    ``longest_input_tokens`` maps ``repo_id`` to the longest input of the frozen corpus under that model's tokenizer
    (``materialise_longest_input``). Without it the decision is **provisional** (M4 pending).

    ``m7`` is the recorded attestation of M7 (no default; its ``result`` is False => every candidate is ineligible).
    ``m5_evidence`` maps ``repo_id`` to the real ENV-1 evidence (``materialise_m5``); without it M5 is **NOT MATERIALIZED** and the
    decision stops at ``m4_materialised``. Evidence that fails for the **selected** model makes the decision ``unavailable``:
    the rule does not move on to another candidate after the fact (no post hoc replacement, owner decisions BD-1b and C-2).

    The default pool is the closed pool of the specification; another pool is for verification only and cannot pass the
    configuration-hash check of an evaluation."""
    pool = tuple(candidates)
    evidence = dict(m5_evidence or {})
    measured = dict(longest_input_tokens) if longest_input_tokens is not None else None
    criteria = tuple(
        evaluate_criteria(
            c,
            None if measured is None else measured[c.repo_id],
            m7=m7,
            m5_evidence=evidence.get(c.repo_id) if measured is not None else None,
        )
        for c in pool
    )
    by_id = {c.repo_id: c for c in pool}
    eligible = [r for r in criteria if (r.eligible if measured is not None else r.eligible_without_m4)]
    tokens = dict(measured or {})
    if not eligible:
        return ModelDecision("unavailable", None, criteria, m7, DENSE_UNAVAILABLE_MESSAGE, tokens)
    # tie-break: largest maximum input length, then alphabetical repository id
    winner = min(eligible, key=lambda r: (-by_id[r.repo_id].max_input_tokens, r.repo_id))
    selected = by_id[winner.repo_id]
    if measured is None:
        return ModelDecision("provisional", selected, criteria, m7, None, tokens)
    if winner.m5 is False:
        return ModelDecision("unavailable", None, criteria, m7, DENSE_UNAVAILABLE_MESSAGE, tokens, evidence.get(selected.repo_id))
    status = "m4_materialised" if winner.m5 is None else "materialised"
    return ModelDecision(status, selected, criteria, m7, None, tokens, evidence.get(selected.repo_id))


def with_prefix(prefix: str, text: str) -> str:
    return prefix + text


def materialise_longest_input(
    candidate: CandidateFacts,
    chunk_texts: Iterable[str],
    query_texts: Iterable[str],
    token_counter: Callable[[str], int],
) -> int:
    """M4 on a frozen corpus: the longest input, in tokens, among every chunk and every query **as they are passed to
    the model** (NFC text plus the model's prefix; ``token_counter`` must count the tokenizer's special tokens, as a
    Hugging Face tokenizer's ``input_ids`` do). It tokenises text only and runs no retrieval."""
    import unicodedata

    longest = 0
    for text in chunk_texts:
        longest = max(longest, token_counter(candidate.passage_prefix + unicodedata.normalize("NFC", text)))
    for text in query_texts:
        longest = max(longest, token_counter(candidate.query_prefix + unicodedata.normalize("NFC", text)))
    return longest
