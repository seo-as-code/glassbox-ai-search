# Architecture

## Two pipelines — never the same pipeline

*(Revised 2026-10-05 under the black-box methodology, `docs/EPISTEMIC_CHARTER.md`. The earlier single pipeline `Query → … → Retrieval → Ranking → Evidence Selection → Context Construction → Generation → Answer → Mention → Citation → Recommendation` mixed the internal stages of an Answer Engine, which we cannot observe, with its observable outputs, and with the Lab's own experimental stages. It is superseded.)*

### A. The real Answer Engine — a black box

```
Information Need
  → Query
    → [ BLACK BOX ]                       ← UNOBSERVABLE
      → Answer
        → Mention / Citation / Recommendation / observable evidence signals
```

| Part | Observability |
|---|---|
| Information Need, Query | **Observed** (they are our input) |
| Answer, mentions, citations (only if the engine exposes them), recommendations (pre-registered operational definition), observable evidence signals, variability across equivalent runs | **Observed**, always with engine, version label, mode, locale, date and run count |
| Embeddings, internal index, internal query rewriting, internal chunking, internal retrieval, internal reranking, weights, internal context, the documents actually retrieved, the internal reason a source was selected or excluded | **Unobservable.** Never represented as observed facts |

### B. The Diagnostic Lab — our controlled experimental environment

```
Information Need
  → Query
    → Controlled Corpus
      → Ground-Truth Evidence
        → Controlled Retrieval
          → Controlled Ranking
            → Evaluation
```

This pipeline belongs exclusively to the Lab. Its retrieval and ranking are **the Lab's own experimental systems** (BM25, dense, hybrid and similar, once built); they do **not** represent the inner working of any Answer Engine. Context construction and generation are **not** stages of pipeline B.

### What may link A and B

1. The **Information Need / Query** as a comparable input.
2. The **comparison of results under pre-registered conditions** (the *black-box gap*, `docs/EPISTEMIC_CHARTER.md` section 7).

No inference about an internal mechanism may rest solely on results of the controlled pipeline. Of pipeline B, **Phase 1 implements only the data foundation** (Controlled Corpus and Ground-Truth Evidence as data and validation); nothing of Controlled Retrieval, Controlled Ranking or Evaluation, and nothing of pipeline A. Everything below this line explains what exists today and, explicitly, what does not.

## What Phase 1 actually is

Phase 1 is the foundation two future capabilities will sit on:

- A **typed, validated dataset** (Entity, Document, Chunk, Information Need, Query) that later phases can load and trust without re-checking its integrity themselves.
- A **stable set of interfaces** (the model classes, the loader, the validator, the config object) that later phases extend rather than replace.

```
data/*.jsonl  ──load──►  src/data/loader.py  ──►  Dataset (in memory)
                                                        │
                                                validate_dataset()
                                                        │
                                                  list[ValidationIssue]
```

That's the entire runtime behavior of Phase 1. There is no query processing, no retrieval, no ranking, no generation — those arrows in the pipeline diagram above do not exist as code yet.

## Why the models stay separate (and dumb)

Each model in `src/data/models.py` knows nothing about any other stage of the pipeline:

- `Entity` doesn't know what a Document is.
- `Document` knows its `entity_id` but nothing about retrieval.
- `Chunk` knows its `document_id` and (denormalized) `entity_id`, but nothing about ranking or evidence.
- `InformationNeed` and `Query` don't reference `Entity`/`Document`/`Chunk` at all.

This is intentional, not an oversight. Collapsing these into fewer, "smarter" models now would mean guessing at what Controlled Retrieval, Controlled Ranking, and the Ground-Truth Evidence evaluation will need before those phases have been designed in detail — and then reworking the foundation once real requirements show up. Keeping the models narrow means each future phase adds a new module that *consumes* Phase 1's types, instead of *modifying* them.

**Two deliberate, documented exceptions:** `RelevanceLabel` connects `Entity` to `InformationNeed`, and `EvidenceAnnotation` connects `Chunk` to `InformationNeed`. Both were added for the same underlying reason — the Dataset Acceptance Criteria and Ground Truth Methodology Update briefs required the corpus to provably have non-trivial, balanced, *traceable* ground truth, a property nobody could verify by reading 60 documents and 181 chunks by eye. Both are explicitly **researcher-derived judgments**, not retrieval or ranking output:

- `RelevanceLabel.basis` is hardcoded to `"derived_label"` (see `docs/methodology.md`, "Ground truth vs. derived label")
- `EvidenceAnnotation.evidence_type` distinguishes `evidence` (from the text) from `claim`/`inference`/`noise` (not from the text, or not directly) — see `docs/methodology.md`, "Evidence, claim, inference, noise"

Phase 2/3 will compute their own entity-relevance and chunk-relevance signals from the Lab's **controlled** retrieval and ranking; they should not read either of these layers as if it were that signal — they exist so those later phases have something correct to be *evaluated against*, not something to reuse as part of their own pipeline. Neither layer records what any Answer Engine used or would use: `EvidenceAnnotation` is Ground Truth about *what evidence should be useful* in the controlled corpus (`docs/EPISTEMIC_CHARTER.md`, section 8).

## Component map

```
ai-search-diagnostic-lab/
├── src/
│   ├── config/
│   │   └── settings.py     — dataset registry (dataset_id@version → data/<domain>/v<version>/),
│   │                          paths, inert placeholders for retrieval/context/model config
│   │                          (the retrieval placeholder concerns the Lab's CONTROLLED retriever; context and
│   │                          model placeholders belong to no stage of pipeline B and are unused)
│   └── data/
│       ├── models.py       — Entity, Document, Chunk, InformationNeed, Query,
│       │                      RelevanceLabel, EvidenceAnnotation (Pydantic)
│       ├── manifest.py     — DatasetManifest (dataset.json) + hash-manifest integrity helpers
│       ├── integrity.py    — `python -m data.integrity verify|write <dir>`
│       ├── loader.py       — JSONL + manifest → typed Dataset (no validation)
│       ├── validation.py   — Dataset (+ its manifest) → list[ValidationIssue] (no I/O)
│       └── report.py       — Dataset → statistics report + document quality audit strings
├── data/                   — versioned datasets, data/<domain>/v<version>/ (dataset.json + JSONL,
│                              versioned in Git): hospitality/v0.3.2 FROZEN, financial_services/v0.4.0 DRAFT
├── tests/                  — unit tests per model + one dataset-integrity test
├── experiments/            — empty; reserved for Phase 7
└── results/                — empty; reserved for Phase 7+
```

`loader.py` and `validation.py` are split on purpose: *loading* answers "can this file be parsed into typed records?"; *validation* answers "is this a coherent dataset?" A file can load cleanly and still fail validation (e.g. a `Document` that parses fine but points at an `entity_id` that doesn't exist). Keeping these as two steps means a future phase can load a dataset, mutate it in memory (e.g. after adding synthetic Documents for an experiment), and re-validate — without re-parsing JSONL.

## What is explicitly NOT implemented yet

Per the Phase 1 scope, the following do not exist anywhere in this repository, in any form — not stubbed, not mocked, not partially done:

- BM25 or any other lexical retrieval
- Dense retrieval / embeddings / a vector database
- Hybrid retrieval or Reciprocal Rank Fusion (RRF)
- Reranking
- LLM generation or any prompt/API call to a language model
- Integration with any external AI Search / Answer Engine API
- A dashboard or any UI
- Scraping or crawling (`url` fields are metadata only — see `docs/data-model.md`)
- Agents of any kind
- Production deployment infrastructure

If a future contributor finds any of the above already wired in, that is scope creep from a later change, not part of Phase 1 as delivered.

## The Research Interface (`src/research/` → `research/`)

A fourth data-flow, alongside the three above, was added to let a human (or an external visitor to the Git repository) inspect the dataset without opening JSONL files:

```
data/<domain>/v<version>/ → data.loader / data.validation / data.report   (reused as-is)
                              │
                              ▼
                      src/research/build.py   (generates HTML — no templating-library
                                                dependency; stdlib html.escape only)
                              │
                              ▼
        research/<domain>-v<version>/*.html + research/assets/ + research/index.html (chooser)
                                    (static, committed to Git)
```

*(Multi-dataset layout, Step 1 of the v0.3.2 → v0.4.0 transition: one generated site per dataset version, plus a generated chooser at `research/index.html`. The Hospitality v0.3.2 site is a frozen, committed snapshot that `research.build` refuses to overwrite. `dimension_criteria.py` — the per-dimension evidence criteria shown by the interface — is still Hospitality-specific code; it moves into the dataset manifest when the Financial Services Information Needs are designed. The interface's Spanish copy still says "hoteles" in places; it is de-hardcoded when the first non-hospitality site is generated.)*

`src/research/build.py` is read-only with respect to the dataset: it calls the exact same `load_dataset()`, `validate_dataset()`, `generate_dataset_report()`, and `generate_document_quality_audit()` functions everything else in this project uses, then renders their output as cross-linked HTML pages (Information Needs, Queries, Entities, Documents, Chunks, Evidence Annotations, Relevance Labels, Dataset Audit, Methodology, Experiments, Results, Reproducibility). No record is hand-authored in HTML — every ID, count, and cross-link is computed from the loaded `Dataset` object at generation time, which is what `tests/test_research_site.py` checks (no broken anchors, every relationship's displayed count matches the dataset, every page contains every record from its corresponding JSONL file exactly once).

**Why no templating library (Jinja2, etc.):** the page count and per-page complexity didn't yet justify a new dependency; plain f-strings plus a handful of small helper functions (`esc`, `badge`, `page`, `filterbar`) cover it. This can change if/when the Public Research Documentation (section further below) grows enough to make hand-rolled string building unwieldy — revisit then, don't add the dependency preemptively.

**Why generated HTML is committed to Git:** `research/*.html` is meant to render on GitHub (or any static host) without a visitor running Python — see "Publishing the Research Interface" below. This means the generated files must be re-run and re-committed after any change to `data/*.jsonl`; `python -m research.build` is idempotent and safe to re-run any time.

**Client-side filtering (`research/assets/filters.js`):** the Chunks/Evidence/Documents/Relevance/Queries/Entities pages support search and multi-select filtering (by entity, document, evidence type, dimension, strength, scope) entirely in the browser via a small, dependency-free vanilla-JS script — no build step, no framework, works over `file://` or any static host. Filters also read the URL's query string on load, so one page can deep-link into another already filtered (e.g. `entities.html` → `documents.html?entity=HOTEL_006`).

**CSS/JS are inlined into every generated page, not linked externally.** `research/assets/style.css` and `research/assets/filters.js` are the hand-written *source* of that styling/behavior, but `page()` in `src/research/build.py` reads their content and embeds it directly inside a `<style>`/`<script>` block in each generated HTML file at build time — there is no `<link rel="stylesheet" href="assets/style.css">` or `<script src="assets/filters.js">` in the output. This was a deliberate fix, not the original design: an external `<link>`/`<script src>` depends on the browser resolving a relative path against a local `file://` URL, and several common setups (some browsers' security settings, some "open with" / preview tools, a file moved out of its folder) block or mishandle that, so a double-clicked page could render with no styling at all. Inlining makes each `research/*.html` file fully self-contained — it renders correctly no matter how it's opened, moved, or shared, at the cost of some duplication (the same ~9 KB of CSS is repeated in all 13 files instead of fetched once).

### Publishing the Research Interface

The Research Interface works as pure static files — no server, external API, database, or proprietary service is required to view it, satisfying the "must work as documentation published from Git" requirement it was built for. To publish it:

1. Push the repository (including the committed `research/` directory) to GitHub.
2. Either browse the HTML files directly on GitHub (rendered as source, not live — GitHub does not execute arbitrary repo HTML by default), or enable **GitHub Pages** pointed at the repository (or a `/research` subpath, depending on how GitHub Pages is configured) to serve `research/index.html` as a live, styled site.
3. Locally, open any `research/*.html` file directly in a browser — double-clicking it works, since CSS and JS are inlined (see above), not fetched separately. `.claude/launch.json`'s `research-site` config (`python -m http.server 8743 --directory research`) is still there as an optional convenience for a stable local URL with working relative-link navigation between pages, not because it's required to see the styling.

### The future Public Research Documentation

Sections 19–20 of the brief that introduced this interface describe a second, narrative-driven documentation set (`01-research-question.html` … `17-reproducibility.html`) aimed at a first-time external reader rather than a researcher auditing records. That structure is **not built yet** — the current `research/` pages are the audit/inspection layer (section A of that brief: "Research Interface"), not the public narrative layer (section B: "Public Research Documentation"). The architecture above (JSONL → Python → static HTML, committed to Git) is intentionally reusable for that second layer once there is enough real content (a research question writeup, actual experiment results) to justify it — building it now would mean writing narrative pages with no results to narrate, which the brief explicitly warned against ("no inventar resultados que todavía no existen").

## Where each future phase plugs in

Phases 2–4 are stages of **pipeline B**. They build the Lab's own controlled environment; none of them models an Answer Engine.

| Phase | Adds | Reads from Phase 1 |
|---|---|---|
| 2 — Controlled Retrieval | The Lab's own BM25 / dense / hybrid retrieval over `Chunk.text` | `Chunk`, `Query` |
| 3 — Controlled Ranking | Scoring and ordering of the Lab's retrieved chunks | Controlled-retrieval output |
| 4 — Ground-Truth Evidence evaluation | Evaluation of controlled retrieval/ranking against the `EvidenceAnnotation` Ground Truth (a judgment about the controlled corpus); the claim-vs-evidence classification is already in `docs/methodology.md` | `Chunk`, `EvidenceAnnotation`, ranked candidates |
| 5–6 — Context, Generation | **Not part of the Diagnostic Lab pipeline.** Deferred and not planned; any reintroduction needs an explicit decision | — |
| 7 — Experiments | Controlled, pre-registered comparisons and interventions on external variables | Everything, writes to `experiments/` |
| 8 — Evaluation | Controlled-pipeline metrics and, **separately**, observable Answer Engine metrics (mention, citation and recommendation rates, evidence alignment, stability); no aggregate score | Experiment output, writes to `results/` |

**Classification of the old pipeline stages.** *Controlled Lab:* Retrieval, Ranking, Evidence (as the Lab's own controlled retrieval, controlled ranking and Ground-Truth evaluation) and the controlled part of Experiments. *External Answer Engine Observation:* Mention, Citation and Recommendation, as **observed outputs** of an engine. *Outside the Diagnostic Lab pipeline (deferred):* Context and Generation — they would suggest that the Lab rebuilds the inner working of an Answer Engine, which pipeline B does not do; any reintroduction needs an explicit decision that it is an experimental system *of the Lab*.

The protocol for **observing an Answer Engine** (conditions, eligibility, operational definitions, run counts, access and terms of use), the Controlled Retrieval Specification, the Answer Engine Metrics Specification and the Experiment / Pre-registration Framework are **P1 gates, pending specification** and are not phases yet (`docs/EPISTEMIC_CHARTER.md`, section 19).

Phase 1 does not anticipate the internal design of any of these — it only guarantees that a well-typed `Entity`, `Document`, `Chunk`, `InformationNeed`, and `Query` will exist for them to consume.
