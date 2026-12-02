# Glassbox AI Search

**A controlled, fully observable AI-search environment. Real answer engines are black boxes; this lab rebuilds their
retrieval pipeline in miniature — known corpus, known ground truth, inspectable lexical, dense and hybrid retrieval — so
that every result can be traced, reproduced and audited instead of guessed.**

[![CI](https://github.com/seo-as-code/glassbox-ai-search/actions/workflows/ci.yml/badge.svg)](https://github.com/seo-as-code/glassbox-ai-search/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue)
![Tests](https://img.shields.io/badge/tests-695%20passing-brightgreen)
![Status](https://img.shields.io/badge/status-research%20lab-orange)

> **Status: research lab, built in public.** The data foundation and the controlled retrieval system are implemented,
> audited and tested (695 tests). The evaluation itself has **not** been executed yet, on purpose: it is blocked until a
> pre-registration record is written and a second, larger dataset is frozen. Nothing in this repository is a measured
> claim about ChatGPT or any other commercial engine.
>
> *Leer en español: [README.es.md](README.es.md).*

---

## Contents

1. [The problem](#the-problem)
2. [The idea: a glass box next to the black box](#the-idea-a-glass-box-next-to-the-black-box)
3. [Finding the step where evidence is lost](#finding-the-step-where-evidence-is-lost)
4. [What is built today](#what-is-built-today)
5. [How it works](#how-it-works)
6. [The epistemic charter: what the lab may and may not conclude](#the-epistemic-charter-what-the-lab-may-and-may-not-conclude)
7. [The dataset (public edition)](#the-dataset-public-edition)
8. [Engineering highlights](#engineering-highlights)
9. [How the work is planned and governed](#how-the-work-is-planned-and-governed)
10. [A 10-minute tour for reviewers](#a-10-minute-tour-for-reviewers)
11. [Quickstart](#quickstart)
12. [Repository map](#repository-map)
13. [Roadmap](#roadmap)
14. [Related projects](#related-projects)

---

## The problem

Answer engines such as ChatGPT, Gemini, Perplexity or Google's AI Overviews increasingly decide which businesses,
products and sources a user sees. They do not return a list of links; they synthesise an answer, and an entity that is
easy to find in classic search can be absent from that answer: not mentioned, not cited, not recommended.

When that happens, the natural question is *"at which step did we lose?"* Was the content missing? Was it never
retrieved? Was it retrieved but ranked too low? Was it found but unusable as written?

From outside, **that question cannot be answered.** Nobody outside the provider can observe an engine's index,
embeddings, query rewriting, chunking, internal retrieval, ranking weights, context selection or generation. The
industry often fills that gap with confident diagnoses ("the engine's retrieval failed", "the reranker penalises you")
that no external observation can support.

## The idea: a glass box next to the black box

Glassbox AI Search takes the opposite approach. Instead of guessing what happens inside a system that cannot be opened,
it **builds a search pipeline in which every step can be opened**: a small search engine of its own, with a corpus whose
content is known sentence by sentence, a ground truth that states which sentences are valid evidence for which need,
and retrievers whose every score can be recomputed by hand.

![Two pipelines: a real answer engine as a black box, and glassbox-ai-search as a controlled pipeline where every step is observable](docs/assets/two-pipelines.en.svg)

The two pipelines are **never confused**, and that discipline is the core of the project:

- **Pipeline A** is the real answer engine. Only its input (a query) and its output (an answer, with mentions,
  citations or recommendations) can be observed.
- **Pipeline B** is the lab. Its corpus, ground truth, retrieval and ranking are the lab's own experimental systems.
  They are *not* a model of ChatGPT, and the lab never claims they are.
- The only links between them are **the same input** (the information need and its queries) and **a comparison of
  results under conditions fixed before measuring**.

What the glass box gives is not a view into ChatGPT. It is something more useful and more honest: a place where a
hypothesis about *why* content is not surfacing can be stated precisely, tested on a system that is fully understood,
and only then carried — as a hypothesis, never as a fact — to the black box.

## Finding the step where evidence is lost

Inside the glass box, "at which step did we lose?" becomes an answerable question. The lab separates four layers, each
with its own question, its own metrics and its own epistemic label:

![Diagnostic layers: L0 corpus and ground truth, L1 controlled retrieval, L2 controlled ranking, L3 evidence usability; then answer-engine participation outside the glass box and the black-box participation gap](docs/assets/diagnostic-layers.en.svg)

| Layer | Question | Measured with |
|---|---|---|
| **L0 · Corpus and ground truth** | Does verifiable evidence for this need exist in the corpus at all? | Evidence annotations, coverage per (need, dimension), corpus-derived entity support `S(e,n)` |
| **L1 · Controlled retrieval** | Does *our* retriever bring that evidence back for this query? | Recall@K reported against its ceiling, Evidence Recall@K |
| **L2 · Controlled ranking** | Is it placed in a competitive position among peer entities? | nDCG@K, MRR, position, PeerRank / PeerPct |
| **L3 · Evidence usability** | Is what was retrieved usable as stated — current, conditional, a claim rather than evidence? | Evidence type, polarity, conditions, staleness |

A worked example in the language of the lab: *for the need "a business trip next to the trade-fair grounds", Hotel
Alfa has evidence-grade support in the corpus (L0 passes); LEX-1 retrieves two of its three evidence cells in the top
10 (L1: Evidence Recall@10 = 0.67); its best qualifying chunk is ranked behind two peers (L2: PeerPct = 0.5). The
missing cell is a location statement phrased only with a landmark name that the lexical retriever cannot match to the
query wording — a hypothesis to test by rewriting that sentence and re-measuring.* The numbers are illustrative: no
evaluation has been run yet.

Only when L0–L2 are favourable **and** an answer engine still shows poor participation, measured under pre-registered
conditions, does the lab speak of a **black-box participation gap** (criteria C1–C6 in the
[charter](docs/EPISTEMIC_CHARTER.md#7-black-box-participation-gap)). Even then it reports an *observable discrepancy*,
never the internal mechanism that produced it.

## What is built today

| Component | State |
|---|---|
| Data model (entity, document, chunk, information need, query, evidence annotation, relevance label) | ✅ Implemented, validated |
| Ground-truth layer: evidence typing, scope, polarity, strength; coverage classification; derived relevance `g`, `D`, `S` | ✅ Implemented, validated |
| Frozen dataset with a byte-level hash manifest and an independent test oracle | ✅ Frozen (public edition) |
| Static research interface to browse every record without opening a JSONL file | ✅ Generated |
| Controlled retrieval: `PRE-1`, `LEX-1` (BM25), `DEN-1` (dense), `HYB-1` (reciprocal rank fusion), deterministic tie-break | ✅ Implemented and audited; tested on synthetic data |
| Metrics: Recall@K vs ceiling, nDCG@K, MRR, Evidence Recall@K, competitive position, explicit undefined cases | ✅ Implemented and audited; tested on synthetic data |
| Guards: pre-registration record, corpus eligibility, entity neutrality, write-once run records, environment policy | ✅ Implemented and tested |
| Tooling for a second domain: provenance-first capture (robots.txt respected), annotation agreement (Cohen's and weighted κ), freeze gates | ✅ Implemented; tested on synthetic data. The pilot data is private (see below) |
| Evaluation run on a frozen dataset | ⏸ Not executed — blocked by design until the pre-registration is written |
| Observation of real answer engines | ⏸ Specified as a separate gate; not part of the current plan |
| Context construction and answer generation | ✖ Deliberately out of scope: they would pretend to rebuild an engine's inside |

**Size:** about 11k lines of Python in `src/`, 6.7k lines of tests (31 test modules, 695 tests) and 3.3k lines of
methodology and specification documents.

## How it works

### 1. A data model that keeps "why" and "what" apart

Seven small, deliberately separate models (`src/data/models.py`, explained in [docs/data-model.md](docs/data-model.md)):

- **Information Need** — *why* someone searches ("a quiet place to disconnect in Ibiza"), with the observable
  dimensions that would satisfy it (`quiet_environment`, `wellness`, `adults_oriented`).
- **Query** — *what words* they type. Three controlled wordings per need, same context, checked for token overlap, so
  that "the entity fails this need" can be told apart from "the entity fails one phrasing of it".
- **Entity · Document · Chunk** — the corpus. Chunks are curated sentence by sentence, not cut by a splitter.
- **EvidenceAnnotation** — a protocol-governed judgment about one chunk for one need and dimension: is it `evidence`,
  a `claim`, an `inference` or `noise`; is it about the property itself, its brand, its format or its locality; does it
  state that something exists, is absent or is typical; how explicit is it.
- **RelevanceLabel** — a separate, entity-level suitability judgment, never mixed with chunk-level evidence.

From the annotations the lab **derives** (never stores) chunk relevance `g(c,n)`, document relevance `D(d,n)` and
entity support `S(e,n)`, so the ground truth has one source and every number above it can be recomputed.

### 2. A ground truth that knows the difference between "absent" and "not in our corpus"

Every `(information need, dimension)` pair is classified `covered`, `partially_covered` or `not_covered`. A gap means
*the corpus lacks evidence-grade support*, **not** that the real hotel lacks the feature. Known gaps are documented,
not quietly filled. A failed capture of a source is recorded as `source_unretrieved`, never as evidence of absence.

### 3. Controlled retrieval, specified before it was written

The retrievers follow a 900-line [specification](docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md) that went through two
audit passes before implementation:

- **`PRE-1`** — Unicode NFKD, accent removal, case folding, alphanumeric tokens. No stop words, no stemming: the same
  normalisation that detects entity names in queries, so neutrality checks and lexical matching share one definition.
- **`LEX-1`** — BM25 with Lucene's IDF, `k1 = 1.2`, `b = 0.75` (library defaults, chosen a priori, never tuned). A
  pure-Python reference implementation with a fixed summation order, so scores are **bit-reproducible** and do not
  depend on hash seeds.
- **`DEN-1`** — a bi-encoder with cosine similarity, exact search, CPU, float32, batch size 1, pinned weights verified
  by SHA-256, no API. The model is chosen by a rule fixed **before any result exists** (`MSR-1`: licence, documented
  multilingual training, immutable revision, no truncation of any chunk, CPU budget), with a deterministic tie-break. If
  no candidate qualifies on the frozen corpus, dense retrieval is reported as unavailable — no substitute is picked
  after the fact.
- **`HYB-1`** — reciprocal rank fusion of the full LEX-1 and DEN-1 rankings with the constant 60 of the original paper,
  equal weights, untuned.
- **`TIE-1`** — a deterministic tie-break, so two runs can never order equal scores differently.

### 4. Metrics that refuse to invent zeros

`src/retrieval/metrics.py`, `evidence.py`, `position.py`, `undefined.py`:

- **Recall@K is always reported next to its ceiling** (with few relevant chunks, a perfect retriever cannot reach 1).
- **nDCG@K** uses a gain function defined in the specification, over ordinal grades.
- **Evidence Recall@K** counts distinct ground-truth evidence *cells* `(need, dimension, subject)` covered in the top K,
  not chunks — so ten retrieved sentences that say the same thing do not count as ten pieces of evidence.
- **Competitive position** (`PeerRank`, `PeerPct`) compares an entity only with peers that have the same level of
  evidence support; the peer set is computed from the ground truth alone, never from a ranking.
- **Thirteen undefined cases** (no relevant chunk, fewer than two peers, no evidence cell, a stale-only cell…) are
  returned as *undefined* with a reason code, never as 0.

### 5. Guardrails against fooling ourselves

The most distinctive part of the code is what it **refuses** to do (`src/retrieval/harness.py`, `preregistration.py`,
`corpus.py`, `neutrality.py`, `runrecord.py`):

- **No evaluation without pre-registration.** An evaluation run cannot start until a typed, two-stage pre-registration
  record exists (retrievers, models, parameters, K, thresholds, metrics, entities, comparison protocol, environment,
  hashes). The validator fails closed on any missing or untyped field.
- **Only frozen, byte-verified corpora are eligible.** A dataset must be frozen, match its SHA-256 manifest, validate
  with zero issues and match the identity named in the record.
- **Entity neutrality.** A query that names an entity (by name, public name or alias, matched as whole tokens) is
  refused: a retriever must not be helped by the entity's name.
- **No route from a result back into the configuration.** A leakage audit checks that no result can change a model,
  retriever, K, threshold, gain, peer set or query; the two remaining process-level risks are documented.
- **Write-once run records and an append-only run index.** Every run is recorded before any ranking exists, carries the
  hash of its pre-registration, and all runs must be reported, not just the good ones.
- **Environment policy `ENV-1`.** CPU only, fixed thread count, recorded library versions and hardware.

### 6. A research interface for humans

`python -m research.build` generates a static, filterable website (`research/index.html`, opens from `file://`, no
server) that shows every need, query, entity, document, chunk, annotation and coverage gap. It is generated from the
same loader and validator as the tests, so what a reviewer sees is exactly what the code sees.

## The epistemic charter: what the lab may and may not conclude

The [Epistemic Charter](docs/EPISTEMIC_CHARTER.md) is the normative document of the project. Every conclusion must carry
one of three labels:

| Label | Meaning | Examples |
|---|---|---|
| **OBSERVED** | Measured directly, with its conditions recorded | A chunk exists with this hash and date (`OBS-CORPUS`); an annotator judged it evidence (`OBS-JUDGED`); our LEX-1 ranked it 4th (`OBS-LAB`); an engine's answer did not mention the entity in 9 of 10 runs (`OBS-ENGINE`) |
| **INFERRED** | An explanation beyond observation, always with alternatives and the experiment that would discriminate between them | "A possible evidence-clarity gap: the condition is far from the claim" |
| **UNOBSERVABLE** | Never asserted as a fact | An engine's index, embeddings, query rewriting, the documents it actually retrieved, why it dropped a source |

The lab **can** show that evidence exists and where it came from, that our retriever does or does not retrieve it,
that an intervention changes a metric reproducibly, and that a pre-registered participation gap exists. It **cannot**
show which embedding an engine uses, that "a document is not in ChatGPT", or that the absence of a citation means the
absence of retrieval. The language rules are explicit: *"the engine's ranking failed"* is forbidden; *"a black-box
participation gap exists under conditions C1–C6; the mechanism is not observed"* is the allowed form.

The charter also rules out an "AI visibility score" or any aggregate index: different questions get different metrics,
reported separately.

## The dataset (public edition)

`data/hospitality/v0.3.2/` — a small, manually curated ground truth, frozen and byte-verified:

| Records | Count | Notes |
|---|---|---|
| Entities | 10 | Hotels in Madrid and Ibiza |
| Documents | 60 | Six per hotel: general information, location, rooms, amenities, one specific theme and one deliberately tangential theme |
| Chunks | 181 | One sentence per chunk, curated by hand |
| Information needs | 5 | Business trip near the trade-fair grounds, relaxation, romantic getaway, family holiday, airport stay |
| Queries | 15 | Exactly three Spanish wordings per need, same context, overlap-checked |
| Evidence annotations | 62 | Chunk-level; typed, scoped and polarised |
| Relevance labels | 50 | One entity-level suitability judgment per (hotel, need) |

**Pseudonymisation.** In this public edition, hotel names, hotel groups, people, street addresses, restaurant names and
URLs are replaced by neutral labels (`Hotel Alfa` … `Hotel Lambda`, `Grupo Alfa`, `https://hotel-alfa.example/`). It
is one deterministic substitution, applied once; everything else is the frozen dataset. The hash manifest and the test
oracle pin the bytes of the public edition, and the hashes of the private originals are kept for provenance in
`tests/hospitality_baseline.py`.

**A second domain is private.** The lab's methodology is being applied to a second, regulated domain with a larger,
captured corpus. That pilot's data, annotation sheets and protocol documents are not part of this repository; the
generic tooling it uses is included and tested on synthetic data. Its first annotation pass was drafted by a language
model, so an **independent human second annotation** is required, with agreement thresholds (κ ≥ 0.70) locked before
measuring. Retrieval will not be evaluated on it until it passes and is frozen.

## Engineering highlights

| Area | What to look at |
|---|---|
| Reproducibility | Bit-reproducible BM25 with a fixed summation order; deterministic tie-break; SHA-256 manifests for data and model weights; a test runs the synthetic pipeline under different `PYTHONHASHSEED` values and expects identical results |
| Methodological rigour | Specification written and audited (two passes, 13 criteria) before code; leakage audit; pre-registration enforced in code, not only in prose |
| Honest metrics | Recall reported with its ceiling; evidence counted as cells, not chunks; 13 undefined cases never coerced to 0 |
| Data integrity | Frozen dataset verified byte for byte; an independent test oracle that is *not* derived from the manifest it checks |
| Separation of concerns | Need vs query; evidence vs claim vs noise; chunk evidence vs entity suitability; capture vs retrieval; lab metrics vs engine metrics |
| Testing | 695 tests, unit and regression, plus a complete synthetic end-to-end pipeline (24 chunks, 3 queries, invented vectors) that exercises every stage without touching real data |
| Small dependency surface | Core and lexical retrieval run on the standard library plus Pydantic; dense-retrieval dependencies are optional and pinned at pre-registration |

## How the work is planned and governed

- **Specification before code.** Each phase starts with a written specification, a list of decisions only the owner
  can take, and an audit. Implementation starts only after that gate is explicitly approved.
- **Decision records.** Owner decisions are recorded with an identifier and applied literally (for example, the
  dense-model selection rule was applied exactly as written even where a looser reading would have been convenient).
- **Audits as documents.** [docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md](docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md)
  and [docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md](docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md) record the
  criteria checked, the bugs found and fixed, and the ambiguities deliberately left open.
- **Thresholds are never relaxed to fit a result.** A failed criterion is resolved by revising data or protocol, not
  the number.
- **AI-assisted, human-decided.** Implementation and drafting were done with an AI coding agent (Claude Code) under
  these written rules; methodological decisions, approvals and the human annotation are the owner's. Where an AI
  produced a judgment (the first annotation pass of the second domain), the protocol requires independent human
  verification before it counts.

The documents in `docs/` are dated working records: some describe the state at the time they were written (for
example, early sections of the charter still list retrieval as "not implemented", and some refer to private documents
of the second domain). The table in [What is built today](#what-is-built-today) is the current state.

## A 10-minute tour for reviewers

1. **The rules first** — [docs/EPISTEMIC_CHARTER.md](docs/EPISTEMIC_CHARTER.md), sections 1–7 (two pipelines, three
   labels, the black-box gap).
2. **The retrieval contract** — [docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md](docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md),
   sections 8 (retrievers), 12 (Evidence Recall) and 14 (competitive position).
3. **The reference BM25** — [`src/retrieval/lex.py`](src/retrieval/lex.py), then the guard that refuses unregistered
   runs in [`src/retrieval/harness.py`](src/retrieval/harness.py).
4. **The end-to-end synthetic run** — [`tests/synthetic_pipeline.py`](tests/synthetic_pipeline.py) and
   [`tests/test_retrieval_integration.py`](tests/test_retrieval_integration.py).
5. **The data** — open `research/index.html` in a browser, or read [`data/hospitality/v0.3.2/`](data/hospitality/v0.3.2/)
   with its [data model](docs/data-model.md).
6. **How the code was audited** — [docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md](docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md),
   sections B (bugs found) and F (leakage audit).

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q                            # 695 tests, a few seconds, no network

# The CLIs need src on the path: export PYTHONPATH=src   (PowerShell: $env:PYTHONPATH="src")
python -m data.integrity verify data/hospitality/v0.3.2   # byte-level check of the frozen dataset
python -m data.report                                      # statistics and document-quality audit
python -m research.build --allow-frozen                    # regenerate the research interface
```

No step downloads models or calls an external service. Dense retrieval needs the optional `retrieval-dense` extra and
is only executed as part of a pre-registered evaluation.

## Repository map

```text
glassbox-ai-search/
├── src/
│   ├── data/        models, loader, manifest, integrity, validation, derivation (g, D, S), report;
│   │                second-domain tooling (fs_*): rules, capture, agreement, review, freeze
│   ├── retrieval/   PRE-1, LEX-1, DEN-1, HYB-1, tie-break, metrics, Evidence Recall, position, undefined cases,
│   │                pre-registration, eligibility, neutrality, run records, run index, environment
│   ├── research/    static site generator for the research interface
│   └── config/      dataset registry and settings
├── data/hospitality/v0.3.2/   frozen dataset (public edition) + dataset.json + MANIFEST.sha256
├── research/        generated research interface (open research/index.html)
├── docs/            epistemic charter, methodology, data model, architecture, retrieval specification, audits
│   └── assets/      diagrams
├── tests/           31 test modules (695 tests), including a complete synthetic pipeline
├── experiments/     reserved for pre-registered experiments
└── results/         reserved; run outputs are not committed by default
```

## Roadmap

| Step | Content | State |
|---|---|---|
| 1 | Data foundation and frozen ground truth | ✅ Done |
| 2 | Controlled retrieval and ranking: specification, audit, implementation | ✅ Done (not yet executed) |
| 3 | Second-domain pilot: human second annotation, agreement (κ), adjudication, freeze | 🔄 In progress (private) |
| 4 | Pre-registration and first evaluation run (L0–L3 diagnosis on a frozen corpus) | Planned |
| 5 | Pre-registered experiments: change one variable of the corpus, re-measure, compare against a control | Planned |
| 6 | Optional and separate: an observation protocol for real answer engines, compared with the lab only under pre-registered conditions | Specified as a gate, not scheduled |

## Related projects

- **[Agentic SEO Toolkit](https://github.com/seo-as-code/agentic-seo-toolkit)** — an evidence-first,
  specification-driven toolkit for auditable SEO, GEO and AI-visibility audits.
- **[AI Visibility Benchmark](https://github.com/seo-as-code/ai-visibility-benchmark)** — the black-box side: a
  reproducible protocol to measure how a brand appears in the answers of real AI engines (mention, citation,
  recommendation, accuracy).

Together they cover both sides: the benchmark observes the black box from outside; this lab studies a glass box from
inside; neither is allowed to pretend to be the other.

## Author and licence

Designed and built by **Emanuel (SEO as Code)**.

Copyright © 2026 Emanuel (SEO as Code). All rights reserved. The code is published for reading and evaluation; see
[LICENSE](LICENSE).
