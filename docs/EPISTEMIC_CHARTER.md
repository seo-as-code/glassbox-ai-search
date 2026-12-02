# Epistemological / Methodological Charter — Black-Box Methodology of Glassbox AI Search (formerly AI Search Diagnostic Lab)

| | |
|---|---|
| **Status** | **In force** (owner instruction, 2026-10-05; completed 2026-10-05 with the P0 implementation). Normative for every document of the Lab. The summary in `docs/methodology.md` mirrors it; if they differ, **this document prevails**. |
| **Closure audit (2026-10-05)** | Amended only where a real ambiguity was found: the coding rule for engine outputs (4.1), the circularity safeguards and C4 clarification (7) and the statement on Hospitality as a historical baseline (18). |
| **Nature** | Methodological and documentary. It changes **no code, no test, no dataset and no data model**. |
| **Not implemented** | Controlled retrieval, controlled ranking, new metrics, experiments, Answer Engine observation. They are described here only as methodology. |
| **Supersedes** | Every earlier formulation that locates a failure "at a point of the Answer Engine's pipeline" (section 18). |
| **Rules above all** | **Observation ≠ Explanation. Correlation ≠ Causation.** |

---

## 1. Principle

Answer Engines (ChatGPT, Gemini, Perplexity and similar systems) are **black boxes**. From outside we cannot observe their embeddings, index, internal chunking, internal retrieval, query rewriting, reranking, ranking weights, context selection or generation logic.

The Lab therefore **does not attribute internal causality** to an Answer Engine, unless **specific external evidence** (for example, documentation published by the provider, or a reproducible controlled ablation of that engine) allows it, and then the evidence is cited. The Lab does **not** reverse-engineer Answer Engines, and it does not appear to know their inside.

> An observation such as *"ACME does not appear"* is **never** converted into *"ChatGPT's retrieval failed"*.

## 2. Objective and central question

**Objective.** Build a reproducible **black-box diagnostic system** to study when, how and under which conditions an entity loses **observable participation** in the answers of Answer Engines, and to evaluate by experiment which **external, controllable variables** can modify that participation.

**Central question.**

> **What observable behaviour does an entity, source or piece of evidence show in front of an Answer Engine under controlled conditions; which hypotheses are compatible with that behaviour; and which external variables can we modify to check whether that behaviour changes?**

Properties the wording must keep (a refinement is acceptable only if it keeps all of them):

| Property | Where it shows |
|---|---|
| Observable | "observable behaviour … in front of an Answer Engine" |
| Falsifiable | "hypotheses compatible with that behaviour" are tested against alternatives; they can lose support |
| Experimental | "variables we can modify … to check" |
| Black-box compatible | it asks about behaviour, never about internal components |
| Oriented to controllable variables | "external variables we can modify" |
| No internal mechanism attributed | no stage, component or cause of the engine appears |

The Lab does **not** ask *which internal component of an Answer Engine is failing*: that is unanswerable by external observation. The question uses no generic GEO language.

*(Superseded: "where does an entity lose its ability to participate in an Answer Engine pipeline?" — it attributed internal stages of a black box.)*

## 3. Two pipelines, never to be confused

### A. The real Answer Engine

```text
Information Need
      ↓
Query
      ↓
[ BLACK BOX ]                         ← UNOBSERVABLE (wholly or in part)
      ↓
Answer
      ↓
Mention / Citation / Recommendation / observable evidence signals
```

Nothing inside the box is represented as an observed fact: embeddings, internal index, internal query rewriting, internal chunking, internal retrieval, internal reranking, weights, internal context, the documents actually retrieved, or the internal reason for selecting or excluding a source.

### B. The Diagnostic Lab

```text
Information Need
      ↓
Query
      ↓
Controlled Corpus
      ↓
Ground-Truth Evidence
      ↓
Controlled Retrieval
      ↓
Controlled Ranking
      ↓
Evaluation
```

This pipeline belongs **exclusively to the Lab**. Its retrieval and ranking are **our own experimental systems**. They do **not** represent the internal working of any Answer Engine.

### What may exist between A and B — and nothing else

