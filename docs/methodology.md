# Methodology

This document explains the research concepts behind the Phase 1 data model, and is explicit about what has and has not been demonstrated by Phase 1 itself. Phase 1 is a data foundation — it does not run experiments, so it cannot yet support any empirical claim about the Lab's own retrieval and ranking, or about any Answer Engine. What follows are definitions and design rationale, not results.

**Normative framework.** The black-box methodology is stated in `docs/EPISTEMIC_CHARTER.md`, which prevails over any older wording in this document (see "Epistemic framework" below).

## Research question

> **What observable behaviour does an entity, source or piece of evidence show in front of an Answer Engine under controlled conditions; which hypotheses are compatible with that behaviour; and which external variables can we modify to check whether that behaviour changes?**

*(Revised 2026-10-05. The earlier question asked "where an entity loses its ability to participate in an Answer Engine pipeline", which attributes internal stages of a black box that cannot be observed from outside. It is superseded. See `docs/EPISTEMIC_CHARTER.md`.)*

Phase 1 does not answer this. It builds the vocabulary (Entity, Document, Chunk, Information Need, Query) and the dataset that later phases will need in order to even ask the question in a testable form.

## Epistemological / Methodological Charter

*(Added 2026-10-05. This section mirrors the normative text of `docs/EPISTEMIC_CHARTER.md`; if they differ, the Charter prevails.)*

**Principle.** Answer Engines are black boxes. We cannot observe their embeddings, index, internal chunking, internal retrieval, query rewriting, reranking, ranking weights, context selection or generation logic. The Lab does not reverse-engineer them and does not attribute internal causes unless specific external evidence allows it. "ACME does not appear" never becomes "ChatGPT's retrieval failed". **Observation ≠ Explanation. Correlation ≠ Causation.**

**Two pipelines, never the same.** (A) the real Answer Engine: Information Need → Query → *black box* → Answer → Mention / Citation / Recommendation / observable evidence signals; (B) the Diagnostic Lab: Information Need → Query → Controlled Corpus → Ground-Truth Evidence → Controlled Retrieval → Controlled Ranking → Evaluation. The Lab's retrieval and ranking are experimental systems of its own and do **not** represent an engine's inner workings. Only the Query (comparable input) and the comparison of results under pre-registered conditions link them. No inference about an internal mechanism may rest solely on the controlled pipeline.

### OBSERVED

Directly measured or verifiable, in four subtypes:

- **OBS-CORPUS** — facts about the corpus: existence, provenance, URL, date, hash, document status, verified accessibility.
- **OBS-JUDGED** — reproducible judgments of the Ground Truth protocol: `EvidenceAnnotation`, relevance, evidence type, scope, polarity, strength, subject attribution, inter-annotator agreement. They are **judgments of the protocol, not properties internal to an Answer Engine**.
- **OBS-LAB** — results of **our** controlled systems: retrieval, ranking, position, Recall@k, Precision@k, MRR, nDCG@k, Hit Rate@k, Evidence Recall@k (none exists yet).
- **OBS-ENGINE** — external observations of an Answer Engine: the answer, mention, presence/absence of a source, citations when the engine exposes them, recommendations under an operational definition fixed beforehand, evidence observable in the answer, variability across runs.

An absence is an **observed absence**, never a causal explanation. *Coding rule:* detecting mentions, citations or recommendations in an answer under a pre-registered coding protocol (with reliability reported) is OBS-ENGINE; a value that requires judging the truth or suitability of what the answer says (agreement with a reference, Evidence Alignment) is OBS-JUDGED applied to an engine output; an inference is never OBS-ENGINE.

### INFERRED

Every explanation beyond direct observation (possible controlled-retrieval weakness, evidence-clarity gap, entity-representation gap, discoverability gap, competitive-priority gap, citation gap, black-box participation gap). Each inference documents: (1) the observation that originates it; (2) the hypothesis; (3) the alternative hypotheses; (4) the experiment able to discriminate them; (5) its status — *compatible, supported, discarded, not testable*. An inference is never presented as an internal fact of the engine.

### UNOBSERVABLE

Embeddings; the internal index; the real query rewriting; internal chunking; internal retrieval; internal ranking and ranking weights; the context received by the model; the documents actually retrieved; the internal reason for selecting or excluding a source; the component responsible for an absence. Also, expressly:

- **An observable citation is not equivalent to the complete set of retrieved documents.**
- **The absence of a citation does not demonstrate absence of retrieval.**
- **The absence of a mention does not demonstrate absence of evidence.**
- **The absence of an entity does not demonstrate that the document is unavailable to the engine.**

### What the Lab does and does not mean by its core terms