1. The **Information Need / Query** as a comparable input.
2. The **comparison of results** under **pre-registered conditions** (section 7).

**Rule.** No inference about an internal mechanism may rest solely on results of the controlled pipeline.

## 4. Epistemic taxonomy (mandatory)

Every conclusion of the Lab must be classifiable as exactly one of OBSERVED, INFERRED or UNOBSERVABLE/UNKNOWN. A conclusion that cannot be classified is not a conclusion.

### 4.1 OBSERVED — what is directly measured or verifiable

**OBS-CORPUS** — facts about the corpus:
existence; provenance; URL; date; hash; document status; **verified accessibility** (the source was live and unchanged when checked).

**OBS-JUDGED** — reproducible judgments made under the Ground Truth protocol:
`EvidenceAnnotation`; relevance; evidence type; scope; polarity; strength; subject attribution; inter-annotator agreement where applicable. These are **judgments of the protocol**, **not** properties internal to an Answer Engine.

**OBS-LAB** — results produced by **our** controlled systems:
retrieval; ranking; position; Recall@k; Precision@k; MRR; nDCG@k; Hit Rate@k; Evidence Recall@k. (None exists yet; all are **metrics of our controlled retrieval**.)

**OBS-ENGINE** — external observations of an Answer Engine:
the answer; mention; presence or absence of a source; citations **when the engine exposes them**; recommendations under an **operational definition fixed beforehand**; evidence observable in the answer; variability across equivalent runs. Always with engine, version label, mode (search on/off where configurable), locale, date and run count.

**An absence is treated as an observed absence, never as a causal explanation.**

**Coding of engine outputs (classification rule).** Detecting or parsing the *observable text* of an answer — whether the entity is mentioned, which sources are cited, whether a recommendation is made under the pre-registered operational definition — is **OBS-ENGINE**, provided it is done under a **pre-registered coding protocol**, with its **reliability and measurement error reported**, and without reference to any hypothesis. A value that requires judging the **truth or suitability** of what the answer says (for example whether a claim *agrees with* or *contradicts* a reference, as in Evidence Alignment or Agreement with reference) is **OBS-JUDGED applied to an engine output**, and is labelled so. An **inference is never OBS-ENGINE**, and no judgment may be presented as a property internal to the engine.

### 4.2 INFERRED — every explanation that goes beyond direct observation

Always phrased with *possible / potential / hypothesis*. Examples: possible controlled-retrieval weakness; possible evidence-clarity gap; possible entity-representation gap; possible discoverability gap; possible competitive-priority gap; possible citation gap; possible black-box participation gap.

Every inference must document:

1. the **observation** that originates it;
2. the **hypothesis**;
3. the **alternative hypotheses**;
4. the **experiment** able to discriminate between them;
5. its **status**: *compatible · supported · discarded · not testable* — per engine, mode and date.

An inference is **never** presented as an internal fact of the engine.

### 4.3 UNOBSERVABLE / UNKNOWN — never asserted as fact

- embeddings;
- the internal index;
- the real query rewriting;
- internal chunking;
- internal retrieval;
- internal ranking and ranking weights;
- the context received by the model;
- the documents actually retrieved;
- the internal reason for selecting a source;
- the internal reason for excluding a source;
- the component responsible for an absence.

Explicitly:

> **An observable citation is not equivalent to the complete set of retrieved documents.**
>
> **The absence of a citation does not demonstrate absence of retrieval.**
>
> **The absence of a mention does not demonstrate absence of evidence.**
>
> **The absence of an entity does not demonstrate that the document is unavailable to the engine.**

| Looks observable | Why it is not |
|---|---|
| The set the engine retrieved | Citations are a biased subset of it, not the set |
| The corpus the engine can access | It can be probed from outside, not observed |
| The evidence the engine used | Only the answer text is visible; it can come from prior knowledge or another source |
| The queries the engine ran | An interface may *display* searches; that is an observation of the display, not of the internal rewriting |
| "The document is not in the engine" | Absence of a citation or a mention does not demonstrate it |

## 5. What replaces "pipeline loss"

The old formulation suggested that `CORPUS → RETRIEVAL → RANKING → EVIDENCE → ANSWER` are stages **of the Answer Engine that we observe**. They are not. Participation is described in separate layers, each with its own object of observation:

| Layer | Question | Belongs to | Observation type |
|---|---|---|---|
| **Corpus / Ground Truth** | Does relevant, verifiable evidence exist in the **controlled** corpus? | Lab (B) | OBS-CORPUS, OBS-JUDGED |
| **Controlled Retrieval** | Does **our** retrieval system retrieve that evidence? | Lab (B) | OBS-LAB |
| **Controlled Ranking** | Does **our** ranking place that evidence in competitive positions? | Lab (B) | OBS-LAB |
| **Answer Engine Participation** | Does the entity appear in the answer? | Engine (A) | OBS-ENGINE |
| **Citation Participation** | Is the entity or its source cited? | Engine (A) | OBS-ENGINE (only if citations are exposed) |
| **Recommendation Participation** | Is the entity recommended? | Engine (A) | OBS-ENGINE (pre-registered operational definition) |

### 5.1 The L0–L3 taxonomy: kept, inside the Controlled Diagnostic Lab only

The `L0–L3` scheme of the Financial Services specification (corpus, controlled retrieval, controlled ranking, evidence usability) is **kept** because it is useful for experimental diagnosis, but it is situated **explicitly inside the Controlled Diagnostic Lab (pipeline B)**. It is **never** a taxonomy of observable internal stages of an Answer Engine.

| Never write | Write |
|---|---|
| "the entity was not retrieved" | "**our controlled retriever** did not retrieve the relevant evidence" |
| "the engine ranked it low" | "**our controlled ranking** placed the evidence at position N" |
| "the evidence was lost in the engine" | "no participation is observed in the engine under conditions …" |

The difference is unambiguous: the first concerns a system whose internals we know; the second concerns a system whose internals we do not.

## 6. Four separate concepts

```text
1. Corpus relevance        Does the evidence exist and is it relevant?          (Lab, OBS-CORPUS/JUDGED)
2. Controlled retrieval    Does OUR retriever retrieve that evidence?            (Lab, OBS-LAB)
3. Answer participation    Does the entity appear in the answer?                 (Engine, OBS-ENGINE)
4. Observed citation /     Is the source or entity cited or recommended?         (Engine, OBS-ENGINE)
   recommendation
```

| Never assume | Because |
|---|---|
| no citation **=** no retrieval | The engine may retrieve and not cite, or cite without our knowing what it retrieved |
| no mention **=** no evidence | Evidence may exist in the corpus and the engine may still not use it |
| no mention **=** retrieval failure | Mention depends on retrieval, ranking, selection, generation, query wording and run-to-run variability, none observable |
| good controlled retrieval **=** the engine can retrieve it | Our retriever is not the engine |
| evidence exists in our corpus **=** it is accessible to the engine | Our corpus is a captured representation, not the engine's index |

The correct formulation of an absence is always: **"We do not observe participation of this entity/source/evidence under the experimental conditions used."**

## 7. BLACK-BOX PARTICIPATION GAP

**Definition.** An **observable discrepancy** between (a) **favourable conditions demonstrated in the controlled environment** and (b) the **observable participation** of the Answer Engine.

```text
Ground truth → evidence exists → controlled retrieval good → controlled ranking good → Answer Engine participation poor
```

> **The Black-Box Participation Gap identifies an observable discrepancy. It does not identify the internal mechanism that produces it.**

It is **not** a synonym for "the engine has a fault". The correct conclusion is **"a black-box participation gap exists"**. If only a gap has been shown, **never write** "the engine ranking failed" (or retrieval, selection, chunking…).

**Operational requirements.** "Poor / lower than expected" must be operationalised **before** any measurement: without a pre-registered reference the concept would be circular (assuming the engine must behave like our retriever) or subjective. A gap is declared for (entity, need, engine, mode, time window) only if **all** hold; the thresholds and the comparator are **fixed before measuring** (this charter fixes no numeric threshold):