- **`EvidenceAnnotation`** is a reproducible, protocol-governed **judgment of what a chunk states and how suitable it is as evidence for an Information Need and dimension**. It is a property of the corpus under our protocol. It does **not** mean evidence used, retrieved or selected by ChatGPT or any Answer Engine, nor a probability of retrieval, citation or recommendation. For the Lab's own experimental system the term is **controlled retrieval ground truth** (never "evidence selection").
- **Relevance** keeps the 0–3 scale. `g` is *corpus-derived chunk relevance*, `D` *corpus-derived document relevance*, `S` *corpus-derived entity support*. They do not represent an engine's internal relevance, a probability of retrieval or recommendation, commercial importance, a "best bank" or a visibility score.
- **Metrics** are three separate families: corpus / Ground Truth; **metrics of our controlled retrieval** (never of an Answer Engine); Answer Engine (Mention, Citation, Recommendation Rate; Evidence Alignment; Agreement with reference / Answer Accuracy only with an objective criterion; Stability) — documented, not implemented. If the engine does not expose citations, **Citation Rate = not observable**, not 0. No AI Visibility Score, no aggregate visibility index, no global ranking of banks, no probability of citation derived from our retrieval.
- **Black-box participation gap.** An observable discrepancy between favourable conditions demonstrated in the controlled environment and the observable participation of the Answer Engine. It identifies a discrepancy, **not** the internal mechanism that produces it; the conclusion is "a gap exists", never "the engine ranking failed". It requires, with thresholds and comparator pre-registered: **C1** sufficient Ground Truth support; **C2** sufficient Evidence Recall@k under at least one pre-registered controlled retriever; **C3** competitive position in our controlled ranking; **C4** source accessibility and temporal stability *(only: URLs reachable and unchanged in our checks — never evidence that the engine could access, retrieved or used them)*; **C5** engine participation lower than a pre-registered comparator or threshold *(the only expectation; never derived from our retriever's results — circularity safeguards in the Charter, section 7)*; **C6** sufficient stability of the observation.
- **L0–L3** (Financial Services specification) is kept **inside the Controlled Diagnostic Lab only**: "our controlled retriever did not retrieve the relevant evidence", never "the entity was not retrieved" by an engine.
- **Phases.** Controlled Lab: data foundation, Controlled Retrieval, Controlled Ranking, Ground-Truth Evidence evaluation, controlled experiments. External Answer Engine Observation: Mention, Citation, Recommendation as observed outputs. **Context and Generation are outside the Diagnostic Lab pipeline** (deferred): they would suggest that the Lab rebuilds an engine's inner working.
- **Experiments** follow Observation → Hypothesis → Controllable Variable → Intervention → Experiment → Re-measurement → Comparison → Conclusion / Unknown. Causal attribution of an external intervention requires a baseline, a treatment, comparable conditions, repetition, control of variables, predefined metrics, a record of execution conditions, success/failure criteria, uncertainty, a control group when necessary, and replication.
- **Glossary** of colliding terms (retrieval, retrieved, capture, evidence, evidence selection, relevance, participation, mention, citation, recommendation, black-box gap…): `docs/EPISTEMIC_CHARTER.md`, section 17. Identifiers (`retrieved_at`, `source_unretrieved`…) are not renamed; they refer to **capture**.

Where this document, written before the framework, speaks of "the system", "retrieval evaluation" or "visibility", it means the Lab's **controlled** pipeline, never an Answer Engine.

## What the Lab CAN demonstrate

Under adequate conditions: that **evidence exists** in a defined corpus; that it has a **given provenance and date**; that it is **relevant according to Ground Truth**; that **our retriever retrieves or does not retrieve** that evidence; that **our ranking modifies its position**; that an **external intervention modifies an observable metric**; that a change is **reproducible** under stated conditions; that a hypothesis **gains or loses support**; that a **black-box participation gap** exists under **pre-registered criteria**.

## What the Lab CANNOT demonstrate

By external observation alone: which **embedding** an Answer Engine uses; what is in its **index**; which documents it **retrieved internally**; how it **rewrote the query**; how it **chunked**; which **weights** it uses; which documents **entered the context**; **why it discarded** a source; that a document "**is not in ChatGPT**"; that **absence of a citation = absence of retrieval**; that **absence of a mention = absence of evidence**; that **our retriever represents the engine's real retrieval**; **causality based only on correlation**; that an **entity lacks a product in the real world**; **universal statements about "Answer Engines"** (a claim holds only for the engine, version label, mode, locale and date measured).

## Historical vocabulary of Hospitality v0.3.2 (clarification, not a rewrite)

Hospitality v0.3.2 is a **frozen historical baseline**: none of its labels is an observation of an Answer Engine, and its older vocabulary **does not define the semantics of v0.4.0** (those are the Charter's and the Financial Services specification's). The frozen Hospitality data, hash manifests and generated site are untouched, and the historical text of this document keeps its value. Some of its terms predate the black-box framework: "visibility" and "real-world-shaped pipelines" mean *observable participation* and never an engine's internal pipeline; "retrieval-relevance ground truth" and "retrieval/evidence-selection ground truth" mean **controlled retrieval ground truth** (suitable evidence in the controlled corpus), not an engine stage; `RelevanceLabel`'s "suitability" and "Recommendation-Eligibility-style question" denote a researcher's entity-level suitability judgment, not an eligibility to be recommended by any engine; "Retrieval Evaluation" means evaluation of **our** controlled retriever; "Phase 2 … Phase 6" are redefined as in the Charter, section 15. The five `relevance = "none"` evidence rows remain the documented LEGACY BASELINE INCONSISTENCY. Full table: `docs/EPISTEMIC_CHARTER.md`, section 18.

## Pending P1 gates (recorded, not specified)

Answer Engine Observation Protocol · Controlled Retrieval Specification · Answer Engine Metrics Specification · Experiment / Pre-registration Framework (`docs/EPISTEMIC_CHARTER.md`, section 19).

## Information Need vs. Query

These are kept as two separate models (`InformationNeed`, `Query` in `src/data/models.py`) because they answer two different questions:

- **Information Need** — *why* is someone searching? A stable underlying goal (e.g. "find a hotel that supports a short, efficient business trip near IFEMA").
- **Query** — *what words* did they type to try to satisfy that need, in one specific instance?

The relationship is one-to-many: `IN_001` ("Business travel near IFEMA") produces `Q_001` ("¿Qué hotel recomendarías para un viaje de negocios cerca de IFEMA?"), `Q_002` ("Hotel tranquilo para trabajar cerca de la Feria de Madrid"), and `Q_003` ("Best hotel near IFEMA for a business trip with meeting rooms") — three linguistically different queries, same underlying need.

If this distinction collapsed into a single model, a later experiment could not separate two very different observable patterns:

1. *No query formulation of a Need surfaces the entity* — the absence is observed across every variant of the Need.
2. *Only a specific Query fails to surface it* — a different phrasing of the same Need would have worked.

Pattern 1 is a **consistent observed absence** across wordings (still not a located cause: the mechanism is unobservable for an Answer Engine, and for the Lab's controlled retriever it is a hypothesis to be tested). Pattern 2 is evidence about query sensitivity, not about the entity. Phase 2+ cannot tell these apart without Information Need and Query existing as separate, linked records — which is the entire justification for this being two models instead of one.

### Controlled query variation

*(Revised in dataset v0.2.1 — see "v0.2.0 → v0.2.1" below for why this superseded the original v0.1.0 approach.)*

The three queries attached to one Information Need are designed as a **controlled variation set**: everything about the underlying information requirement is held constant, and only the *wording* is allowed to vary.

| Held constant across the 3 queries | Allowed to vary |
|---|---|
| Information Need (semantic core) | Syntax |
| `Query.context` (identical string within a need) | Vocabulary |
| Language (Spanish for all 15, Phase 1) | Sentence structure |
| Corpus, entity set | Question framing |

This is what makes a future experiment interpretable as a **query-wording** experiment specifically: if retrieval or generation behaves differently across `Q_001`/`Q_002`/`Q_003`, the only variable that changed is how the same need was phrased — not what was being asked for, not the situational context, not the language. Cross-language variation (comparing a Spanish and an English phrasing of the same need) is deliberately deferred to a separate, later controlled experiment rather than mixed into this one, precisely so the two kinds of variation are never confounded.

**Dimensions are not query terms.** `InformationNeed.dimensions` (e.g. `IN_001`'s `meeting_facilities`, `quiet_room`, `airport_access`) describe the *broader semantic space* an Information Need occupies — they are not a checklist that every query must literally mention. None of `IN_001`'s three queries names "meeting rooms" or "quiet room" explicitly, and that is correct: making a dimension the literal, mandatory focus of only one query would turn that query into a different, narrower sub-intent rather than a paraphrase of the same need. Retrieval/Evidence in later phases is what will determine whether a given dimension is actually satisfied for a given entity — Phase 1's queries stay at the level a real user would phrase them.

### Manual semantic audit (query equivalence)

Query Dataset Methodological Correction §9 requires this to be a **manual** acceptance criterion, not an automated one — see "What automated validation can and cannot check" below for why `validate_dataset` deliberately does not attempt to *prove* semantic equivalence. This table is that manual review, performed once by the implementing engineer at the time each query was written; a future revision to any query text should re-run this review for the affected need.

| Information Need | Query | Core need preserved | New sub-intent introduced? |
|---|---|:---:|:---:|
| IN_001 | Q_001 | yes | no |
| IN_001 | Q_002 | yes | no |
| IN_001 | Q_003 | yes | no |
| IN_002 | Q_004 | yes | no |
| IN_002 | Q_005 | yes | no |
| IN_002 | Q_006 | yes | no |
| IN_003 | Q_007 | yes | no |
| IN_003 | Q_008 | yes | no |
| IN_003 | Q_009 | yes | no |
| IN_004 | Q_010 | yes | no |
| IN_004 | Q_011 | yes | no |
| IN_004 | Q_012 | yes | no |
| IN_005 | Q_013 | yes | no |
| IN_005 | Q_014 | yes | no |
| IN_005 | Q_015 | yes | no |

**Result: 15/15 core need preserved, 0/15 material new sub-intents.**

## Entity

An Entity is the thing whose *observable participation* in answers is under study — in Phase 1, a hotel. Phase 1 intentionally uses real, publicly known hotels rather than invented ones (see "Real entities and factual conservatism" below), because the long-term research question is about how real entities behave in front of real Answer Engines, and an invented entity cannot carry that signal. *(Earlier wording: "whose visibility is under study … treated by real-world-shaped pipelines"; "pipeline" here never meant an Answer Engine's internal pipeline.)*

## Evidence, claim, inference, noise

*(This section was originally a simple two-way claim/evidence distinction. The Ground Truth Methodology Update replaced it with a formal four-way typology and a machine-readable annotation layer — `EvidenceAnnotation`, `data/evidence_annotations/evidence_annotations.jsonl` — built specifically so Phase 2+ retrieval evaluation has real ground truth to score against. See "v0.2.1 → v0.3.0" below.)*

Every `EvidenceAnnotation.evidence_type` is one of four values, defined as:

| Type | Definition | Worked example from this corpus |
|---|---|---|
| **evidence** | Observable, document-supported information a reader could check | `CHUNK_100`: "su zona de bienestar ocupa más de 1.300 metros cuadrados..." — a specific, checkable figure (`EVID_035`) |
| **claim** | A subjective or promotional assertion, not itself checkable | `CHUNK_091`: "the epitome of Mediterranean indulgence" — a superlative, not a fact (`EVID_039`) |
| **inference** | A conclusion that requires reasoning beyond the explicit text | `CHUNK_049`: central Salamanca location + luxury-design branding → "coherente con... parejas" — the document itself flags this as a drawn conclusion, not a stated fact (`EVID_017`) |
| **noise** | Genuine, sourced information that is unrelated or insufficiently useful for the Information Need at hand | `CHUNK_092` (Michelin/Condé Nast/Forbes awards) tagged against `IN_003/design` — real content, but not about design or romance (`EVID_040`) |

Claims and inferences are **never silently converted into evidence**. Every annotation records its type explicitly, and `data/report.py::generate_document_quality_audit` reports the type distribution so this distinction stays visible rather than getting flattened into a single "relevant/not relevant" score.

**What an `EvidenceAnnotation` is (and is not).** It is a reproducible, protocol-governed **judgment of the suitability of a chunk as evidence for an Information Need** — Ground Truth about the *controlled corpus*: "what evidence should be useful". It is **not** "the evidence an Answer Engine used", and it says nothing about the probability that an engine would use it. An answer can be compared *against* an annotation (reference alignment); agreeing with it does not show that the engine used it. (`docs/EPISTEMIC_CHARTER.md`, section 8.)

### Evidence must be observable

*(Here "observable" means **explicitly stated in the text** of a chunk. It is unrelated to the OBSERVED level of the Epistemic Charter, which concerns what can be measured about an Answer Engine.)*

An `evidence`-typed annotation must be traceable to *explicit* text — not to an abstract outcome the corpus never actually states. Concretely: `disconnection`, `romantic_atmosphere`, `couple_oriented`, `business`, `family_facilities`, `short_stay`, and `predictable_logistics` are never valid `EvidenceAnnotation.dimension` values (`data.validation.DIMENSIONS_BY_NEED` enforces this), because none of them is something a chunk can directly state — they are *outcomes*, established (if at all) only indirectly, through observable proxies. `IN_002`'s "disconnection" is never annotated directly; instead, `quiet_environment`, `wellness`, and `adults_oriented` annotations serve as its observable proxies, exactly as the brief specifies. No annotation in this dataset claims that any observable fact *proves* an abstract outcome — the closest any rationale gets is "coherente con" (consistent with), never "esto demuestra" (this proves).

### Evidence scope

*(Added in the v0.3.1 Ground Truth Audit.)* Every `EvidenceAnnotation` also carries `evidence_scope`, answering a question `evidence_type` alone cannot: **who or what is this text actually about?**

| Scope | Means | Example |
|---|---|---|
| `property` | The specific hotel itself | `EVID_035`: "su zona de bienestar ocupa más de 1.300 metros cuadrados" — Hotel Zeta's own spa |
| `brand` | The hotel chain/brand generally | `EVID_013`: "La marca está ampliamente asociada a viajes de negocios..." — Grupo Beta as a brand, not this property |
| `format` | A category/type of hotel, not any specific brand or property | `EVID_010`: "Los hoteles de formato aeropuerto de este tipo suelen ofrecer..." — airport hotels generally |
| `locality` | The destination/neighbourhood/city/island/airport area | `EVID_043`: "Santa Eulalia está generalmente asociada a un ambiente más tranquilo..." — the town, not the hotel |

**Property-level evidence is never inferred from brand or format evidence.** This is the audit's central correction: v0.3.0 tagged several format-level generalizations ("hotels of this type usually offer X") as if they were direct, property-confirmed facts. Four annotations were reclassified for exactly this reason — `EVID_005`, `EVID_010`, `EVID_053`, `EVID_054` — each now carries `evidence_scope: "format"` and is explicitly documented as *not* proving anything about the specific property.

### Evidence polarity

Alongside scope, `evidence_polarity` records whether the text asserts something **exists**, is **absent**, or is merely **typical** of its scope (brand/format/locality) without being confirmed for this instance:

- **`exists`** — explicit evidence something is present (`EVID_027`: "el propio sitio del hotel lista una piscina climatizada...")
- **`absent`** — explicit evidence something is *not* present (`EVID_011`: "No dispone de salas de reuniones dimensionadas para congresos...")
- **`typical`** — describes what generally holds for a brand/format/category/locality (`EVID_057`: "Playa d'en Bossa es una de las zonas costeras de Ibiza con mayor concentración de vida nocturna..." — a locality-level generalization)

**A modeling decision, documented rather than left implicit:** every annotation gets a polarity value, including `claim`, `inference`, and `noise` types — there is no "not applicable" option. Promotional claims (e.g. `EVID_022`, "the best brunch in the city") are coded `exists`, on the reading that a claim still asserts the presence of a (subjective, unverifiable) quality, rather than its absence or mere typicality. This keeps the schema simple; a future phase that needs a sharper claim/fact polarity distinction can add a field rather than overload this one.

**Structural rule (validated):** `evidence_polarity: "typical"` can never pair with `evidence_scope: "property"` — a `typical` statement is, by definition, about a brand, format, or locality in general, not a confirmed fact about one specific property. `validate_dataset`'s `invalid_scope_polarity_combination` rule enforces this; see the "Important" note in the audit brief ("*'Hotels of this type usually offer X' is not property-level existence evidence*"), which this rule operationalizes directly.

### The `adults_orientation` sub-structure

The audit distinguished two claims that v0.3.0 risked conflating:

```
adults_orientation
├── adults-oriented positioning   (a marketing/guest-profile framing)
└── adults-only restriction       (an explicit, enforceable age policy)
```

These are **not equivalent**, and this dataset does not claim they are. `EVID_038` (Hotel Zeta: *"El perfil de huésped 'adults-oriented' del hotel..."*) is positioning evidence only — its rationale now says so explicitly, and no annotation anywhere in this corpus asserts an "adults-only restriction" (an explicit age-restriction policy). This is implemented without adding a second `dimension` value: `dimension` stays `adults_oriented` for both flavors (preserving `InformationNeed.dimensions` unchanged, per this update's scope restriction), and the distinction lives in the annotation's `rationale` text and, going forward, would show up as a difference in `evidence_strength` (a stated policy would warrant `high`; a positioning framing warrants at most `medium`, as `EVID_038` now does). If a future phase needs to query this distinction structurally rather than read prose, that is the point at which a dedicated sub-dimension value would earn its complexity — not before.

### Annotation granularity

Where a chunk mixes promotional language with a concrete factual span, `evidence_text` may cover a **sub-span of the chunk**, not the whole sentence — `EvidenceAnnotation.evidence_text` was always validated as "traceable to (a substring of) the chunk's text," so this required no schema change, only applying it more precisely. `EVID_039`/`EVID_062` is the worked example: `CHUNK_091` reads *"Hotel Zeta es una propiedad '5-Star Grand Luxe'... posicionada como 'the epitome of Mediterranean indulgence', con vistas hacia Formentera y el casco antiguo de Ibiza."* v0.3.0 tagged the whole sentence `claim`. v0.3.1 splits it: `EVID_039` now covers only the superlative-laden portion (`claim`), and the new `EVID_062` covers just *"con vistas hacia Formentera y el casco antiguo de Ibiza"* (`evidence`, `property`, `exists`) — a concrete, checkable views claim that the promotional framing had been obscuring.

### Evidence quality hierarchy

```
Property-level explicit evidence      (strongest — about this hotel specifically)
Brand-level explicit evidence
Format-level evidence
Locality-level contextual evidence    (weakest — about the destination, not the hotel)
```

**This is an operational evidence hierarchy for this experiment, not a universal law of AI Search or a scientific ranking of truth.** A locality-level fact can be perfectly true and well-sourced; a property-level claim can be an unverified marketing line. What this hierarchy encodes is narrower and purely operational: **how directly a piece of text bears on the specific entity a future retrieval experiment will be asked to rank.** Property-level evidence answers the question a query actually asks ("does *this* hotel have X"); brand- and format-level evidence answer an adjacent, related question ("do hotels *like this one* usually have X"); locality-level evidence answers a different question again ("what is *the area around* this hotel usually like"). A retrieval or ranking experiment in a later phase is free to weight these differently — this dataset does not prescribe how, it only makes the distinction visible so that choice can be made deliberately instead of by accident (which is what v0.3.0 was doing before this audit).

### Relevance is not polarity

`EvidenceAnnotation.relevance` measures how **topically on-point** a chunk is to a (need, dimension) pair — not whether the finding is positive or negative for the entity. A hotel's own explicit statement that it lacks meeting rooms is `relevance: "high"` evidence for `meeting_facilities` (see `EVID_011`, Hotel Beta: *"No dispone de salas de reuniones dimensionadas para congresos..."*) — it directly and unambiguously answers the question the dimension asks, it just answers "no." Four such deliberate **negative-evidence** examples exist in the dataset (`EVID_011`, `EVID_023`, `EVID_057`, `EVID_058`), each with `relevance: "none"` reflecting that the entity fails that dimension, not that the text is off-topic. Determining *what to do* with a negative finding (down-rank, exclude, explain) is a decision for a later phase of the Lab's **controlled** ranking / Ground-Truth evaluation (older wording: "Ranking/Evidence-Selection"; it never referred to an Answer Engine stage) — this layer only records what the text says.

## Dimension hierarchy — mapping from the flat list

Every `InformationNeed.dimensions` entry from dataset v0.1.0 onward is **preserved untouched** — none were deleted or renamed in the underlying data. What changed is that each one is now classified as either **observable** (a valid `EvidenceAnnotation.dimension`) or an **abstract outcome** (kept as part of the need's semantic scope, but never directly annotated — see above). The full mapping, implemented as `data.validation.DIMENSIONS_BY_NEED`:

| Information Need | Existing dimension (unchanged string) | Status | Notes |
|---|---|---|---|
| IN_001 | `IFEMA_proximity` | observable | |
| IN_001 | `meeting_facilities` | observable | |
| IN_001 | `quiet_room` | observable | **NOT COVERED** — see Evidence Coverage classification below |
| IN_001 | `airport_access` | observable | |
| IN_001 | `business` | abstract outcome | umbrella served by the four dimensions above |
| IN_002 | `quiet_environment` | observable | |
| IN_002 | `wellness` | observable | now also covers what `spa` used to tag alone (see below) |
| IN_002 | `spa` | *(retired as a standalone tag)* | facts about spas are now tagged `wellness` — see "Consolidation" below |
| IN_002 | `adults_oriented` | observable | |
| IN_002 | `disconnection` | abstract outcome | served by the three observable dims above |
| IN_003 | `privacy` | observable | **PARTIALLY COVERED** — see Evidence Coverage classification below |
| IN_003 | `design` | observable | |
| IN_003 | `beachfront_or_scenic` | observable | |
| IN_003 | `romantic_atmosphere` | abstract outcome | served by privacy + design + beachfront_or_scenic |
| IN_003 | `couple_oriented` | abstract outcome | same as above — not independently observable in this corpus |
| IN_004 | `kids_club` | observable | |
| IN_004 | `pool` | observable | |
| IN_004 | `room_size` | observable | **PARTIALLY COVERED** — see Evidence Coverage classification below |
| IN_004 | `safety` | observable | **NOT COVERED** — see Evidence Coverage classification below |
| IN_004 | `family_facilities` | abstract outcome | umbrella served by the four dimensions above |
| IN_005 | `airport_proximity` | observable | |
| IN_005 | `shuttle_or_transfer` | observable | **PARTIALLY COVERED** — see Evidence Coverage classification below |
| IN_005 | `short_stay` | abstract outcome | served by the two observable dims above |
| IN_005 | `predictable_logistics` | abstract outcome | same as above |

**Consolidation note (the one true renormalization):** `IN_002`'s originally-separate `spa` dimension is not deleted from `InformationNeed.dimensions` (it's still there), but no `EvidenceAnnotation` targets it directly — spa-related facts (e.g. `EVID_035`, `EVID_044`) are tagged `wellness` instead, matching the brief's own worked hierarchy (`wellness → spa, treatments, yoga, meditation` as *criteria of* wellness, not siblings of it). This is the only place an existing dimension's tagging role changed; everywhere else, the flat and hierarchical vocabularies use identical strings.

## Evidence criteria

What counts as evidence for each observable dimension — the criteria an annotator (human or, in a later phase, a system) checks a chunk against before assigning `evidence_type: "evidence"`:

| Need | Dimension | Criteria | Source |
|---|---|---|---|
| IN_001 | IFEMA_proximity | Explicit distance, location, or travel relationship to IFEMA | given in brief |
| IN_001 | meeting_facilities | Explicit meeting/event/conference facilities | given in brief |
| IN_001 | quiet_room | Explicit statement about room quietness, soundproofing, or noise conditions | engineer's extension |
| IN_001 | airport_access | Explicit distance, location, or transport relationship to an airport | engineer's extension |
| IN_002 | quiet_environment | Explicit rural/secluded location; explicit distance from nightlife; explicit quiet zone; explicit acoustic/noise conditions | given in brief |
| IN_002 | wellness | Explicit spa facility; explicit wellness treatment; explicit yoga activity; explicit meditation activity | given in brief |
| IN_002 | adults_oriented | Explicit adults-only or age-restriction statement | given in brief |
| IN_003 | privacy | Explicit statement of privacy, discretion, seclusion, or restricted access to an area/room | engineer's extension |
| IN_003 | design | Explicit named designer/architect, or explicit description of a distinctive interior/architectural design | engineer's extension |
| IN_003 | beachfront_or_scenic | Explicit beachfront, waterfront, or scenic-view location stated | engineer's extension |
| IN_004 | kids_club | Explicit children's club or supervised kids' activity programme | engineer's extension |
| IN_004 | pool | Explicit pool facility (including specific hours/access rules) | engineer's extension |
| IN_004 | room_size | Explicit room capacity (guest count) or category supporting a family group | engineer's extension |
| IN_004 | safety | Explicit safety-related facility or policy (e.g. supervised area, access hours) | engineer's extension |
| IN_005 | airport_proximity | Explicit distance/location/travel relationship to an airport | given in brief |
| IN_005 | shuttle_or_transfer | Explicit shuttle, transfer, or transport-coordination service mentioned | engineer's extension |

Per the brief's own instruction: **category, brand positioning, or luxury level alone never satisfies a criterion.** `EVID_013` ("La marca está ampliamente asociada a viajes de negocios...") is a textbook example of brand positioning that does *not* meet the `meeting_facilities` criterion — it is tagged `claim`, not `evidence`, for exactly that reason.

## Suitability vs. retrieval-relevance ground truth

Dataset v0.3.0 has **two distinct, deliberately non-overlapping ground-truth layers**, and neither replaces the other:

| | `RelevanceLabel` (v0.2.0+) | `EvidenceAnnotation` (v0.3.0+) |
|---|---|---|
| Granularity | Entity × Information Need (one score) | Chunk × Information Need × dimension (many per entity) |
| What it answers | "Overall, how well does this hotel fit this need?" | "What, specifically, in the text supports or contradicts one dimension of that need?" |
| Basis | Researcher's holistic judgment (`basis: "derived_label"`) | Researcher's per-passage classification (evidence/claim/inference/noise) |
| Used for | Suitability ranking ground truth (§17/§18 balance checks) | Ground truth for the Lab's **controlled** retrieval evaluation — which passages a controlled retriever *should* surface, because they are suitable evidence for the need (a judgment about the controlled corpus, not what any Answer Engine used; "evidence-selection" in older text meant this, not an engine stage) |

`relevance_labels.jsonl` was **not modified, reinterpreted, or overwritten** by this update — all 50 rows and their scores are byte-identical to v0.2.0. A future retrieval experiment should not assume the two layers always agree in spirit: e.g. `HOTEL_005` scores `2` (relevant) for `IN_004` overall (`REL_024`), but its evidence-grade support is concentrated in `pool` (`EVID_027`, `EVID_028`) while `kids_club` for the same entity only reaches `inference` strength (`EVID_029`, `EVID_033`) — the entity-level label is a holistic summary, not an average of the dimension-level evidence.

## Evidence Coverage classification

*(Added in the v0.3.2 Ground Truth Freeze Review.)* `data.validation.classify_evidence_coverage(dataset)` classifies every (`InformationNeed`, observable dimension) pair into exactly one of three states, based on the `EvidenceAnnotation` rows that target it:

| State | Meaning | Condition |
|---|---|---|
| **COVERED** | At least one clear, observable, evidence-grade annotation exists for this dimension. | ≥1 annotation with `evidence_type: "evidence"` and `evidence_strength` in `{high, medium}` |
| **PARTIALLY COVERED** | Some related signal exists, but it is incomplete, indirect, or too weak to call evidence-grade. | Not `covered`, but ≥1 annotation with `evidence_type: "evidence"` (any strength) or `evidence_type: "inference"` |
| **NOT COVERED** | The corpus currently lacks sufficient evidence-grade support for this dimension. | No `evidence`- or `inference`-typed annotation exists for this pair at all |

This function is deliberately **not** part of `validate_dataset()`'s pass/fail issue list. `not_covered` is an accepted, documented property of this experimental corpus — not a validation defect for the dataset to be "fixed" out of. It is pure reporting, consumed by `data.report.generate_document_quality_audit` and by the `research/audit.html` and `research/information-needs.html` pages.

### Corpus absence is not real-world absence

**`NOT COVERED` does not mean "this hotel doesn't have that characteristic."** It means: *the experimental corpus, as currently built from public sources, does not contain sufficient evidence-grade text about it.* Likewise, absence of a document in this corpus is **not** absence from the index or reach of any Answer Engine: the corpus is a captured representation of public sources, never the engine's index. A hotel may well have quiet rooms or a strong safety policy — this dataset simply never sourced a document that says so explicitly. The distinction matters because this is an **experimental corpus built from public sources**, not an exhaustive profile of each hotel: it does not necessarily represent all available information about any property, and absence of evidence in the corpus must never be read, cited, or reported as evidence of absence in the real hotel. This same caveat applies to `PARTIALLY COVERED`: a weak or indirect signal in the corpus says nothing about how strong the real-world signal actually is.

Per the Ground Truth Freeze Review, this is a **closed, frozen classification** — the five gap dimensions above (`IN_001/quiet_room`, `IN_003/privacy`, `IN_004/room_size`, `IN_004/safety`, `IN_005/shuttle_or_transfer`) are preserved exactly as found by the audit. No source was searched for automatically, no document/chunk/annotation was added, and no `RelevanceLabel` was changed, in order to eliminate a gap or "improve" the dataset's apparent balance. A gap is a finding, not a defect to be quietly patched before anyone reviews the corpus.

## Future: Controlled Retrieval Evaluation (conceptual only, not implemented)

*(Added in the v0.3.2 Ground Truth Freeze Review, to prepare for a later, independent phase — "A3.8 — Retrieval Evaluation." Nothing in this section is implemented: no BM25, dense, hybrid, or any other retrieval exists anywhere in this repository. This is a conceptual boundary only, so the next phase starts from a shared, unambiguous definition of what it is measuring. **Clarified 2026-10-05:** "the system" below is the Lab's own **controlled retriever** (pipeline B of `docs/EPISTEMIC_CHARTER.md`). It is never an Answer Engine, whose internal retrieval is unobservable; results of this evaluation describe **our** retriever and are not evidence about any engine's mechanism.)*

Controlled Retrieval Evaluation, when it is eventually built, will answer a narrower and more mechanical question than the one this dataset's ground truth might suggest at first glance:

> **Given an Information Need and a Query, did the Lab's controlled retriever retrieve the evidence that is suitable for that need (the evidence the Ground Truth marks as useful)?**

This is explicitly **not** the same question as:

> ~~Is this hotel good for this need?~~

The second question is what `RelevanceLabel` (entity-level suitability) answers, and it is a Recommendation-Eligibility-style question, evaluated at the entity level. The first question is a Retrieval-Evaluation question, evaluated at the chunk level, and its reference (ground truth) will be `EvidenceAnnotation`, not `RelevanceLabel`. Concretely: a future Retrieval Evaluation run should score a retriever by whether it surfaces the chunks this dataset has annotated as `evidence`-typed (and, likely, evidence-grade — see "Evidence Coverage classification" above) for the (need, dimension) pairs a query touches — never by whether it surfaces highly-`RelevanceLabel`-scored entities. The two layers stay independent for exactly this reason (see "Suitability vs. retrieval-relevance ground truth" above); collapsing them would let a retriever "pass" by matching an entity's overall reputation instead of actually retrieving the supporting text.

**No metric is implemented or specified yet.** This section deliberately stops short of defining Precision, Recall, MRR, nDCG, or any other retrieval metric, and stops short of specifying how a `not_covered` (need, dimension) pair should be scored (excluded from the metric? scored as an automatic miss? that is a Phase-2-design decision, not a Phase-1 one). Only the conceptual separation — evidence, not relevance, is the reference; retrieval quality, not entity suitability, is what is being measured — is fixed by this Ground Truth Freeze.

## Document quality audit

`data.report.generate_document_quality_audit` (also runnable via `python -m data.report`) reports, without deleting or hiding anything:

- **Verification-level distribution:** of 60 documents, 24 are `verified_official_site`, 18 `partially_verified` (brand-level, not property-specific), 18 `public_knowledge_conservative` (official page could not be fetched) — 36/60 total are not confirmed against the property's own page. This was already tracked per-document since v0.2.0; this report is the first place it's surfaced in aggregate.
- **Evidence-type distribution:** of 62 annotations, 29 `evidence`, 12 `claim`, 10 `inference`, 11 `noise` (run the report for current exact counts).
- **Per-(need, dimension) Evidence Coverage** — see "Evidence Coverage classification" below for the full three-state (`covered` / `partially_covered` / `not_covered`) model. As of dataset v0.3.2, 11 of the 16 observable (need, dimension) pairs are `covered`, 3 are `partially_covered`, and 2 are `not_covered`:
  - `IN_001 / quiet_room` — **not_covered**. **Zero** annotations of any type. No chunk in this corpus states anything about in-room acoustic conditions.
  - `IN_004 / safety` — **not_covered**. **Zero** annotations of any type.
  - `IN_003 / privacy` — **partially_covered**. 4 annotations exist, all `inference`, zero `evidence`-grade. Every privacy judgment in this corpus is derived from combining other facts, never stated directly.
  - `IN_004 / room_size` — **partially_covered**. 2 annotations exist, at most `inference`/low-strength `evidence` — not enough to call this dimension evidence-grade for any entity.
  - `IN_005 / shuttle_or_transfer` — **partially_covered**. 2 annotations exist, but the one `evidence`-typed one is `strength: "low"` (hedged, property-unconfirmed) — no medium/high-strength evidence.

These are **corpus limitations to design around in Phase 2+, not defects to silently patch here.** Per the Ground Truth Freeze Review, these five gaps are frozen as-is: no document, chunk, or annotation has been added to eliminate them, and none should be added later just to turn a `not_covered` or `partially_covered` result into `covered`. A retrieval evaluation targeting `quiet_room` or `safety` specifically would currently have no positive examples to test against; this is exactly the kind of gap the audit exists to surface before that experiment is designed, not after it fails.

**Known chunking artifact:** `CHUNK_136`/`CHUNK_137` (Hotel Theta, dining) were split mid-quotation by the v0.2.0 sentence-splitting script, because it treated the ellipsis inside `'creative cocktails ...'` as a sentence boundary. `EVID_052` annotates `CHUNK_136` as `noise` and notes this in its rationale; the chunk is otherwise unmodified per this update's scope restriction (chunks are explicitly not to be changed here).

Generic illustration (from the Phase 1 brief, not the corpus):

| Weak (claim) | Strong (observable evidence) |
|---|---|
| "An exceptional experience." | "800 metres from IFEMA." |
| "The perfect hotel." | "Meeting rooms are available." |
| "A unique stay." | "Soundproof rooms are available." |

**From the actual Phase 1 corpus** (`data/documents/documents.jsonl`), the same distinction shows up inside single documents, by design:

- `DOC_002` mixes an observable-style claim ("El hotel se encuentra contiguo al recinto de IFEMA - Feria de Madrid...") with a comparative-but-unverifiable one ("...a corta distancia en coche" — "short distance" is not a checkable quantity the way a stated one would be).
- `DOC_007` is almost entirely positioning language ("El hotel enfatiza la privacidad y el confort...") rather than observable fact — this is realistic: not every document in a real corpus carries strong evidence, and Phase 1's corpus does not pretend otherwise.

### Real entities and factual conservatism

Phase 1 forbids the *system* from scraping or live-crawling (see `docs/architecture.md`, "What is explicitly NOT implemented yet" — `validate_dataset()` never makes a network call, per the Dataset Acceptance Criteria §3, S3). That is a constraint on the pipeline's runtime behavior, not on how the implementing engineer sourced the manually curated content in the first place. Dataset v0.2.0 uses one-time, manual research (fetching each hotel's own site where accessible) specifically to satisfy the acceptance criteria's stricter provenance rule (§3, S1: *"Claude Code must NOT invent hotel attributes. If a fact cannot be traced to the declared source, it must not be included as factual dataset content."*).

Every `Document.metadata.content_status` records exactly how that document was sourced:

| `content_status` | Meaning | Count (v0.2.0) |
|---|---|---|
| `verified_official_site` | Fetched successfully; content paraphrases or quotes facts the page actually states | 24 documents (`HOTEL_004`, `HOTEL_005`, `HOTEL_006`, `HOTEL_008`) |
| `partially_verified` | Page fetched successfully, but was brand-level/generic rather than property-specific, or omitted a detail this dataset would otherwise want | 18 documents (`HOTEL_003`, `HOTEL_007`, `HOTEL_010`) |
| `public_knowledge_conservative` | The official page could not be fetched (bot-blocked or not found); content uses only stable, low-risk public knowledge about the property (city, general positioning) and explicitly avoids inventing specific unverifiable numbers | 18 documents (`HOTEL_001`, `HOTEL_002`, `HOTEL_009`) |

For the 18 `public_knowledge_conservative` documents in particular: no specific numeric claim (a distance in metres, a room count, a price) is asserted — where a document needs to say something about, say, room categories, it says so at the level of "typical of this hotel format" rather than guessing a number. This is the same conservatism principle the original Phase 1 draft used for the whole dataset; v0.2.0 narrows it to only the entities that resisted verification, and replaces it with real cited facts everywhere verification succeeded. `Document.url` records the actual page fetched (or, for `public_knowledge_conservative` documents, the real, known URL that returned an access error rather than a guessed one).

**Before this dataset is used for anything beyond exercising the data model, validation logic, and acceptance-criteria compliance** — e.g. before it backs any claim in a report, demo, or Phase 2+ experiment result — the 18 `public_knowledge_conservative` documents in particular should be re-verified (the fetch failures were bot-blocking / redirects, not necessarily permanent), and every `partially_verified` document's gaps should be filled from the actual property page rather than the brand-level page this dataset had to fall back on. This is a known, explicit limitation, not an oversight (see the repository root README, "Current Limitations").

## Chunking strategy

Chunk boundaries are **sentence boundaries**, decided manually per document (see `docs/architecture.md` — no automatic chunker exists in Phase 1). Concretely: `Document.content` is written as 3–4 complete sentences, and each sentence becomes exactly one `Chunk`, in order (`Chunk.metadata.position`). This satisfies the Dataset Acceptance Criteria §14 requirement directly:

- **Semantic coherence** — a sentence is, by construction, a complete proposition; chunk boundaries never fall mid-clause (contrast the acceptance criteria's "Bad" example of splitting "Located just" / "800 metres from" / "IFEMA and..." — that pattern cannot occur here because chunks are never shorter than one full sentence).
- **Independent interpretability** — every chunk in `data/chunks/chunks.jsonl` reads as a complete statement on its own, e.g. `CHUNK_001`: *"Hotel Alfa forma parte del grupo Grupo Alfa y se posiciona como un hotel de negocios contiguo al recinto de IFEMA - Feria de Madrid."* — a reader does not need the rest of the document to understand what this chunk claims.
- **`document_id` / `entity_id` retention** — enforced structurally by the `Chunk` model and checked by `validate_dataset`'s `entity_consistency` rule (see `docs/data-model.md`).
- **Minimum count** — every document yields ≥3 chunks (acceptance criteria §1/§14); dataset v0.2.0 ships 181 chunks across 60 documents (min 3, mean 3.02, max 4 per document — see the statistics report, `src/data/report.py`).

This is a manual decision the implementing engineer made once, not a general chunking algorithm — Phase 2+ may need a different, content-aware chunking strategy for longer or differently structured source material, at which point this sentence-per-chunk rule should be revisited rather than assumed to generalize.

## Ground truth vs. derived label

The Dataset Acceptance Criteria (§19) require Phase 1 to keep two kinds of fact visibly separate:

- **Ground truth** — what a document *explicitly states*. In this dataset, ground truth lives as **prose inside `Document.content`** (e.g. `DOC_034` states the wellness area is "más de 1.300 metros cuadrados"). Phase 1 does not extract this into structured booleans (`meeting_rooms: true`) — that extraction is explicitly Phase 4 (Evidence)'s job, per `docs/architecture.md`. Attempting it here would mean building a piece of the later Ground-Truth Evidence evaluation inside a "data foundation" phase. (Older wording: "Evidence Selection"; it meant the Lab's own later phase, never an Answer Engine stage.)
- **Derived label** — a **researcher's summary judgment**, synthesizing across a whole entity's documents to say how well it fits a need overall. This is exactly what `RelevanceLabel` is (see `docs/data-model.md`): every record's `basis` field is hardcoded to the literal string `"derived_label"` so it can never be mistaken for an extracted fact, and every record's `rationale` field names the specific document(s) the judgment draws on — so a derived label is *traceable back to* ground truth, without *being* ground truth.

## Relevance labels (0–3 scale)

*(Clarified 2026-10-05.)* Every relevance notion in this Lab is **relevance/suitability within the controlled corpus** with respect to an Information Need — conceptually **corpus-derived relevance**. None of them is the internal relevance of an Answer Engine, a probability of retrieval or recommendation, a "best" entity, or commercial importance. This `RelevanceLabel` is a researcher's entity-level **suitability judgment** (frozen in Hospitality v0.3.2); it is not an eligibility to be recommended by any engine. The 0–3 scale is unchanged.

Per acceptance criteria §20, the scale used throughout `data/relevance_labels/relevance_labels.jsonl` is:

| Score | Meaning | Criterion used when assigning it |
|---|---|---|
| 0 | Irrelevant | Wrong city/context for the need, or the entity's positioning directly conflicts with it (e.g. an adults-only hotel scored 0 for the family need) |
| 1 | Weakly relevant | Plausible but unsupported by any document — the fit is inferred from general category/location, not from stated content |
| 2 | Relevant | At least one document states content that materially supports the need, even if it isn't the entity's primary positioning |
| 3 | Highly relevant | The entity's core positioning, backed by a dedicated document on that exact theme, directly matches the need |

## Distributed evidence

Real corpora do not cover every subject equally, and Phase 1's v0.2.0 corpus reflects that in relevance rather than in raw document counts (every entity gets the same 6-document scaffolding — see acceptance criteria §4). Two mechanisms carry "unevenness" instead:

**Relevance-score contrast per entity.** Every entity scores 0 for at least one Information Need and ≥2 for at least another (`tests/test_dataset_integrity.py::test_dataset_has_uneven_evidence_coverage_by_design` checks this directly) — e.g. `HOTEL_006` (Hotel Zeta) scores 3 for relaxation but 0 for business and airport-convenience; `HOTEL_010` (Hotel Lambda) is a deliberate near-mismatch for relaxation (score 1) precisely because its own brand material foregrounds nightlife.

**Document-level spread within a "strong" entity.** For `HOTEL_001` (Hotel Alfa, score 3 for the business need), the supporting evidence is not concentrated in one document: `DOC_002` (location) states IFEMA/airport proximity, `DOC_005` (business) states the meeting/event space, and `DOC_001` (general) states the overall business positioning — three different documents, each contributing part of the picture. `validate_dataset`'s `distributed_evidence` rule checks a **structural proxy** for this across the whole dataset: for ≥50% of entities, no single document may hold more than half of that entity's total chunks. This is a proxy, not a semantic "is this chunk actually evidence for need X" measurement — Phase 1 has no formal Evidence model to make that measurement with (see `docs/architecture.md`); it is the closest thing measurable from document/chunk structure alone.

## Negative evidence / irrelevant content

Per acceptance criteria §13, every entity carries at least one document whose content is legitimate but low-relevance to all five Information Needs — tagged with a theme from `{dining, local_attractions, hotel_history, brand_identity}` (`validate_dataset`'s `negative_evidence_presence` rule checks this). For example, `DOC_036` (Hotel Zeta's Michelin-starred restaurant) is genuine, sourced content, but it doesn't move the needle on any of the business, relaxation, romantic, family, or airport-convenience needs modelled here — a future retrieval experiment should learn to *not* over-weight this kind of content just because it's present and well-written.

## What automated validation can and cannot check

Two acceptance-criteria checks (§8, Q1 and Q2) ask whether queries assigned to the same need are "semantically aligned" and "linguistically different." `validate_dataset` only checks Q2, and only as a **lexical heuristic** (token-overlap/Jaccard similarity above a threshold gets flagged as "possibly too similar") — it has no semantic model of meaning, so it cannot actually confirm Q1 (that two queries express the *same* need) or fully confirm Q2 (two queries can share almost no words and still be near-duplicates in meaning, or vice versa). Q3 (no query should name a specific entity) **is** fully and exactly checked — that one is a literal substring test, not a heuristic. Semantic equivalence (Q1) is deliberately established through the **manual semantic audit** above, not claimed as an automatically-solved NLP problem — per the Query Dataset Methodological Correction brief's own instruction not to "create a simplistic keyword-overlap validator and call it semantic equivalence."

What `validate_dataset` *does* fully and exactly check, as **structural preconditions** for the controlled-variation design (not as proof of semantic equivalence itself): exactly 3 queries per need (`exact_queries_per_need`), every query in Spanish (`query_language_controlled`), and identical `context` within each need's query group (`query_context_controlled`). These three checks guarantee the experiment is *set up* correctly; they say nothing about whether the three query texts are actually good paraphrases of each other — that judgment is what the manual audit table is for.

## Controlled experimentation, and what Phase 1 has *not* shown

Phase 1 ships no experiment runner and no results — `experiments/` and `results/` are empty on purpose (Phase 7 and 8 respectively). Two things Phase 1 explicitly has **not** demonstrated, stated plainly so nobody mistakes dataset construction for empirical findings:

- It has **not** shown that any hotel is or isn't observably present in any real Answer Engine's answers. No controlled retrieval has run and no Answer Engine has been queried.
- It has **not** validated that the chosen Information Needs, dimensions, or evidence classification actually predict real-world Mention/Citation/Recommendation outcomes. That validation is the job of Phase 7/8, against real experiments.

## Observation vs. hypothesis

Everywhere in this project's documentation, a fact about the *code or data as it exists* (an observation — "this dataset has 27 documents") should be kept distinct from a belief about what *will* happen once controlled retrieval/ranking exist or once an Answer Engine is observed (a hypothesis — "hotels with sparser coverage will be cited less often"). Phase 1 only produces observations. The research question at the top of this document is a hypothesis the whole project exists to test; Phase 1 does not test it.

**Three levels, not two (Epistemic Charter, section 4).** Since 2026-10-05 the observation/hypothesis distinction is refined into **OBSERVED** (subtypes: corpus, judged, controlled-lab, engine), **INFERRED** (always "possible / potential / hypothesis") and **UNOBSERVABLE / UNKNOWN** (the internals of an Answer Engine, never asserted as fact). Every conclusion must be classifiable as exactly one of them; one that cannot be classified is not a conclusion. Two corollaries: absence of a citation is not absence of retrieval, and absence of a mention is neither absence of evidence nor a retrieval failure.

## Dataset registry, versioning and preservation

*(Added in Step 1 of the v0.3.2 → v0.4.0 transition. Structure only: no Financial Services data exists yet.)*

The lab holds several datasets side by side. Each lives in its own directory, `data/<domain>/v<version>/`, with the same inner layout the lab always used (`entities/entities.jsonl`, `documents/documents.jsonl`, …) plus a **`dataset.json` manifest**:

```text
data/
├── hospitality/v0.3.2/            FROZEN — hospitality_es_hotels@0.3.2   (+ MANIFEST.sha256)
└── financial_services/v0.4.0/     DRAFT  — financial_services_es_retail_banking@0.4.0   (manifest only, no records)
```

- **Identity.** A dataset is identified unambiguously as `dataset_id@version`. There is no single global dataset version any more (the old `DATASET_VERSION` constant in `src/config/settings.py` was removed): every future experiment must cite `dataset_id@version` and its corpus snapshot.
- **The manifest** declares what used to be hard-coded in `src/data/validation.py` for hospitality: validation thresholds, ID patterns, tangential themes and the observable dimensions per Information Need — plus `status` (`draft` | `frozen`), `chunking_policy`, `annotation_basis`, `as_of` and `require_document_provenance`. `validate_dataset()` reads them from the dataset's own manifest, so adding a domain needs no change to validation code, and a frozen dataset validates exactly as it did when it was frozen. (Only a hand-built in-memory dataset with no manifest falls back to the historical Hospitality v0.3.2 manifest; real datasets always carry their own.)
- **Preservation of v0.3.2.** Hospitality v0.3.2 is the frozen historical baseline and experimental reference. It is protected four ways: (1) the annotated git tag `dataset-hospitality-v0.3.2-frozen` on commit `7a56b80`; (2) `data/hospitality/v0.3.2/MANIFEST.sha256`, the sha256 of every file, checked by `python -m data.integrity verify <dir>` and by the test suite; (3) the same hashes hard-coded in `tests/hospitality_baseline.py`, copied from the tag, so changing a data file *and* regenerating the manifest still fails the tests; (4) `.gitattributes` marks `data/**` as `-text`, so no line-ending conversion can ever change a hashed byte. The data files were moved with `git mv` (history intact) and are byte-identical to commit `7a56b80`. `python -m data.integrity write` refuses to overwrite an existing manifest.
- **Generated sites.** `research/<domain>-v<version>/` holds one generated site per dataset version; `research/index.html` is a generated chooser. The frozen site is a committed snapshot, and `python -m research.build` refuses to overwrite it without `--allow-frozen`.
- **Versioning policy (per dataset).** Bump a dataset's version whenever its records change in a way that could alter an experiment's outcome; a frozen dataset is never edited — a correction is a new version in a new directory.

### Annotation provenance

**Rule: provenance is recorded only where it is documented, and never inferred.** The vocabulary is `human`, `llm_drafted`, `llm_drafted_human_reviewed` and **`not_recorded`** — an honest "unknown", which is neither a claim of human authorship nor of LLM authorship.

**What is recorded for Hospitality v0.3.2** (in its `dataset.json`; the data files themselves are byte-frozen):

| Layer | Provenance | Basis for the statement |
|---|---|---|
| `EvidenceAnnotation`s (62) | `llm_drafted_human_reviewed` | The project owner's declaration: Claude Code drafted them and the owner then reviewed them. They must not be presented as exclusively human-authored. |
| Entities, documents, chunks, Information Needs, queries, relevance labels | **`not_recorded`** | No document in this repository establishes who drafted them or how they were reviewed. It may well be the same process, but that is an inference, and it is not recorded as fact. |

**Limitation, stated plainly.** Even the annotations' provenance rests on the owner's declaration, not on a record kept in the repository at the time: the dataset's own historical documentation never says it (and in places says the opposite, see below). An optional per-annotation `annotation_basis` field exists for datasets that record provenance record by record (a per-annotation value overrides the manifest's); a layer-level `record_provenance` exists for the other layers. Financial Services v0.4.0 is expected to record provenance as it is built, rather than reconstructing it afterwards.

**Passages of the existing documentation that contradict the annotation provenance** are left exactly as they were: they are historical text, not edited to look retrospectively more rigorous (or less) than they were. This section is the current clarification, and supersedes them where they conflict: `docs/methodology.md` — the "Researcher's per-passage classification" cell in the "Suitability vs. retrieval-relevance" table; "a researcher's summary judgment" (Ground truth vs. derived label); "performed once by the implementing engineer" (Manual semantic audit); "one-time, manual research by the implementing engineer" (Real entities and factual conservatism); "a manual decision the implementing engineer made once" (Chunking strategy); "A manual review of all 61 v0.3.0 evidence annotations" and "a human classification against the documented criteria table" (v0.3.1 and v0.3.0 changelog entries). `docs/data-model.md` — "split by hand", "a researcher judgment". `docs/architecture.md` — "researcher-derived judgments". `src/data/models.py` — the `RelevanceLabel` and `EvidenceAnnotation` docstrings ("researcher-derived", "manually-authored"). `README.md`/`README.es.md` — "manually curated". The same passages equally leave the provenance of the relevance labels, the corpus text and the chunking undocumented, which is why those layers are `not_recorded`, not assumed.

### Entity role (subject vs source)

`Entity.role` is `subject` (the default; every entity of v0.3.2) or `source`. A **subject** is something an Answer Engine could mention, cite or recommend and is the only kind that receives `RelevanceLabel`s and counts toward the per-subject balance rules. A **source** entity represents the *function* of a document-owning body — a regulator or sector publisher — for documents that do not legitimately belong to one concrete subject. Documents are **never** attached to an artificial or unrelated subject entity to make them fit (a regulator's publication is never filed under a bank). Validation enforces this: a `REGULATORY_PUBLIC` document must belong to a `source` entity, an `OFFICIAL` document must not, and a `RelevanceLabel` may not target a `source` entity.

### Evidence scope and polarity in Financial Services (v0.4.0 extension)

Nothing is renamed, to preserve comparability with v0.3.2.

| Scope | Meaning in Hospitality (v0.3.2) | Meaning in Financial Services (v0.4.0) |
|---|---|---|
| `property` | the specific hotel | the **entity itself** (the bank) — kept for conceptual compatibility, despite the hotel-flavoured name |
| `brand` | the chain/brand | the group/brand generally |
| `format` | a category of hotel | a category of provider |
| `locality` | the destination/area | a place (city, region, branch area) |
| `product` *(new)* | — | **one specific product** (e.g. a given account); a statement about it is not a statement about the whole bank |
| `sector` *(new)* | — | the market/sector or its regulation, about no single entity |

`evidence_polarity` gains **`conditional`**: the text asserts that something exists only under stated conditions ("free if you domicile your payroll"). Rule **"conditional ≠ exists"**, the analogue of "typical ≠ exists": an unconditional presence claim must never be inferred from a conditional one. `typical` remains invalid with `property`, and — new — with `product` as well (a statement about one specific product cannot be a generalisation). `conditional` is valid with every scope. The Evidence model of this lab is its own; it is **not** a copy of Agentic_SEO's (whose `nature`/`origin`/`supports-contradicts-neutral` axes are different — a documented discrepancy, not unified).

### Chunking policy (per dataset)

`chunking_policy` in the manifest states how a dataset's documents were split. Hospitality v0.3.2: `sentence_per_chunk` (see "Chunking strategy"). Financial Services v0.4.0: **`condition_complete`** — a chunk must keep everything needed to interpret its claim correctly: the claim itself, its conditions, restrictions, exceptions, eligibility, temporal validity, amounts and requirements. "Cuenta sin comisión si domicilias la nómina de al menos X €" is one unit and must stay retrievable as one unit; sentence-per-chunk is not the default there, because splitting a claim from its qualifier produces misleading evidence.

### Document capture provenance and temporal state (v0.4.0)

Every document can carry `source_class` (`OFFICIAL` | `REGULATORY_PUBLIC` | `EXTERNAL`), `source_authority` (`primary_issuer` | `primary_regulator` | `secondary_editorial` | `commercial_aggregator`), `url`, `retrieved_at` (capture date), `content_sha256`, `published_at`, `valid_from`/`valid_until` (only when the document states them) and `document_status` (`current` | `superseded` | `unknown`). These are optional in the model so v0.3.2 loads unchanged; a manifest with `require_document_provenance: true` (Financial Services) makes `source_class`, `source_authority`, `retrieved_at` and `content_sha256` mandatory. An `EXTERNAL` source is never assumed to carry the authority of an official or regulatory one, and `source_authority` is an *operational* label for this experiment, not a ranking of truth.

### Entity-mention detection (query entity bias)

*(Corrected in the v0.4.0 specification closure; a change to the validation **mechanism**, not to any historical data.)* Queries must not name an entity (acceptance criteria §8, Q3). The original check was `entity_name.lower() in query.lower()`, a substring test: for an entity named `NOVA` it flagged any query containing "novedades". `data.validation.find_entity_mentions` now matches **whole tokens** over each entity's `name`, `public_name` and `aliases`:

- case- and accent-insensitive;
- punctuation, quotes, hyphens, apostrophes and repeated whitespace are separators (`NOVA.`, `"NOVA"`, `(NOVA)`, `NOVA-Direct` match);
- a multi-word name matches only as a contiguous run of whole tokens (`Banco Toledo`); an interrupted run does not match;
- a name never matches inside a longer word (`NOVA` is not in `novedades`);
- legitimate variants (`NOVA Direct`, `Open Web`) must be listed as `aliases` — a partial mention that is not listed is **not** detected, a documented limitation that dataset construction addresses by reviewing aliases before freeze;
- a name that is also an ordinary word or place (`Toledo`) is flagged and left to human review.

Frozen Hospitality v0.3.2 validates exactly as before (0 issues). Tests: `tests/test_entity_bias.py`.

### LEGACY BASELINE INCONSISTENCY (v0.3.2 `relevance` coding)

`EvidenceAnnotation.relevance` is documented (see "Relevance is not polarity") as topical on-pointness, not polarity or the entity's fit. Five frozen v0.3.2 annotations contradict that: **`EVID_011`, `EVID_023`, `EVID_055`, `EVID_057`, `EVID_058`** — 5 of 62 annotations, all `evidence_type = evidence` (5 of the 29 evidence rows), all coded **`relevance = "none"`**, although each is an explicit, on-topic statement (three have polarity `absent`, one `typical`, one `exists`). `none` in these rows encodes the entity's fit or a non-attribution, not topical relevance. (The other 11 `none` rows are `noise`, which is legitimate. The "Relevance is not polarity" paragraph is itself inconsistent with the data: it describes `EVID_011` as `relevance: "high"` and lists four rows as `none`.)

**The baseline is not corrected**, retroactively or otherwise: it is frozen byte-for-byte, and the historical text above is left as written. Any analysis that compares or pools `relevance` across v0.3.2 and v0.4.0 must exclude or flag these five rows. **v0.4.0 uses the corrected, strict semantics**: `relevance = none` is valid only for `noise`. This is enforced by validation (`relevance_polarity_conflation`), switched on by the manifest setting `relevance_semantics = "strict_topical"` (the frozen baseline keeps the default `legacy_v0_3`, so its validation is unchanged), and protected by `tests/test_relevance_semantics.py`, which asserts the five legacy ids exactly and that the Financial Services manifest declares strict semantics.

### Entity × Information Need relevance is derived (Financial Services)

For Financial Services v0.4.0 the entity × need relevance is **derived**, not stored (manifest `entity_level_relevance = "derived"`; validation rejects stored `RelevanceLabel`s in such a dataset). Chunk, document and entity relevance are functions of the stored `EvidenceAnnotation`s, so three independent layers cannot contradict one another; the formal rule is in `docs/financial_services/FINANCIAL_SERVICES_GROUND_TRUTH_SPECIFICATION_v0.4.0.md`, section 14. Hospitality v0.3.2 keeps its stored labels, unchanged. Conceptually these derived values are **corpus-derived relevance** (chunk grade `g`, document relevance `D`, entity support `S`): relevance/suitability within the controlled corpus, never an Answer Engine's internal relevance or a probability of retrieval or recommendation. `S` measures availability of evidence in the corpus, not expected participation (`docs/EPISTEMIC_CHARTER.md`, section 8).

### Financial Services Ground Truth Specification v0.4.0

The full methodological specification of the Financial Services dataset is `docs/financial_services/FINANCIAL_SERVICES_GROUND_TRUTH_SPECIFICATION_v0.4.0.md` (status **REVIEWABLE**). It closes, before any data exists: derived entity × need relevance (D-6) and its deterministic derivation of chunk grade, document relevance and entity support (D-7; only the annotations whose attributed subject is the entity contribute to that entity's support); the separation of the research dataset from a private raw-source archive (D-9); the source conflict policy, with "same product" made checkable by one optional annotation field (D-13); acceptance thresholds, split into hard and experimental criteria and locked before annotation (D-16); and the pre-registered protocol for external sources, with its denominators defined (D-17). As of revision 4 (2026-10-04) **every methodological decision is `CLOSED`** (the other thirteen were approved by the owner; D-22 was amended so that CNMV, CNMC or another competent public authority can be a regulatory source only with *competent public authority + direct relevance to a specific Information Need*). The derivation (`g`, `D`, `S`, `absent_stated`, subject attribution) is implemented in `src/data/derivation.py` and tested with in-memory vectors; the slot matrix, the external search protocol and the pilot protocol are prepared (`SLOT_MATRIX_v0.4.0.md`, `EXTERNAL_SEARCH_PROTOCOL_v0.4.0.md`, `PILOT_PROTOCOL_v0.4.0.md`) and await approval. There is still no Financial Services data, no corpus capture, no pilot and no retrieval, and dataset construction is **not authorised**.

## Reproducibility

- **Dataset version:** each dataset declares its own `dataset_id` and `version` in its `dataset.json` (see "Dataset registry, versioning and preservation"). Any future experiment result must cite `dataset_id@version`, e.g. `hospitality_es_hotels@0.3.2`, so it is clear which corpus produced it. *(Earlier versions of this document referred to a global `DATASET_VERSION` constant in `src/config/settings.py`; it no longer exists.)*
- **Versioning policy:** bump the version whenever entities, documents, chunks, information needs, queries, or relevance labels are added, removed, or edited in a way that could change an experiment's outcome. Documentation-only changes do not require a bump.
- **Validation as a reproducibility gate:** `tests/test_dataset_integrity.py::test_full_dataset_passes_validation` must pass before a dataset version is considered usable by a later phase. A dataset that fails validation is not a valid basis for any experiment, regardless of version number.
- **Statistics report:** `src/data/report.py` produces the acceptance-criteria §22 report for a given dataset version — treat its output as part of that version's metadata, not just a debugging aid.

### Black-box methodology (P0, 2026-10-05) — documentation only

The framework was reformulated around the principle that Answer Engines are black boxes. **Documentation and wording only: no code, test, dataset, data model, `EvidenceAnnotation` logic or metric changed**, and the frozen Hospitality baseline (data, HTML snapshot, hash manifest, tag) is untouched. New: `docs/EPISTEMIC_CHARTER.md` (normative) and, in this document, the sections "Epistemological / Methodological Charter", "What the Lab CAN demonstrate", "What the Lab CANNOT demonstrate" and "Historical vocabulary of Hospitality v0.3.2". Revised: the research question and objective (README EN/ES, this document, the Financial Services specification), the architecture (two pipelines; the single `Query → … → Recommendation` pipeline is superseded), the roadmap (phases 2–4 relabelled as controlled; context and generation are not part of the Diagnostic Lab pipeline), the definitions of `EvidenceAnnotation` and relevance ("corpus-derived relevance"), the loss-stage taxonomy (now an attribution scheme **inside the controlled pipeline only**) and the wording of retrieval evaluation. Superseded wording that remains in generated artefacts, code or historical text is listed in the Charter, section 18. Pending (P1/P2): the Answer Engine observation protocol, the Controlled Retrieval specification, metric definitions, the experiment framework and pre-registration template, the claim ledger, and the interface text.

### v0.3.2 → v0.4.0 (in progress): specification closure and validation corrections

The Financial Services Ground Truth Specification v0.4.0 reached status REVIEWABLE and its five open decisions (D-6, D-9, D-13, D-16, D-17) were closed; revision 3 (document only) then corrected the defects found by the ground-truth audit and closed D-7. Accompanying code/test changes, none of which touches the frozen dataset: (1) the query entity-mention check is now whole-token with aliases (see "Entity-mention detection"); (2) `Entity` gained optional `public_name` and `aliases`; (3) the manifest gained `relevance_semantics` and `entity_level_relevance` (defaults preserve v0.3.2 behaviour); (4) the v0.3.2 relevance-coding anomaly is documented as the LEGACY BASELINE INCONSISTENCY and guarded against in v0.4.0. Hospitality v0.3.2 is unchanged: data byte-identical, validation 0 issues. No Financial Services records exist.

### v0.3.2 → v0.4.0 (in progress): Step 1 — dataset versioning and preservation, structure only

The lab is being extended from Hospitality to a second vertical (Financial Services / Retail Banking — Spain) **without destroying the first**. Step 1 — the only step done so far — changes structure, not data: (1) Hospitality v0.3.2 is preserved as a frozen, hash-verified, tagged baseline in `data/hospitality/v0.3.2/` (data byte-identical; tag `dataset-hospitality-v0.3.2-frozen`); (2) a dataset manifest (`dataset.json`) replaces the hard-coded hospitality constants in validation, which is now manifest-driven — Hospitality v0.3.2 validates exactly as before (0 issues; identical report, audit and coverage output; the 68 original tests pass unchanged apart from two imports of the removed `DIMENSIONS_BY_NEED` constant, now an independent oracle in `tests/hospitality_baseline.py`); (3) the models gain only optional fields needed by approved decisions (`Entity.role`, document capture provenance and temporal fields, scopes `product`/`sector`, polarity `conditional`, `annotation_basis`); (4) `data/financial_services/v0.4.0/` exists as a **draft manifest with no records**: `financial_services_es_retail_banking@0.4.0`, Spanish, `condition_complete` chunking, mandatory document provenance. *Step 1 review (same version, metadata only):* the dataset id/version split is confirmed (`dataset_id = hospitality_es_hotels`, `version = 0.3.2`, full identifier `hospitality_es_hotels@0.3.2`); the manifest gained `record_provenance` and the model the `not_recorded` value (see "Annotation provenance"). The frozen manifest `dataset.json` therefore changed once, and `MANIFEST.sha256` was regenerated deliberately and openly for that one file; the seven data files and the git tag are untouched. **Not done, deliberately:** no financial entities, documents, chunks, Information Needs, queries, labels or annotations; no retrieval of any kind; no Agentic_SEO integration. Information Needs and queries for the new domain are still to be designed and approved.

### v0.3.1 → v0.3.2: Ground Truth Freeze Review — Evidence Coverage, terminology, no content changes

A final methodological review before Retrieval implementation begins ("Ground Truth Freeze Review"), scoped explicitly to **naming, documentation, interface, and reporting** — not to dataset content. Three things changed:

1. **Relevance/Evidence terminology fixed.** Several report and validation messages previously said "evidence" when they meant `RelevanceLabel` scores (entity × Information Need suitability) — e.g. "Entities with strong evidence per Information Need." These are now "Entities with high/partial/any **relevance** per Information Need," and the internal constant `MIN_ENTITIES_WITH_EVIDENCE_PER_NEED` was renamed to `MIN_ENTITIES_WITH_RELEVANCE_PER_NEED`. No score, threshold, or validation behavior changed — only the words describing them.
2. **Evidence Coverage classification added.** `data.validation.classify_evidence_coverage()` replaces the old binary "evidence-grade / GAP" flag with the three-state `covered` / `partially_covered` / `not_covered` model documented above, surfaced in `data.report`, `research/audit.html`, and `research/information-needs.html`. This is a reporting addition, not a validation-rule change — `validate_dataset()`'s issue list is unaffected.
3. **Gaps confirmed, not filled.** Running the new classifier against the existing corpus confirms exactly the five gaps already known from the v0.3.1 audit — `IN_001/quiet_room` and `IN_004/safety` are `not_covered`; `IN_003/privacy`, `IN_004/room_size`, and `IN_005/shuttle_or_transfer` are `partially_covered`. No document, chunk, `RelevanceLabel`, or `EvidenceAnnotation` was added, removed, or modified to change this result.

`entities.jsonl`, `documents.jsonl`, `chunks.jsonl`, `queries.jsonl`, `relevance_labels.jsonl`, and `evidence_annotations.jsonl` are all byte-identical to v0.3.1. This version bump is documentation/interface/reporting-scoped, per the versioning policy above (a bump signals *some* change worth citing, even when it cannot affect an experiment's outcome). The dataset is considered **frozen as Ground Truth** as of this version — see the Ground Truth Freeze Review's closure criteria; Retrieval Evaluation (a future, independent phase) is expected to run against `DATASET_VERSION = "0.3.2"` without further dataset changes.

### v0.3.0 → v0.3.1: Ground Truth Audit — scope, polarity, and 14 corrected annotations

A manual review of all 61 v0.3.0 evidence annotations found a recurring category error: several `evidence`-typed, high/medium-strength annotations were actually brand- or format-level generalizations ("hotels of this type usually offer X") being read as if they were property-confirmed facts. Two new required fields — `evidence_scope` (property/brand/format/locality) and `evidence_polarity` (exists/absent/typical) — make this distinction structural instead of something only a careful rationale-reader would notice, and a new validation rule (`invalid_scope_polarity_combination`) makes the "typical ≠ property" error impossible to reintroduce silently.

**14 annotations corrected** (9 flagged by the audit brief by ID, plus 5 more found by applying the same scope/polarity definitions consistently across the rest of the corpus): `EVID_005`, `EVID_010`, `EVID_020`, `EVID_030`, `EVID_034`, `EVID_038`, `EVID_039` (split into `EVID_039` + new `EVID_062`), `EVID_042`, `EVID_043`, `EVID_053`, `EVID_054`, `EVID_057`, `EVID_058`. Every corrected row's `rationale` is prefixed `AUDIT CORRECTION (v0.3.1):` and explains what changed and why, so the correction is auditable in place rather than only visible in a commit diff. `entities.jsonl`, `documents.jsonl`, `chunks.jsonl`, `queries.jsonl`, and `relevance_labels.jsonl` are unchanged.

### v0.2.1 → v0.3.0: from entity-level suitability to chunk-level evidence

v0.2.1's ground truth was entirely entity-level (`RelevanceLabel`): useful for "does this hotel fit this need overall," useless for "which specific passage should a retriever have surfaced." The Ground Truth Methodology Update added `EvidenceAnnotation` (61 rows) precisely to give Phase 2+ retrieval evaluation something to score against at the unit retrieval actually operates on — the chunk — without implementing retrieval, embeddings, or any AI-based labeling to produce it (all 61 rows are a human classification against the documented criteria table above). `entities`, `documents`, `chunks`, and `relevance_labels` are unchanged from v0.2.1, per this update's explicit scope restriction.

### v0.2.0 → v0.2.1: from uncontrolled to controlled query variation

The v0.2.0 query set mixed Spanish and English per need and let `Query.context` vary per query within a need (e.g. `IN_001`'s three queries had three different context strings, each emphasizing a different sub-concern). That made any future "query wording" experiment uninterpretable: a difference in retrieval/generation behavior across those three queries could have been caused by wording, by language, or by the differing context — with no way to isolate which. v0.2.1 fixes this by construction rather than by convention: all 15 queries are now Spanish, and every query sharing an `information_need_id` shares an identical `context` string (both enforced by `validate_dataset`, not just by authoring discipline). Only `entities`, `documents`, `chunks`, and `relevance_labels` are unchanged from v0.2.0 — this was scoped as a Query/Information Need correction specifically, not a corpus revision.

### v0.1.0 → v0.2.0: from doc-count unevenness to relevance-score unevenness

The first Phase 1 draft (v0.1.0) gave entities an uneven *number* of documents (2–3 each) to simulate realistic corpus gaps. The Dataset Acceptance Criteria brief instead sets a firm minimum of 5 documents per entity with specific mandatory thematic coverage (§4) — a stronger, more specific requirement that leaves no room for "some hotels just have fewer documents." v0.2.0 satisfies §4 by giving every entity the same 6-document scaffolding, and moved the "realistic unevenness" requirement (§10/§11/§18) to where the acceptance criteria actually ask for it: **relevance scores** (`RelevanceLabel`), not document counts. This is a deliberate response to a more specific spec superseding an earlier, less specific one — not a quality regression.