| | Requirement | Type |
|---|---|---|
| **C1** | **Sufficient support in the Ground Truth** (corpus-derived entity support at or above a pre-registered threshold) | OBS-JUDGED |
| **C2** | **Sufficient Evidence Recall@k** under **at least one pre-registered controlled retriever** | OBS-LAB |
| **C3** | **Competitive position** of the evidence in our controlled ranking | OBS-LAB |
| **C4** | **Accessibility of the sources and temporal stability:** the source URLs were live and their content unchanged during the observation window | OBS-CORPUS |
| **C5** | The engine's observed participation is **lower than a pre-registered comparator or threshold**, by more than a pre-registered margin, with uncertainty reported. Comparator chosen beforehand: (a) peer entities with equal support, (b) the same entity with the evidence supplied in the prompt, or (c) a pre-registered absolute threshold | OBS-ENGINE |
| **C6** | **Sufficient stability** of the observation: equivalent runs agree, and the difference exceeds run-to-run noise | OBS-ENGINE |

**Circularity safeguards (closure audit, 2026-10-05).** The gap must never rest on *"our retriever works well → the engine should work the same"*, because our retriever is not the engine.

- **C2 and C3 are case-selection conditions, not predictions.** They establish that the content is in a state our controlled pipeline can use. They do **not** define what participation the engine "should" show; the **only** expectation is the comparator of C5.
- **The comparator of C5 must not be derived from OBS-LAB values** (Recall@k, positions or any controlled-retrieval result), and an absolute threshold (c) must not be calibrated on the performance of our retriever.
- **Limits of each comparator, to be stated in the pre-registration:** (a) *peers with equal support* removes retriever circularity but is confounded by differences the Ground Truth does not measure (for example entity prominence), and cannot detect an absence that affects all peers alike; (b) *the same entity with the evidence supplied in the prompt* changes the mode (context is given, not discovered), so it separates utilisation from discovery only approximately; (c) *an absolute threshold* is unanchored unless justified independently of our retriever.
- **C4 establishes only** that the source URLs were publicly reachable and their content unchanged in **our** checks during the window. It does **not** establish that the engine could access, retrieved or used them: a live URL is not evidence of engine retrieval, and a document in our corpus is not evidence of availability to the engine.
- **C6 qualifies C5**: a stability condition on the measurement, not an independent finding. C2 presupposes C1 and C3 presupposes C2 (a position is meaningful only for evidence that exists and is retrieved); only C1, C4 and C5 are mutually independent.

**What a gap is not.** It does not distinguish between: internal factors of the engine; a mismatch between our corpus and what the engine can access; differences of prompt, mode or locale; temporal drift; variability. "Good controlled retrieval" is relative to the **pre-registered** retrievers; a gap that appears under one retriever and not under another is retriever-specific. Related outcomes (never mechanisms): *no gap* when low controlled evidence coincides with low participation; *reverse gap* when participation is high despite low corpus support.

## 8. EvidenceAnnotation

> **A reproducible, protocol-governed judgment of what a chunk states and of how suitable it is as evidence for a given Information Need and dimension. It is a property of the corpus under our protocol.**

It is Ground Truth about the controlled corpus: *what evidence should be useful*, for a competent answerer who must answer the need correctly.

It does **not** mean:

- evidence used by ChatGPT (or any Answer Engine);
- evidence retrieved by ChatGPT (or any Answer Engine);
- evidence selected by an Answer Engine;
- a probability of retrieval;
- a probability of citation;
- a probability of recommendation.

```text
EvidenceAnnotation → Ground Truth → "What evidence should be useful?"      ✔
EvidenceAnnotation → "What evidence did ChatGPT use?"                       ✘
```

**Vocabulary.** *Evidence selection*, *evidence used* and *retrieval/evidence-selection ground truth* are **not** used for our annotation: *evidence selection* names an unobservable stage of an engine. When the own experimental system is meant, the term is **controlled retrieval ground truth**. `evidence_strength` is the explicitness of the text, not source authority or probability; `subject_entity_id` says whom the statement is about, not who cites it. An answer can only be compared **against** an annotation (*reference alignment*): agreement does not show that the engine used it.

## 9. Relevance

The 0–3 scale is **kept**. No code, data or test changes.

| Object | Conceptual name |
|---|---|
| `EvidenceAnnotation.relevance` | topical on-pointness of the chunk to (need, dimension) |
| `g(c,n)` | **corpus-derived chunk relevance** |
| `D(d,n)` | **corpus-derived document relevance** |
| `S(e,n)` | **corpus-derived entity support** |
| `RelevanceLabel` (Hospitality v0.3.2, frozen) | entity-level **suitability judgment** of the researcher (a different object; not comparable) |

They do **not** represent: the internal relevance of an Answer Engine; a probability of retrieval; a probability of recommendation; commercial importance; a "best bank"; a visibility score. `S(e,n)` measures **availability of evidence in the corpus**, not expected participation. "No annotation ⇒ 0" is valid **only inside the controlled corpus**, under the exhaustive judging protocol; it is never extended to the web.

**Hospitality's historical vocabulary** is preserved and clarified, not rewritten: section 18 and the methodology's "Historical vocabulary" note.

## 10. Metrics — three families, reported separately (documentation only; nothing here is implemented)

### 10.1 Corpus / Ground Truth

Kept: coverage; relevance distribution; evidence coverage; entity × Information Need coverage; positive/negative balance; conditional evidence; source diversity; temporal coverage. (Relevance distribution and temporal coverage are not yet defined as reports.)

### 10.2 Controlled retrieval — **metrics of our controlled retrieval**

Reserved for the future implementation: Recall@k; Precision@k; MRR; nDCG@k; Hit Rate@k; Evidence Recall@k. They are **always** labelled **"metrics of our controlled retrieval"**, and **never** presented as metrics of an Answer Engine. (Hit Rate@k and Evidence Recall@k are not yet defined: P1.)

### 10.3 Answer Engine — documented conceptually, not implemented

| Metric | Planned form |
|---|---|
| **Mention Rate** | runs where the entity appears / eligible runs |
| **Citation Rate** | runs citing the entity/source / eligible runs |
| **Recommendation Rate** | runs recommending the entity / eligible runs (pre-registered operational definition) |
| **Evidence Alignment** | correspondence between observable claims in the answer and identifiable reference evidence |
| **Agreement with reference / Answer Accuracy** | "accuracy" **only where an objective criterion of truth exists**; otherwise *agreement with a reference* ("as stated by source X at date Y") |
| **Stability / variability** | variation between equivalent runs; precondition for interpreting any other rate |

A run is **eligible** by pre-registered conditions (engine, version label, mode, locale, template, window) and **never** by whether the entity appears.

> If the engine does not expose citations: **Citation Rate = not observable**. **Not** `Citation Rate = 0`.

**Not to be created:** an **AI Visibility Score**; any **aggregate visibility index**; a **global ranking of banks**; a **probability of citation derived from our retrieval**. No metric computed on the controlled pipeline may be presented as a metric of an Answer Engine.

## 11. Hypothesis matrix (hypotheses, not confirmed diagnoses)

| Observation | Hypothesis | Controllable variable | Experiment |
|---|---|---|---|
| Evidence exists but **our** retriever does not retrieve it | Controlled-retrieval weakness (of our retriever) | content, structure, representation | Controlled ablation on the Lab's retrievers |
| Evidence retrieved but the entity has low support | Entity-representation weakness | entity signals, semantic relations | Intervention + re-measurement |
| Correct evidence, confusing condition | Evidence-clarity weakness | structure, claim–condition proximity | Intervention + re-measurement |
| Good controlled retrieval, low external participation | **Black-box gap** (section 7) | external signals | External A/B (needs a surface we control) |
| High mention, low citation | Citation gap | source, discoverability | Experiment |
| High citation, low recommendation | Observed recommendation gap | coverage, comparative evidence | Experiment |
| Highly variable results | Run-to-run variability | none (more runs) | Repeatability study before any interpretation |

The first row concerns **our** retriever; it transfers to an engine only as a hypothesis.

## 12. Causality and the experimental model

**Observation ≠ Explanation.** **Correlation ≠ Causation.**

Official chain:

```text
Observation → Hypothesis → Controllable Variable → Intervention → Experiment
            → Re-measurement → Comparison → Conclusion / Unknown
```

Experiments isolate variables whenever possible. **Causal attribution of an external intervention requires**, pre-registered: **baseline**; **treatment**; **comparable conditions**; **repetition**; **control of variables**; **predefined metrics**; **a record of execution conditions** (engine, version label, mode, locale, date); **success and failure criteria**; **uncertainty**; a **control group** when necessary; **replication**. Outcome categories: *supported / not supported / inconclusive / unknown*.

> `Before = 20%`, `After = 40%` is **not** causality. Interpreting it requires the number of runs and an interval, prior run-to-run stability, a control group with its own trend (engine and competitor drift), a minimum effect size fixed in advance, and a replication. Allowed: *"Under these conditions, after intervention X, the observed rate moved from A to B while a control moved from C to D; the mechanism is unknown."*

## 13. What the Lab CAN demonstrate

Under adequate conditions:

- that **evidence exists** in a defined corpus;
- that it has a **given provenance and date**;
- that it is **relevant according to Ground Truth**;
- that **our retriever retrieves or does not retrieve** that evidence;
- that **our ranking modifies its position**;
- that an **external intervention modifies an observable metric**;
- that a change is **reproducible** under stated conditions;
- that a hypothesis **gains or loses support**;
- that a **black-box participation gap** exists under **pre-registered criteria**.

## 14. What the Lab CANNOT demonstrate

By external observation alone:

- which **embedding** an Answer Engine uses;
- what is in its **index**;
- which documents it **retrieved internally**;
- how it **rewrote the query**;
- how it **chunked**;
- which **weights** it uses;
- which documents **entered the context**;
- **why it discarded** a source;
- that a document "**is not in ChatGPT**";
- that **absence of a citation = absence of retrieval**;
- that **absence of a mention = absence of evidence**;
- that **our retriever represents the engine's real retrieval**;
- **causality based only on correlation**;
- that an **entity lacks a product in the real world**;
- **universal statements about "Answer Engines"**: any claim holds only for the engine, version label, mode, locale and date measured.

## 15. Phases: Controlled Lab vs External Answer Engine Observation

| Item | Belongs to | Status |
|---|---|---|
| Data foundation (corpus, Ground-Truth Evidence, validation) | **Controlled Lab** (B) | Implemented (Phase 1) |
| Retrieval | **Controlled Lab** — *Controlled Retrieval*, the Lab's own retrievers | Not implemented (Phase 2); specification pending (P1) |
| Ranking | **Controlled Lab** — *Controlled Ranking* | Not implemented (Phase 3) |
| Evidence | **Controlled Lab** — *Ground-Truth Evidence evaluation* (judgments about the controlled corpus) | Not implemented (Phase 4) |
| Context | **Outside** the Diagnostic Lab pipeline | **Deferred**, not planned |
| Generation | **Outside** the Diagnostic Lab pipeline | **Deferred**, not planned |
| Mention, Citation, Recommendation | **External Answer Engine Observation** (observable outputs of pipeline A) | Observation protocol pending (P1) |
| Experiments | Controlled experiments → **Controlled Lab**; interventions on external variables and re-measurement of an engine → both, linked only by the pre-registered comparison | Not implemented (Phase 7) |
| Evaluation | Controlled-pipeline metrics (**Lab**) and, **separately**, Answer Engine metrics (**External Observation**) | Not implemented (Phase 8) |

**Context and Generation** have no valid methodological function under this framework: they would suggest that the Lab rebuilds the inner working of an Answer Engine, which pipeline B does not do and which cannot be validated from outside. They are **out and deferred**. Any reintroduction needs an explicit owner decision stating that it is an experimental system **of the Lab** and not a model of an engine.

## 16. Language rules

| Forbidden | Allowed |
|---|---|
| "ChatGPT's embedding does not represent X" | "X does not appear for this query (observed). Compatible hypotheses: …; the internal mechanism is not observable" |
| "The reranker penalises X" | "X appears behind A and B in N of M runs (observed)" |
| "The engine's chunking splits it badly" | "The answer omits the condition present in our content (observed). Hypothesis: …" |
| "The index does not contain X" | "No citation to a source of X is observed in N runs" |
| "The cause is retrieval" | "Compatible with a retrieval-stage explanation; also with A, B and C. Distinguished by experiment E" |
| "The engine ranking failed" | "A black-box participation gap exists (C1–C6); the mechanism is not observed" |
| "Entity X loses visibility at stage L1" | "Entity X shows no observable participation under conditions …; possible explanations: …" |

Every observation about an engine states engine, version label, mode, locale, date and run count; otherwise it is not a reproducible observation.

## 17. Glossary of terms that collide

No code identifier is renamed in this phase.

| Term | Meaning in the Lab |
|---|---|
| **retrieval** | only **controlled retrieval** (our system). The engine's internal retrieval is unobservable |
| **retrieved** | "retrieved by our controlled retriever" (OBS-LAB) — or, in the identifiers below, *captured* |
| **`retrieved_at`, `source_unretrieved`** | refer to **capture** of a source document (the date it was fetched; or that it could not be fetched), **not** to retrieval by any system. Identifiers are kept |
| **capture / captured** | the act (and result) of fetching a public source into the controlled corpus: a `Document` with `retrieved_at`, `content_sha256`, `CaptureAttempt` |
| **evidence** | (1) the annotation type `evidence` as opposed to claim / inference / noise; (2) a statement judged suitable as evidence (Ground Truth). **Never** "the evidence an engine used" |
| **EvidenceAnnotation** | section 8: a protocol-governed judgment about the controlled corpus |
| **evidence selection** | an unobservable stage of an Answer Engine. **Not** used for our annotation or any Lab stage |
| **observable** (in "Evidence must be observable", `methodology.md`) | *explicitly stated in the text of a chunk*. Unrelated to the OBSERVED level |
| **relevance** | always qualify: *annotation relevance*; *corpus-derived chunk / document relevance* (`g`, `D`); *corpus-derived entity support* (`S`); *entity suitability label* (`RelevanceLabel`) |
| **corpus relevance** | relevance/suitability **within the controlled corpus** (section 9); never an engine's internal relevance |
| **entity support** | `S(e,n)`: availability of evidence in the controlled corpus for an entity and need; **not** expected participation |
| **participation** | observable presence in an answer, citation or recommendation (Answer Engine); in the controlled pipeline, "controlled participation" |
| **mention** | an observable appearance of the entity in an answer text, detected under a pre-registered protocol (with its own measurement error) |
| **citation** | a source the engine **exposes** in its answer; not the set of documents it retrieved |
| **recommendation** | an observable endorsement of the entity, under a **pre-registered operational definition** |
| **observation** | something measured directly with its conditions recorded (OBSERVED) |
| **inference** | an explanation beyond observation, with observation, hypothesis, alternatives, discriminating experiment and status (INFERRED) |
| **hypothesis** | a falsifiable explanation compatible with observations; never a finding |
| **black-box gap** | section 7: an observable discrepancy; never a located failure |
| **corpus** | the controlled, captured representation of public sources; never the engine's index |

## 18. Superseded formulations and historical vocabulary

**Kept as history, not rewritten.** The following still carry the earlier formulation. They are historical or generated artefacts, or code whose change is out of scope of this documentary step; they are **superseded by this charter** and are to be aligned in a later, separately authorised change.

| Where | What it says | Why it is left as is |
|---|---|---|
| `src/research/build.py` (interface text: lines 324, 330–331, 644, 754, 881, 884, 913–915, 944, 959, 999–1016) | The old central question, a single pipeline with "Evidence Selection", "unidad de retrieval" | Code (changing it alters generated output). **CODE CHANGE DEFERRED** |
| `research/hospitality-v0.3.2/*.html` | The same text, generated | **Frozen snapshot**, byte-identical to the tag; never modified |
| `src/data/models.py` docstrings | "ground-truth layer Phase 2+ retrieval evaluation will score against"; "smallest unit of evidence a future retrieval step can return" | Compatible if read as *controlled* retrieval; code not modified. **CODE CHANGE DEFERRED** |
| `src/config/settings.py` | `RetrievalConfig`, `ContextConfig` ("Phase 5"), `ModelConfig` ("Phase 6") | Inert; the context and model placeholders belong to no stage of pipeline B. **CODE CHANGE DEFERRED** |
| `docs/methodology.md` changelog sections of earlier versions | The wording of those versions | Historical record |
| Frozen Hospitality data and hash manifests | n/a | Frozen |

**Hospitality v0.3.2 is a frozen historical baseline.** None of its labels (`RelevanceLabel`, `EvidenceAnnotation`, the coverage classes) is an observation of an Answer Engine, and its older vocabulary **does not define the semantics of v0.4.0**, which are those of this Charter and of the Financial Services specification. Its data, hash manifests and generated site are not modified.

**Hospitality v0.3.2 historical vocabulary — clarified, not rewritten.**

| Old term (where) | Clarification |
|---|---|
| "visibility", "visibility problem", "real-world-shaped pipelines" (`methodology.md`, Entity; Information Need vs. Query) | *Observable participation* in answers; "pipeline" never meant an Answer Engine's internal pipeline. A consistent absence across all variants of a need is an **observed absence**, not a located cause |
| "retrieval-relevance ground truth", "retrieval/evidence-selection ground truth" (`methodology.md`, `data-model.md`, `models.py`, interface) | **Controlled retrieval ground truth**: which chunks are suitable evidence in the controlled corpus. "Evidence selection" meant this, not an engine stage |
| "Ranking/Evidence-Selection decision for a later phase" (`methodology.md`, "Relevance is not polarity") | A decision of the Lab's controlled ranking / Ground-Truth evaluation |
| "suitability", "Recommendation-Eligibility-style question" (`methodology.md`, `RelevanceLabel`) | A researcher's entity-level **suitability judgment** in the controlled corpus; not an eligibility to be recommended by any engine |
| "Retrieval Evaluation", "did the system retrieve…" (`methodology.md`) | **Controlled** retrieval evaluation of **our** retriever |
| "Phase 2 Retrieval … Phase 6 Generation" (README, architecture, config) | Phases 2–4 are controlled; Phases 5–6 are outside the Diagnostic Lab pipeline (section 15) |
| `relevance = "none"` on five `evidence` rows | The **LEGACY BASELINE INCONSISTENCY** documented in `methodology.md`; unchanged |
| `public_knowledge_conservative`, `verified_official_site` (document `content_status`) | Capture-verification levels of the corpus; unrelated to any engine |

## 19. Gates and pending work

**Pending P1 — only recorded here; none is specified or implemented in this step:**

| P1 gate | Content |
|---|---|
| **Answer Engine Observation Protocol** | conditions, prompt template, eligibility of runs, detection of mentions, operational definition of recommendation, run counts, version pinning, storage of raw outputs, access and terms of use |
| **Controlled Retrieval Specification** | retrievers, versions, parameters, determinism, tie-breaking, K, treatment of undefined pairs (S1/S3), definitions of Hit Rate@k and Evidence Recall@k, pre-registration |
| **Answer Engine Metrics Specification** | formal definitions of Mention / Citation / Recommendation Rate, Evidence Alignment, Agreement with reference, Stability; eligibility; uncertainty |
| **Experiment / Pre-registration Framework** | the contract of section 12, a pre-registration template, the claim ledger |

Also pending: the corpus–web accessibility check and time alignment (C4); P2 items (interface text and config comments as code; a language-lint test).

**Methodological gates:**

| Gate | Content | State |
|---|---|---|
| **G1** | Approve this Charter (principle, objective, taxonomy, two pipelines, glossary) | Prepared, **awaiting owner approval** |
| **G2** | Approve the P0 documentation amendments | Implemented, **awaiting owner review** |
| **G3** | Approve the operational definition of the black-box gap (C1–C6) | Documented, **awaiting owner approval** |
| **G4** | Approve the **Controlled Retrieval Specification** | **Not prepared** (P1) |
| **G5** | Confirm that Context and Generation are out/deferred (section 15) | Documented, **awaiting owner confirmation** |
| **G6** | For any diagnostic claim about an engine: observation protocol, access and terms of use | **Not prepared** (P1) |

Retrieval cannot start before G4 and, independently, before the Financial Services dataset is built and frozen.
