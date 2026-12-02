# Controlled Retrieval Specification

| | |
|---|---|
| **Status** | **G4 APPROVED by the owner** (as recorded in the owner's instruction of the implementation phase). The specification was implemented and audited (`docs/CONTROLLED_RETRIEVAL_IMPLEMENTATION_AUDIT.md`, G4.1); the owner's G4.1 decisions are in Appendix E and change no definition. Not yet executed: no evaluation run, no Financial Services corpus. |
| **Version** | CR-SPEC 0.1.0-draft, **revision 2** — 2026-10-05. Revision 2 applies the owner's decisions BD-1a, BD-1b, D-P and D-E and the amendments A-2 to A-14 of `docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md`; it introduces no other methodological decision |
| **Applies to** | Any **frozen** dataset of the Lab. Target: `financial_services_es_retail_banking@0.4.0` once built and frozen. Historical baseline: `hospitality_es_hotels@0.3.2`. |
| **Governing documents** | `docs/EPISTEMIC_CHARTER.md` (prevails on any epistemic question); `docs/financial_services/FINANCIAL_SERVICES_GROUND_TRUTH_SPECIFICATION_v0.4.0.md` (sections 10–15, 22, 27) |
| **Principle** | **Specify → Pre-register → Implement → Execute → Evaluate.** Never: implement → experiment → decide the methodology afterwards. |
| **Nature** | No code, no execution, no benchmark. Every number below is either an **invented illustrative value** (appendix C) or a **descriptive fact about the frozen Ground Truth** (section 22). **None is a retrieval result.** |
| **Normative keywords** | MUST, MUST NOT, SHOULD, MAY, as in RFC 2119. |

---

## 1. Purpose

The Controlled Retrieval is **an experimental system of the Diagnostic Lab** to evaluate whether evidence that our Ground Truth considers relevant can be retrieved, **under controlled conditions**, from the Lab's frozen corpus.

It is **not** a reconstruction of the internal retrieval of ChatGPT, Gemini, Perplexity or any other Answer Engine, and its results are **never** used as direct evidence of an engine's retrieval, embeddings, index, query rewriting, ranking or context selection.

This document defines the instrument precisely enough for a different person to implement **exactly the same experiment** without asking what was meant. It does not choose a retriever because it "works better", and it does not ask which retriever is superior.

## 2. Scope

| In scope | Out of scope |
|---|---|
| The unit of retrieval and its relation to documents, entities and needs | Any code, installation of dependencies, or execution |
| The corpus a retriever may read | Observation of any Answer Engine (a separate P1 specification) |
| The query protocol | Query rewriting, expansion, translation or any LLM involved in producing a query |
| The retriever registry (lexical, dense, hybrid), parameters, determinism, tie-breaking | Reranking models (cross-encoders), approximate nearest-neighbour indexes, hosted/API models |
| The metrics, Evidence Recall, undefined cases and competitive position | Tuning of any parameter on the dataset |
| Reproducibility record, evaluation set, pre-registration | Computing real metrics; choosing a "best" retriever |
| Compatibility with Financial Services and Hospitality | Building the Financial Services dataset; modifying any frozen data |

## 3. Epistemic boundary

**Classification.** Everything this system produces is **OBS-LAB** (Charter 4.1). Its inputs (corpus, annotations, derived relevance) are OBS-CORPUS and OBS-JUDGED. It produces no OBS-ENGINE value and no inference about an engine.

| Valid statement | Invalid statement |
|---|---|
| "Retriever LEX-1 retrieved the relevant evidence within the first K results." | "The Answer Engine retrieved the evidence." |
| "Retriever DEN-1 did not retrieve the relevant evidence within K." | "ChatGPT does not have the document." |
| "The structural change Y modified Recall@k under the experimental conditions." | "The engine's embedding does not represent the entity correctly." |
| "Under HYB-1, the evidence of entity E ranks in the top half among the entities that have evidence." | "Our retriever works well, so ChatGPT should also retrieve the evidence." |

**Mandatory boilerplate** in every report that contains Controlled Retrieval results:

> These results describe the Lab's controlled retriever(s) **R** on the frozen corpus **X** under configuration **Y**. They carry no information about the internal retrieval, embeddings, index, query rewriting, ranking or context selection of any Answer Engine. Position and recall in this system are not predictions of position or recall in an Answer Engine.

**Safeguard repeated (Charter 7).** The conditions **C2** (Evidence Recall@k at or above a threshold) and **C3** (competitive position at or better than a threshold) of the Black-Box Participation Gap are **case-selection conditions**. They are **not predictions** about an Answer Engine, and this specification **MUST NOT** be cited as a basis for expecting an engine to retrieve what our retriever retrieves.

## 4. Pipeline position

**A. Answer Engine (not covered here)**

```text
Information Need → Query → [ BLACK BOX ] → Answer → Observable participation
```

**B. Diagnostic Lab (this specification)**

```text
Information Need → Query → Controlled Corpus → Ground-Truth Evidence → Controlled Retrieval → Controlled Ranking → Evaluation
```

| Pipeline-B stage | Defined in | Role in this specification |
|---|---|---|
| Information Need, Query | section 7 | Input; the only element shared with pipeline A |
| Controlled Corpus | section 6 | The frozen, hashed chunks a retriever may read |
| Ground-Truth Evidence | sections 5, 12 | **Not read by any retriever.** Used only at evaluation |
| Controlled Retrieval | section 8 | A retriever **scores** every chunk for a query |
| Controlled Ranking | sections 9, 18 | Scores become a **total order** (fusion and tie-breaking included) |
| Evaluation | sections 11–14 | Metrics of **our** system against the Ground Truth |

The Controlled Retrieval belongs **exclusively** to pipeline B.

## 5. Retrieval unit

### 5.1 Definitions

| Term | Definition (this specification) |
|---|---|
| **Query** `q` | A `Query` record: `Query.text` is the retrieval string. It belongs to exactly one Information Need `need(q)` |
| **Information Need** `n` | An `InformationNeed` record. The three variants of a need share one relevant set (FS 7.1, 13.5) |
| **Chunk** `c` | A `Chunk` record. **The primary retrieved unit.** The indexed text is `Chunk.text`, verbatim |
| **Document** `doc(c)` | The `Document` of the chunk. A derived view only (5.3) |
| **Entity** | `owner(c)` is the document's owner (`Chunk.entity_id`). The **subject** of a statement is `attrib(a)` (FS 10.3), never `owner(c)` alone |
| **EvidenceAnnotation** `a` | A reproducible, protocol-governed **judgment** about a chunk (Charter 8). It is Ground Truth about the corpus. It is **not** an input of any retriever and **not** evidence of what an engine used |
| **Relevance** | Corpus-derived: `g(c,n)` in {0,1,2,3} (FS 13.2) and its sets `R_t(n) = { c : g(c,n) >= t }`. `t = 2` is *relevant*, `t = 3` is *essential* (FS 13.3) |
| **Evidence cell** | A **derived** (never stored) tuple for a need (section 12): **entity-level** `(n, d, s)` — the unit of the primary Evidence Recall — and, as a predefined stratum, **product-level** `(n, d, s, product)`. The two are never mixed in one denominator |

### 5.2 Primary unit: the chunk

The primary unit is the **chunk**, because it is the unit of the Ground Truth (FS 3.2, 22.1: *"Controlled retrieval will be evaluated at chunk level; document, entity and need-level views are derived"*) and because a chunk is condition-complete and self-sufficient (FS 11). A chunk MUST be indexed and ranked as an indivisible unit.

### 5.3 Relation Query → chunks → documents → entities → Information Need

```text
Query q ──need(q)──► Information Need n
   │
   └─► ranked list L(q,r) of ALL chunks of the corpus (retriever r)
          chunk c ──doc(c)──► Document ──owner──► Entity (publisher)
          chunk c ──annotations a(c,n,d)──► subject attrib(a) ──► Entity (subject)   [evaluation only]
          chunk c ──g(c,n)──► corpus-derived relevance for need n                     [evaluation only]
```

- **Chunks → documents.** A document view MAY be derived for reporting: documents ordered by the best rank among their chunks, ties by the tie-breaking key of section 18. No document-level metric is defined in version 0.1.0.
- **Chunks → entities.** Entity views MUST use `attrib(a)` and the support rules of FS 14.2 (`g_e`, affirmative polarity, scopes `property` and `product`); `Chunk.entity_id` MUST NOT be used alone to attribute evidence.
- **Documents and entities are never retrieved units.**

### 5.4 No new models

No new entity or data-model record is introduced. The evidence cell, the ranked list and the run record (section 16) are **derived or run artefacts**, not Ground Truth records. Justification: introducing a stored layer would create a second source of truth that could contradict the annotations (FS 3.1, D-6).

## 6. Corpus

### 6.1 Definition

> **Controlled Corpus = the frozen, versioned, hashed corpus of the Lab.**

A run MUST be refused unless **all** of the following hold:

| # | Condition | Check |
|---|---|---|
| C-1 | The dataset manifest has `status = frozen` | `dataset.json` |
| C-2 | The hash manifest verifies: every file is byte-identical to `MANIFEST.sha256` | `python -m data.integrity verify <dataset dir>` |
| C-3 | The dataset validates with **zero** issues | `validate_dataset` (the manifest-driven rules, including `query_no_entity_bias` and `subject_attribution`) |
| C-4 | Identity is `dataset_id@version#hash`, where **hash = SHA-256 of the bytes of `MANIFEST.sha256`** (that file hashes every data file and `dataset.json`) | recorded in the run record |

Example (descriptive; Hospitality, this checkout): `hospitality_es_hotels@0.3.2#a4be650d7f5e6999ac98efacda71139bfbbe88c19ef76fc625d1bdaad9f02603`.

### 6.2 What is indexed

| Rule | Statement |
|---|---|
| R-1 | The indexed text of a chunk is **`Chunk.text` only**, unchanged. **No** document title, URL, entity name, source class, metadata or annotation text is added |
| R-2 | **Every** chunk of every document is indexed: OFFICIAL, REGULATORY_PUBLIC and EXTERNAL; superseded documents; unannotated chunks; `corporate_information` (hard negatives). The corpus is the whole `chunks` file |
| R-3 | The corpus is **closed**: a retriever MUST NOT read the open web, any external corpus, any non-pre-registered source or any document outside the dataset. Network access during a run is **disabled** |
| R-4 | A retriever MUST NOT read the Ground Truth, entity roles, `source_class`, `document_type`, dates or `document_status`. **No metadata filtering or boosting** exists in version 0.1.0. Metadata-aware retrieval would be a separately registered retriever |
| R-5 | Superseded chunks stay in the corpus (they are intended distractors); their derived grade is 0 (FS 13.2). The denominators of FS 18.6 are unaffected |

The corpus snapshot date (`as_of`) and the capture window (FS 16) are recorded in the run record. The corpus is a **captured representation** of public sources and is **never** the index or the accessible corpus of an Answer Engine (Charter 6).

## 7. Query protocol

| Rule | Statement |
|---|---|
| Q-1 **Source** | Queries are the `Query` records of the frozen dataset (Financial Services: `Q_101…Q_115` after the D-3 validation; 5 needs × 3 variants). They derive from the Information Needs and were designed under the controlled-variation protocol (FS 7.1), not for any retriever |
| Q-2 **Retrieval string** | The string passed to a retriever is **`Query.text`**, exactly as stored. `Query.context` MUST NOT be concatenated (it is shared metadata of a need; adding it would be a form of expansion) |
| Q-3 **Language** | Spanish (`language = es`). No translation |
| Q-4 **Normalisation** | The same normalisation as the corpus side of each retriever (section 8); no other |
| Q-5 **Forbidden** | Expansion, rewriting, synonyms, stemming beyond what a retriever's preprocessing defines, pseudo-relevance feedback, spelling correction, and any LLM-produced text |
| Q-6 **Identity across retrievers** | When retrievers are compared, they MUST receive **the same query string**. A retriever-**intrinsic** representation (for example a model's required query prefix) is allowed **only** if it is part of its registered configuration and is not a transformation of the query's content |
| Q-7 **Transformation studies** | A study of query transformation is a **separate pre-registered experiment** named `QT-<id>`, in which the transformation is applied identically to all compared retrievers |
| Q-8 **Neutrality** | Section 15 |

All queries of the dataset are evaluated; none is dropped. Per-query values are always retained.

## 8. Retriever families

### 8.1 Registry rule

A retriever is an **immutable** tuple `(retriever id, specification version, configuration hash)`. Any change of any parameter creates a **new** retriever id. The registry of version 0.1.0 has **three** retrievers and **no tuned parameter** (section 19).

**The registry is closed.** Adding, removing or changing any retriever, model, parameter, cut-off `K`, threshold, fusion, metric, gain function, peer set, `π` or evidence-cell definition **after any evaluation result exists** creates a **new experimental configuration**: it requires a new pre-registration and is labelled *post hoc*; the earlier configuration and its results remain reported (sections 19 and 20).

| Id | Family | Summary |
|---|---|---|
| **LEX-1** | Lexical | BM25 (Lucene formulation) over `PRE-1` tokens |
| **DEN-1** | Dense | Bi-encoder, exact cosine similarity, no approximation |
| **HYB-1** | Hybrid | Reciprocal Rank Fusion of LEX-1 and DEN-1 |

**Reference values (not retrievers):** *chance* values are computed analytically (appendix C) and *ceilings* from the Ground Truth. No random retriever is run.

### 8.2 Common preprocessing `PRE-1` (used by LEX-1)

`PRE-1`: Unicode NFKD → remove combining marks → casefold → tokens = maximal runs matching `[0-9a-z]+`. **No stopword list. No stemming. No lemmatisation.**

Justification: `PRE-1` is the **same normalisation the Lab already uses** to detect entity mentions in queries (`validation._entity_tokens`; FS 24.9.1), so query neutrality (section 15) and lexical matching share one definition. Known limitation, to be reported: no stemming means morphological variants do not match (appendix C, TV-LEX-1: the plural `comisiones` has document frequency 0 against `comision`); accents are folded, so `ñ` folds to `n`. Every character outside `[0-9a-z]` after these steps is a **separator**: symbols such as `€` and `%`, apostrophes, hyphens and decimal commas split or remove tokens (`2,5 %` yields the tokens `2` and `5`), which loses information that is relevant in banking text. This is also reported as a limitation. **Test requirement for the implementation phase:** `PRE-1` MUST give exactly the same tokens as `data.validation._entity_tokens` on a fixed fixture (verified on 2026-10-05 that the two definitions coincide).

### 8.3 LEX-1 — lexical retrieval

**Formula (normative).** For a query with distinct token set `Q` and a chunk `c` with token list `t(c)`:

```text
score(q,c) = Σ over w in Q of  IDF(w) · ( tf(w,c) · (k1 + 1) ) / ( tf(w,c) + k1 · (1 − b + b · len(c) / avgdl) )
IDF(w)     = ln( 1 + (N − n_w + 0.5) / (n_w + 0.5) )
```

`N` = number of chunks of the corpus; `n_w` = number of chunks containing `w`; `len(c)` = token count of `c`; `avgdl` = mean token count over the corpus; terms with `n_w = 0` contribute 0. **Parameters: `k1 = 1.2`, `b = 0.75`.** Query-term multiplicity is ignored (distinct tokens).

**Arithmetic and order (normative, for bit-reproducibility).** IEEE-754 binary64 throughout. `avgdl` = (integer total of token counts) / `N`. `IDF(w)` is the natural logarithm of the binary64 value `1.0 + (N − n_w + 0.5) / (n_w + 0.5)` (in Python, `math.log`). The sum over `Q` is evaluated in **ascending lexicographic order of the token**: floating-point addition is not associative and the iteration order of a set of strings differs between processes.

Justification of the parameters: the widely documented defaults of the Lucene/Elasticsearch implementation, chosen **a priori and not tuned** on any Lab data. The Lucene IDF form is non-negative for every `n_w`.

**Implementation approach (for a later phase).** A **reference implementation of the formula above in pure Python** (standard library, no dependency) is the **instrument**. Any BM25 library (for example `bm25s` with its Lucene variant, or Lucene through Pyserini) MAY be used only as an **independent cross-check** and MUST reproduce test vector **TV-LEX-1** (appendix C) to a relative tolerance of 1e-9. Rationale: BM25 libraries differ in IDF form, term-frequency handling and flooring (for example `rank_bm25` uses another IDF with an epsilon floor); the formula, not a library name, is normative.

**Zero-score tail.** Chunks with `score = 0` are kept in the ranking, ordered by section 18. The harness MUST record, per query, the number of chunks with `score > 0`; ranks beyond it carry no lexical information and a report MUST flag any query for which fewer than K chunks have `score > 0`.

### 8.4 DEN-1 — dense retrieval

**Concept.** A bi-encoder maps a query string and each chunk text to vectors; the score is the cosine similarity.

| Element | Specification |
|---|---|
| Embedding | The model's dense sentence/passage embedding, produced exactly as its model card prescribes (pooling, normalisation, required prefixes). **The pooling mode, the normalisation, the prefix strings and the maximum length are written explicitly in the Configuration Manifest** (provisional values below). No fine-tuning |
| Text encoded | `Chunk.text` with **Unicode NFC only** (no case folding, no accent removal) plus the model's **passage prefix** if required; the query is `Query.text` (NFC) plus the model's **query prefix** if required. Prefix strings are part of the configuration |
| Dimension | The model's native dimension; recorded |
| Truncation | **None.** If any chunk or query exceeds the model's maximum input length under its tokenizer, the configuration is **invalid** (a model that does not satisfy criterion M4 below is not eligible). The length of an input is the token count of the **exact string passed to the model** (NFC text plus prefix) **including the tokenizer's special tokens** |
| Similarity | **Cosine similarity**: both vectors are L2-normalised (in binary64) and the score is their dot product in binary64 |
| Search | **Exact** scoring of every chunk (brute force). No approximate nearest-neighbour index |
| Numerics | float32 model inference, **CPU only**, batch size **1** (no padding), model in evaluation mode (no dropout), deterministic algorithms enabled, thread count fixed (**at most 8**) and recorded; the environment policy is **ENV-1** (section 10.1) |
| Hosting | Local weights, downloaded **once** at a **pinned immutable revision**, SHA-256 of each weight file recorded, then run **offline**. No hosted or API model |

**Model selection rule `MSR-1`.** The model MUST NOT be chosen because it performs well on Lab data or on any benchmark. It is chosen by **criteria fixed before any retrieval result exists**:

| # | Criterion |
|---|---|
| M1 | Openly downloadable weights under a permissive licence (MIT, Apache-2.0 or BSD) allowing local research use |
| M2 | Multilingual **by training design**, including Spanish, **as documented on its model card** (the card's text or metadata). The primary publication is **not** a substitute for the card (owner decision BD-1a: the rule is applied exactly as written) |
| M3 | A public **immutable revision** (commit hash) and a reproducible tokenizer |
| M4 | A maximum input length **≥ the longest chunk of the frozen corpus in tokens** under the model's own tokenizer (no truncation). **M4 depends on the frozen corpus** and is evaluated on it (below) |
| M5 | Runs on **CPU in float32** within the resource budget of **ENV-1** (section 10.1). **M5 is `NOT MATERIALIZED` until the model has really run under ENV-1** (CPU, float32, batch size 1, at most 8 threads, 8 GB RAM target) on the frozen corpus and the evidence is recorded; the size of the weight file is only a prior sanity check and is never a pass (owner decision C-2) |
| M6 | Not a hosted/API model |
| M7 | The decision is made **without** any retrieval result on Lab data. It is an **explicit, recorded attestation** (who or which process, when, the identity of the artefacts covered, the result); there is no automatic verification (owner decision C-3) |

*Candidate pool* (closed; fixed before selection; facts verified against each model's files on 2026-10-05): `BAAI/bge-m3` (dense component), `intfloat/multilingual-e5-base`, `intfloat/multilingual-e5-large`. Among candidates satisfying M1–M7, the **deterministic tie-break** is: **largest maximum input length** (it avoids silent truncation), then **alphabetical order of the repository id**.

> **Application of `MSR-1` (facts verified on 2026-10-05; rule applied literally by owner decision BD-1a).** The facts the rule uses (licence, languages, maximum input length, embedding dimension, prefix requirements, pooling, revision hash) were **verified against the primary model files** of each candidate; sources, values and consultation date are in `docs/CONTROLLED_RETRIEVAL_G4_CLOSURE_AUDIT.md`. Result: **`BAAI/bge-m3` is not selected under the rule as written**: M2 requires Spanish to be documented on the model card; its card says "more than 100 working languages" but names no language and has no language metadata. `intfloat/multilingual-e5-base` and `intfloat/multilingual-e5-large` satisfy M1–M3 and M5–M7 (their card metadata lists `es`). Both tie on maximum input length (512 tokens), so the alphabetical tie-break gives **`intfloat/multilingual-e5-base`** as the **provisional** output of the rule. The rule is the decision; the name is its output.
>
> **Three stages of the DEN-1 decision (owner decision BD-1b).**
> 1. *Rule* — M1–M7 and the tie-break, fixed in this section. The candidate pool is **closed**.
> 2. *Provisional identity* — `intfloat/multilingual-e5-base`. It is **not yet the model that will be executed**: it is the output of the rule on facts verified without any corpus.
> 3. *Materialisation* — M4 depends on the **frozen corpus**. When the Financial Services corpus is frozen, and **as part of the design record (stage 1 of the pre-registration, section 20)**, the token length of every chunk and query (exact string passed to the model, special tokens included) is computed under the tokenizer of each eligible candidate, and the resulting decision is recorded in the Pre-registration Record. This is a property check of the corpus: it tokenises text, runs **no retrieval**, and is neither a verification run nor an evaluation run (section 19). Because both eligible candidates have the same 512-token limit, the outcome of M4 is the same for both.
>
> **No-eligible-model clause.** If, on the frozen corpus, **no candidate satisfies M4**, **DEN-1 is not executed for that dataset** (and HYB-1, which fuses DEN-1, is not executed either). The report states: **"Dense retrieval unavailable under the preregistered model-selection protocol."** No alternative model, truncation, re-chunking or relaxed criterion is introduced after observing the corpus or any result; a different protocol is a new specification version and a new pre-registration.
>
> **Provisional manifest values of `intfloat/multilingual-e5-base`** (verified 2026-10-05; they become final only through stage 3): revision `d128750597153bb5987e10b1c3493a34e5a4502a`; weight file `model.safetensors`, SHA-256 `a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7`; pooling **mean** over the last hidden state with the attention mask; normalisation **L2**; prefixes **`"query: "`** for queries and **`"passage: "`** for chunks (trailing space included); dimension 768; maximum input length 512 tokens; tokenizer files at the same revision. Any difference found when the files are downloaded invalidates the provisional values and is reported, never silently corrected.

### 8.5 HYB-1 — hybrid retrieval

**Method: Reciprocal Rank Fusion (RRF), equal weights, over the full rankings of LEX-1 and DEN-1.**

```text
score_RRF(c) = 1 / (60 + rank_LEX-1(c))  +  1 / (60 + rank_DEN-1(c))        ranks are 1-based, over ALL N chunks
```

Order by `score_RRF` descending, then section 18. The constant 60 is the value of the original RRF proposal (Cormack, Clarke and Büttcher, 2009) and is **not tuned**.

**How the lists are formed and combined (normative).**
- Each input is the **total order over all `N` chunks** produced by LEX-1 or DEN-1 **after `TIE-1`** (section 18). A chunk therefore **appears in both lists**: there is no "chunk missing from a list" case, and `rank` is always defined.
- The "equal weights" are the constants 1 of the formula above. They are **not parameters** and do not appear in the Configuration Manifest as free values.
- RRF scores are computed with IEEE-754 binary64 division (correctly rounded), in the fixed order `LEX-1 term + DEN-1 term`. Equal scores (for example ranks `(1,3)` and `(3,1)`) are resolved by `TIE-1`.
- **Zero-score tail.** Chunks with a LEX-1 score of 0 are ordered among themselves by `TIE-1`, and that rank enters the RRF sum. It is deterministic and unrelated to relevance, but it carries no lexical information. It is **kept as specified**; a different treatment would be a different retriever id. For every query the report MUST state whether any HYB-1 top-`K` chunk has a LEX-1 score of 0.

| Alternative | Why not in version 0.1.0 |
|---|---|
| Weighted score fusion | Requires score normalisation across incommensurable scales (unbounded BM25 versus bounded cosine) **and** a weight, which would need tuning data and would break the zero-tuning protocol (section 19) |
| Learned fusion / reranker | Needs training data; out of scope |

The choice is **pre-registrable**: a different fusion is a different retriever id and a new pre-registration.

### 8.6 What the registry does not do

It does not rank retrievers, declare one "best", or select one for later use. Comparisons are **descriptive and paired** (same queries, same corpus). Selecting a retriever for any downstream purpose requires a **new** pre-registered experiment.

## 9. Ranking

| Concept | Definition |
|---|---|
| **Retrieval** (Controlled) | Assigning a **score** to **every** chunk for a query, by a retriever of the registry |
| **Ranking** (Controlled) | Converting scores into a **total order** of all `N` chunks: ordering rule, tie-breaking (section 18) and, for HYB-1, rank fusion |
| **Ranked list** `L(q,r)` | The permutation `(c_1, …, c_N)` of all chunks; `rank(c)` is the 1-based position |
| **Retrieved at K** | `rank(c) <= K`. A cut-off of the ranked list, **never** a different computation |
| **Top-K** | The first `K` elements |
| **Score** | Internal to a retriever. **Scores are not comparable across retrievers**; only ranks are |

- The ranking depth is **`N`** (the full corpus); `K` is applied only at evaluation. This makes every metric recomputable at any `K` from one stored ranking.
- **No reranking stage** exists in version 0.1.0. Controlled Ranking consists of the ordering rule and the fusion.
- **Position of the relevant evidence** is `pos` as defined in sections 12–14, always in `L(q,r)`.

> **Rank in our system is not the ranking of an Answer Engine.** No statement may equate them.

## 10. Parameters

**Principle: no relevant parameter may remain implicit during the experiment.** Every parameter belongs to a **Configuration Manifest** (canonical JSON: sorted keys, UTF-8, no insignificant whitespace). Its **configuration hash** is the SHA-256 of that canonical text.

| Parameter | LEX-1 | DEN-1 | HYB-1 |
|---|---|---|---|
| Version | `LEX-1`, spec 0.1.0 | `DEN-1`, spec 0.1.0 | `HYB-1`, spec 0.1.0 |
| Implementation | Pure-Python reference of the formula (+ optional cross-check library, name and version) | Library name + exact version (recorded in the execution addendum, section 20) | Reference implementation of RRF |
| Model / weights | n/a | `MSR-1` output; repository id; **immutable revision hash**; SHA-256 of each weight file; licence | n/a |
| Tokenizer | `PRE-1` | The model's own tokenizer (name, revision) | n/a |
| Preprocessing | `PRE-1` (NFKD, strip marks, casefold, `[0-9a-z]+`) | NFC only; model prefixes | n/a |
| Stopwords / stemming | **none / none** | n/a | n/a |
| Parameters | `k1 = 1.2`, `b = 0.75`, IDF = Lucene form, distinct query terms, ascending-token summation | Pooling mode, normalisation, prefix strings and maximum length written explicitly (provisional values in 8.4); native dimension | RRF constant `60`; inputs LEX-1, DEN-1 (weights are the constants 1, not parameters) |
| Similarity | BM25 score | Cosine (both vectors L2-normalised in binary64; dot product in binary64) | RRF score |
| Normalisation | none | L2 | none |
| Seed | n/a (no randomness) | `0` recorded (inference is deterministic; the seed is recorded for completeness) | n/a |
| Numerics / hardware | binary64; CPU; model not used | float32 inference; CPU; batch size 1; fixed thread count (≤ 8); deterministic algorithms; hardware (CPU model, cores, RAM) recorded; **GPU not used** (ENV-1) | binary64; CPU |
| Text used | `Chunk.text` | `Chunk.text` | `Chunk.text` (through its inputs) |
| Ranking depth | `N` | `N` | `N` |
| Evaluation `K` | primary `K = 10`; reported set `{1, 3, 5, 10, 20}` | same | same |
| Tie-breaking | section 18 | section 18 | section 18 |

**Justification of `K`.** `K = 10` is the primary cut-off because the Financial Services specification names Recall@10 as the reference of its coverage criterion ("20 positives keep Recall@10 and nDCG non-degenerate": FS 27.2, Q-Coverage) and because it is not tuned. The set `{1, 3, 5, 10, 20}` is **always reported** so no conclusion depends on one `K`. Every `K` MUST satisfy `1 <= K <= N`.

**Software environment (recorded per run).** Python version, **`unicodedata.unidata_version`**, operating system, the exact versions of every package (lockfile hash), thread count, CPU model. Network disabled.

### 10.1 Environment policy ENV-1 (owner decision D-E)

| Element | Condition |
|---|---|
| Hardware | **CPU only**; **no GPU** |
| Threads | fixed number, **at most 8**, identical in the two runs of the determinism check, recorded |
| Memory | target **8 GB** of RAM |
| Inference | **local**; **no external API** and no hosted model |
| Network | **offline after the one-time download** of the model at the pinned revision |
| Artefacts | every weight and tokenizer file **verified by SHA-256** against the pre-registered value |
| Numerics | float32 model inference; batch size 1 |

ENV-1 is an **experimental condition of reproducibility and comparability, not a performance optimisation**. If the implementation later shows that the selected model cannot run reasonably under this budget, **the budget is not changed silently**: a new methodological decision is opened and, if the budget changes, a new pre-registration is required. GPU, hosted or API configurations are outside the primary configuration; any such configuration would be separately pre-registered and subject to the non-determinism protocol (section 17).

## 11. Metrics

All metrics are **metrics of our controlled retrieval**. They are **never** reported as metrics of an Answer Engine. Notation: for a query `q` with need `n = need(q)`, ranked list `L = L(q,r)`, threshold `t` in {2, 3}, `R = R_t(n)`, `g_i = g(c_i, n)`.

**Thresholds.** `t = 2` ("relevant", FS 13.3) is **primary**; `t = 3` ("essential") is **reported alongside**. No other threshold is registered. **Threshold-based metrics** (Hit Rate, Precision, Recall, MRR and Evidence Recall) use **only the order of the grades**, through the condition `g >= t`; they make no assumption about the spacing between grades. nDCG uses the full grades (below) and is the only metric that needs such an assumption.

| Metric | Definition | Denominator | Defined when |
|---|---|---|---|
| **Hit Rate@K** | `1` if at least one of the first `K` chunks has `g >= t`; else `0`. Aggregated as the mean over queries | one per query | `R` non-empty |
| **Precision@K** | `count(i <= K : g_i >= t) / K` | **`K`** (fixed; never the number "retrieved") | `R` non-empty |
| **Recall@K** (chunk recall) | `count(c in R : rank(c) <= K) / count(R)` | **`count(R_t(n))`**, chunks | `R` non-empty |
| **MRR** | mean of `RR(q) = 1 / i*`, where `i*` is the **smallest `i` with `g_i >= t`** ("first relevant result"). Computed over the **full** ranked list (no cut-off) | one per query | `R` non-empty |
| **nDCG@K** | `DCG@K / IDCG@K`, `DCG@K = Σ_{i=1..K} G(g_i) / log2(i + 1)`; `IDCG@K` is the same sum over the grades of **all chunks for need `n`** sorted in non-increasing order | `IDCG@K` | `IDCG@K > 0`, i.e. some chunk has `g >= 1` |
| **Evidence Recall@K** | Section 12 | evidence **cells** | cells exist |

### 11.1 Recall@K versus its ceiling

If `count(R) > K`, `Recall@K` cannot reach 1: its **ceiling** is `min(1, K / count(R))`. Every report MUST print the ceiling next to `Recall@K` (the Financial Services readiness criterion asks for at least 20 relevant chunks per need, so `Recall@10 <= 0.5` there). No normalised variant is added; the ceiling is a reference value, not a metric.

### 11.2 nDCG: the gain function

The relevance grades are **ordinal** (3 essential, 2 useful, 1 marginal, 0 not useful; FS 13.2): they say which chunk is more useful, not by how much. A gain function `G` imposes an assumption about the **spacing** between grades; it is **not a property of the Ground Truth**, and **neither gain below is neutral**: linear gain treats the step 0→1 as equal to the step 2→3, and exponential gain gives the top grades a disproportionate weight. This specification does **not** claim that any step between grades is equivalent to another.

| Gain `G(g)` | Assumption about the spacing of grades | Use |
|---|---|---|
| `G(g) = g` (**linear**) | Equal spacing between consecutive grades | **Primary** (`nDCG_lin`): the conventional default, which preserves the order of the grades without exponential amplification. This is a convention, not neutrality |
| `G(g) = 2^g − 1` (**exponential**) | Convex: higher grades are worth disproportionately more | **Registered sensitivity** (`nDCG_exp`) |

Rules: (1) a difference between retrievers is reported as **gain-robust** only if the **direction of the conclusion agrees** under both gains; otherwise it is reported as **gain-sensitive**. (2) An nDCG difference is interpreted **only under the stated gain** and never as "x % more useful". (3) A stale (superseded) chunk has `g = 0`: this is a temporal-utility statement, not a claim that its content was false (FS 13.2).

### 11.3 Aggregation and reporting

1. **Per query** values are stored.
2. **Per need** = mean over the need's defined variant values.
3. **Overall** = macro-mean over needs, reported **with** and **without** the control need IN_104 (FS 6.4). Never only the macro-mean: per need and per `variation_type` tables are mandatory.
4. Each aggregate reports `n_defined` and `n_excluded` (section 13).
5. **The unit of replication is the Information Need**, not the query: the three variants of a need share one relevant set and are **not independent**. With 5 needs (4 without IN_104) **no inferential claim** is made; results are descriptive, paired by query, with per-need minimum and maximum.
6. **Reference values** are printed with every table: the analytic chance values (appendix C) and the ceiling.

## 12. Evidence Recall

### 12.1 What "retrieving the correct evidence" must mean

The Ground Truth does **not** say "this chunk is the answer": it says which chunks are suitable evidence for which **dimension** of a need and **about which subject** (FS 12, 14). A need's answer requires evidence **across dimensions** and, for an entity-agnostic query, **across entities**. `Recall@K` counts chunks and therefore **rewards redundancy** (ten near-duplicate chunks about one fact count ten times). **Evidence Recall measures how much of the distinct evidence is retrieved: it measures coverage of distinct Ground-Truth evidence cells, not answer completeness.**

### 12.2 Options considered

| Option | Verdict | Reason |
|---|---|---|
| Any chunk with `g >= t` (chunk recall) | **Kept as `Recall@K`**, not as Evidence Recall | Redundancy-sensitive; ignores dimensions and subjects |
| *All* chunks needed (every relevant chunk) | Same as `Recall@K` | No additional information |
| **Evidence per dimension only** | Rejected as primary | Merges entities: one entity's chunk would "cover" another's evidence, against FS 14.2 |
| **Evidence per (dimension, subject)** | **Chosen** | Respects the dimension structure of the needs **and** subject attribution (FS 10.3); one qualifying chunk covers a cell, so redundancy does not inflate it |
| Conditional evidence handled as ordinary | Rejected as the only treatment | A chunk of a cell that states an unconditional fact could "cover" a cell whose strongest evidence is conditional and miss the condition; handled by a **stratum** (12.4) |
| Per (dimension, subject, product) | **Predefined stratum** (owner decision D-P), **not the primary** | Registered now so that it is not a post hoc choice. `product_label` is specified (FS 12.2) but **not yet implemented**; Hospitality has none. Reported when `product_label` exists; never a replacement of the primary (12.4.1) |

### 12.3 Formal definition

For a need `n`, define for every annotation `a` of need `n` the **evidence subject**:

```text
subj*(a) = attrib(a)   if evidence_scope(a) is "property" or "product"
         = ⊥           otherwise                                   (brand, format, locality, sector)
```

A chunk `c` **qualifies** for the cell `(d, s)` at threshold `t` when its document is **not** `superseded` and some annotation `a` of `c` has need `n`, dimension `d`, `subj*(a) = s` and `base(a) >= t` (`base` as in FS 13.2). Then:

```text
Q_t(n,d,s) = set of chunks qualifying for the cell (d,s)
C_t(n)     = set of cells (d,s) with Q_t(n,d,s) non-empty                    ("evidence cells of need n")
covered_K  = a cell is covered at K when some chunk of Q_t(n,d,s) has rank <= K in L(q,r)

Evidence Recall_t@K (q,r) = count(covered cells) / count(C_t(n))                         undefined when C_t(n) is empty
```

**Evidence covered @ K (definition).** A cell `(n, d, s)` is **evidence covered @ K** when at least one chunk that (i) belongs to the Information Need `n` (through an annotation of need `n`), (ii) corresponds to the dimension `d`, (iii) corresponds to the subject `s`, (iv) carries sufficient evidence (an annotation of type `evidence`), (v) has sufficient base (`base(a) >= t`), (vi) is not stale (its document is not `superseded`) and (vii) meets the pre-registered threshold `t`, appears within the first `K` results of **our** controlled ranking `L(q,r)`.

**Explicitly outside the meaning of "covered":** that the Information Need is answered; that an Answer Engine used the evidence; that all the evidence was retrieved; that all the conditions or products of the cell were retrieved; that the entity should be recommended. **Evidence Recall measures coverage of distinct Ground-Truth evidence cells, not answer completeness.**

**Consistency with the derivation.** Because `g(c,n)` is the maximum `base` over a chunk's annotations, `R_t(n)` is exactly the union of all `Q_t(n,d,s)`: **every relevant chunk belongs to at least one cell**, and Evidence Recall and `Recall@K` are computed from the **same** Ground Truth.

**What counts as evidence.** Annotations of type `evidence` with `base >= 2` (strength and relevance both at least medium) qualify at `t = 2`; `claim` and `inference` annotations have `base <= 1` and **never** qualify; `noise` never qualifies. `absent` and `typical` statements **do** qualify (they are relevant to the need; FS 12.3).

### 12.4 Strata (reported alongside, never replacing the primary value)

| Stratum | Cells | Covered when |
|---|---|---|
| **Overall** (primary) | all cells of `C_t(n)` | any qualifying chunk of the cell is in the top `K` |
| **Conditional** | cells with at least one qualifying annotation of polarity `conditional` | a qualifying chunk **with a `conditional` annotation of that cell** is in the top `K` (retrieving only an unconditional chunk does **not** cover it) |
| **Absent-only** | cells whose qualifying annotations are all `absent` | as overall |
| **Source class** | cells with a qualifying chunk from a document of the class | a qualifying chunk **of that class** is in the top `K` |
| **Essential** | `t = 3` | as overall at `t = 3` |
| **Product-level** (predefined, D-P) | **product-level cells** `(n, d, s, product)` only (12.4.1); **its own denominator** | a qualifying chunk of the product-level cell is in the top `K` |

### 12.4.1 Product-level Evidence Recall (predefined stratum; owner decision D-P)

Entity-level Evidence Recall (the primary value) uses the cell `(n, d, s)`: if one subject has evidence about several **products** for the same dimension, they form **one** cell, which is covered by a chunk of **any** of them. **Entity-level Evidence Recall can therefore hide differences between several products of one entity.** For that reason a product-level stratum is registered now, not after seeing results.

- **Cell.** For annotations with `evidence_scope = product` **and** a `product_label` (FS 12.2): the cell `(n, d, s, p)`, where `p` is the label compared **after the normalisation of FS 12.2** (case, accents, punctuation and repeated whitespace ignored, "exactly as in 24.9.1", i.e. the same token sequence as `PRE-1`). Two different normalised labels are different products (FS 12.2).
- **Value.** `ER^prod_t@K = count(covered product-level cells) / count(product-level cells)`, with the coverage rule of 12.3 applied to the product-level cell.
- **Denominators are never mixed.** The product-level denominator contains **only** product-level cells; `property`-scope cells (which have no product) and other scopes are **not** in it, and product-level cells are **not** added to the entity-level denominator. The entity-level definition and its denominator are **unchanged**.
- **Defined when** the dataset carries `product_label` for at least one qualifying product-scope annotation of the need. Otherwise it is `undefined`: reason `product_label_unavailable` (the dataset has no `product_label`; always the case for Hospitality) or `no_product_cells` (the need has no qualifying product-scope annotation).
- **Status.** It is a **stratum**, reported alongside the primary value. It MUST NOT be promoted to a primary metric because of its values; any such change is a new experimental configuration (section 8.1).
- **Requirement.** It needs `product_label` to exist in the data model and in the dataset: an **implementation prerequisite** (section 24), not a methodological open point.

### 12.5 Entity-level Evidence Recall (controlled entity participation)

For a subject entity `e`: `ER^aff_e@K` uses only cells `(d, e)` that have at least one qualifying **affirmative** annotation (polarity `exists` or `conditional`; the support rule of FS 14.2). It is the metric behind *controlled entity participation* (FS 22.1). Defined only when such cells exist (section 13).

**Coverage of an `ER^aff_e` cell (owner decision C-4).** `covered(cell, K) = exists qualifying chunk within the top K`. The covering chunk must itself have the right need, subject, dimension, **affirmative** polarity (`exists` or `conditional`), scope (`property` or `product`) and a base of at least `t`, and must not be stale; in a source-class stratum it must meet that source condition; in the product-level stratum it must carry the same normalised `product_label`. **A majority of chunks, redundancy, a second source or a second document is not required**, and a chunk whose only annotation of the cell is an `absent` statement does not cover it. The rule is independent of the number of chunks, of Recall, of Precision and of any Answer Engine ranking.

### 12.6 Relation to Recall@K

| | `Recall@K` | `Evidence Recall@K` (entity-level, primary) |
|---|---|---|
| Unit | chunk | evidence cell (need, dimension, subject) |
| Denominator | `count(R_t(n))` | `count(C_t(n))` |
| Redundant chunks | each counts | one covers the whole cell |
| A chunk qualifying for several cells | counts once | covers **all** of its cells (it does contain that evidence) |
| Equal when | every relevant chunk belongs to exactly one cell and every cell has exactly one qualifying chunk | |

Because a chunk can belong to several cells and a cell can have several chunks, the two metrics can differ in **either direction**.

### 12.7 Needs with several evidences (illustrative)

A need has one chunk with `g = 3`, two with `g = 2` and five with `g` 0 or 1. If `c1` (g=3) and `c2` (g=2) are evidence for the same cell and `c3` (g=2) for another, then `R_2 = {c1,c2,c3}` and `C_2` has two cells. Retrieving only `c1` gives `Recall = 1/3` and `Evidence Recall = 1/2`; retrieving `c1` and `c3` gives `2/3` and `2/2` (appendix C). The five low-grade chunks affect neither (they are distractors for `Precision@K`).

### 12.8 Limitations and assumptions of Evidence Recall (to be stated in reports)

1. **Single-chunk sufficiency.** A cell is covered by one chunk that qualifies by itself; chunks are condition-complete (FS 11). Evidence that only exists as the combination of several chunks is not modelled.
2. **Equal weighting.** Every cell weighs the same; cells are not weighted by importance (the `essential` stratum at `t = 3` is the only partial answer). A cell can be necessary or alternative for answering a need: Evidence Recall does not say which.
3. **Positive but insufficient annotations.** `claim` and `inference` annotations (`base <= 1`) never qualify at `t >= 2` and do not enter any denominator.
4. **Product masking.** Entity-level cells merge products (12.4.1); the product-level stratum is the declared complement.
5. **Duplicates.** Duplicates of one subject do not inflate a cell; duplicates attributed to different subjects form different cells (section 18).

### 12.9 Implementation contract (Finding F-1)

**Evidence Recall cannot be executed reproducibly until the evaluator can access the required annotation dimensions.** For each annotation the evaluator needs: the Information Need, the **dimension**, the attributed **subject** (`attrib(a)`), the **polarity** (to tell `conditional` and `absent` apart), the **scope**, `base(a)`, the **stale** state of its document, and the document's **source class**; for the product-level stratum also the normalised `product_label`. All of it exists in the stored `EvidenceAnnotation` records and document fields; `DerivedRelevance` currently does not retain the dimension and collapses `conditional` and `exists` into one boolean. **The minimum change is a derivation extension in code, without any change to the data model or to any dataset; it MUST leave `g`, `D`, `S` and `absent_stated` unchanged and be tested, including the check that `R_t(n)` equals the union of the chunks of the cells.** It is **BLOCKING for the implementation and execution of Evidence Recall** (an implementation precondition, section 24); it does **not** change any definition of this specification and is **not implemented** by it.

## 13. Undefined cases

**General rule.** A **zero denominator** is **never** converted to 0 %. The metric is `undefined`, with a **reason code**. Aggregates are means over **defined** items only; each reports `n_defined` and `n_excluded`; an aggregate with `n_defined = 0` is itself `undefined`.

**Two kinds of undefined.** (a) **Zero denominator** (for example Recall with no relevant chunk, `IDCG = 0`, no evidence cells). (b) **No positive exists**: Hit Rate, Precision and MRR have a non-zero denominator (`K`, or one per query) but would be 0 only because the corpus contains nothing relevant; a 0 would punish the retriever for a property of the corpus, so they are also `undefined`. In both kinds the value is never 0.

| # | Case | Metric status | Reason code | Why |
|---|---|---|---|---|
| U1 | `R_t(n)` empty (no chunk has `g >= t` for the need) | Recall, Hit Rate, Precision, MRR (and `ER`) **undefined at that `t`** | `no_relevant_evidence` | There is nothing to retrieve; a 0 would punish the retriever for a corpus property |
| U2 | `IDCG@K = 0` (no chunk has `g >= 1`) | nDCG **undefined** | `no_graded_evidence` | Normalisation impossible |
| U3 | `C_t(n)` empty | Evidence Recall **undefined** | `no_evidence_cells` | Same as U1 at cell level |
| U4 | Entity `e` in **S1** (`not_in_corpus` with `S(e,n) = 0`: no affirmative cell) | `ER^aff_e` **undefined** | `no_affirmative_evidence_in_corpus` | Nothing to retrieve for `e` (FS 22.2 rule 6) |
| U5 | Entity `e` in **S2** (`absent_stated`: only `absent` cells) | `ER^aff_e` **undefined**; its absent cells are reported in the **absent-only** stratum | `absent_stated_only` | A stated absence is a correct outcome, not missing support (FS 15) |
| U6 | Entity `e` in **S3** (`source_unretrieved`: capture failed) | `ER^aff_e` **undefined**; the pair is flagged `capture_incomplete` | `capture_failed` | The pair is unknown; excluded from entity-level conclusions (FS 15, 22.2). *`CaptureAttempt` is not implemented; until it is, the generic code `no_affirmative_evidence_in_corpus` is used* |
| U7 | Partial capture failure for an entity that has other evidence | defined on the existing cells; flagged `capture_incomplete` | `capture_incomplete` | The denominator reflects only evidence **present in the corpus** |
| U8 | Weak support only (`S(e,n) = 1`; claims/inferences) | `ER^aff_e` **undefined** at `t >= 2` | `weak_support_only` | No qualifying cell (FS 15: reported as weak support) |
| U9 | A dimension with no Ground-Truth evidence (`not_covered`) | contributes **no cell** | — | Coverage is reported separately (methodology, "Evidence Coverage classification"); it is **not** a recall of 0 |
| U10 | Stale-only cell (all qualifying chunks in superseded documents) | no cell at `t >= 2` (stale `g = 0`); reported as `stale_only` | `stale_only` | Temporal-utility statement (FS 13.2) |
| U11 | `K < 1` or `K > N` | **invalid configuration** | `invalid_k` | Refused before execution |
| U12 | Competitive position with fewer than two entities having support | **undefined** | `fewer_than_two_peers` | Section 14 |
| U13 | Product-level Evidence Recall: the dataset has no `product_label` | **undefined** | `product_label_unavailable` | 12.4.1 (always for Hospitality) |
| U14 | Product-level Evidence Recall: the need has no qualifying product-scope annotation | **undefined** | `no_product_cells` | 12.4.1 |

**Precedence of entity-level reason codes.** When more than one of U4–U8 applies to an entity, the code follows the order of the derived `support_status` (FS 15): `supported` (then `ER^aff_e` is **defined**) > `absent_stated` (U5) > `source_unretrieved` (U6) > `not_in_corpus` (U4 when `S = 0`; U8 when `S = 1`). In particular, an entity with `S = 1` **and** a stated absence is coded `absent_stated_only`. `PeerPct` (section 14) is **undefined** for an entity that has no affirmative cell, with the same code.

**Weak support at `t = 3` (owner decision C-5).** The state `weak_support_only` has **two distinct rules** that are never merged with each other or with `S = 0`, a 0 value, absence or irrelevance: **U8** applies exactly when `S(e,n) = 1` (claims/inferences only; any `t >= 2`); at `t = 3`, `S(e,n) = 2` (`0 < S < 3`) is the **additional rule C-5** (affirmative support exists but is below the essential threshold). For every value: `S = 0` -> U4 (`no_affirmative_evidence_in_corpus`); `S = 1` -> U8; `S = 2` -> defined at `t = 2`, `weak_support_only` by C-5 at `t = 3`; `S = 3` -> defined at both thresholds.

**Separation of absences (never mixed).** *No evidence for a need in the corpus* (U1, U3), *no affirmative evidence for an entity* (U4, U8), *absence stated by a source* (U5), *failed capture* (U6, U7), *no product evidence or no `product_label`* (U13, U14), *no annotation on a chunk* (grade 0, valid only inside the controlled corpus, FS D-12; not an undefined case) and *mathematical impossibility* (U1–U3, U11, U12) are different situations with different codes.

## 14. Competitive position

### 14.1 Why the term needs a definition

"Competitive" is meaningless without **what the position competes with**. In this specification:

> **The position of an entity's evidence is competitive relative to the evidence of the *other entities* that have supporting evidence for the *same need*, in the *same ranked list* of *our* system.**

It is **not** relative to another retriever, to an Answer Engine, or to an intuition of "a good position".

### 14.2 Options considered

| Definition | Verdict | Reason |
|---|---|---|
| Absolute top-K | Used as **C2** (Evidence Recall@K), **not** as C3 | Identical in form to retrieval within `K`; C2 and C3 would not be distinct conditions |
| Percentile of `N` | Rejected | Depends on corpus size; not comparable across datasets |
| Comparison **between retrievers** | Rejected | Measures retriever performance, not the standing of evidence |
| Position relative to **other evidence of the same entity** | Rejected | Not a competition |
| **Position relative to the peer entities' evidence** (peer-relative rank) | **Chosen** | It is what "competing for the same top slots" means for an entity-agnostic need, and it uses the Ground Truth's own entity attribution |
| A fixed, pre-registered absolute threshold on rank | Not a definition | A parameter, not an answer to "relative to what" |

### 14.3 Formal definition

For a query `q` (need `n`), a retriever `r` and the threshold `t`:

```text
E_n^t        = { e : S(e,n) >= t }                     entities with affirmative support at threshold t (FS 14.2)
pos(e)       = min { rank(c) in L(q,r) : g_e(c,n) >= t }       absolute position of the best qualifying chunk of e
PeerRank(e)  = 1 + count( e' in E_n^t, e' != e : pos(e') < pos(e) )            (equal positions share a rank)
PeerPct(e)   = ( PeerRank(e) − 1 ) / ( count(E_n^t) − 1 )                      in [0, 1]; 0 = best among peers
```

**Peer set.** `E_n^t` contains the **subject entities that have affirmative supporting evidence at the threshold for the need**; entities with role `source` are not subjects and never enter; entities with `S < t` (states S1, S2, S3 and weak support) stay outside. It is a function of the **frozen Ground Truth only**, so it is **known before any retrieval** and is never derived from a ranking, from our retrievers or from an Answer Engine.

**Competitive at level `π`** when `PeerPct(e) <= π`. `PeerPct` is **undefined** when `count(E_n^t) < 2` (U12). The parameter **`π` is a pre-registration parameter** of each study (this specification fixes the **form**, not the number) and **MUST NOT** be derived from observed ranks, nor calibrated on the performance of any retriever.

Rules for the three variants of a need: the rule that aggregates variants (for example "competitive in at least 2 of 3") is pre-registered.

**Reporting with every value.** `count(E_n^t)` (with exactly two peers `PeerPct` can only be 0 or 1) and the **number of qualifying chunks of `e`**. Residual risk, stated in reports: `pos(e)` is a **minimum** over a variable number of qualifying chunks, so an entity with more qualifying chunks has a mechanical advantage; the qualifying evidence may come from third-party (EXTERNAL) documents attributed to the entity.

### 14.4 What competitive position is not

> **The competitive position in the Controlled Retrieval is NOT a prediction of the position the evidence would have in an Answer Engine.** It describes the standing of an entity's evidence among its peers' evidence **in our ranked list for our query on our frozen corpus**.

`C2` (retrieval within `K`) and `C3` (peer-relative standing) are **deliberately different**: an entity can be competitive (best among peers) while not being retrieved within `K` at all, which is why the Black-Box Gap requires **both**.

## 15. Entity neutrality

**Requirement.** The retrieval harness MUST be usable for any set of entities (Financial Services: its ten subject entities; Hospitality: its ten hotels) **without per-entity logic**, and a neutral query MUST NOT be artificially favoured by an entity's name.

| Layer | Rule |
|---|---|
| **Query neutrality (input)** | Before any run, the harness MUST apply the Lab's whole-token mention detector `find_entity_mentions` to **the exact string passed to each retriever** — including any model prefix — using the `name`, `public_name` and `aliases` of **every** entity of the dataset. **One hit aborts the run.** The dataset-level rule `query_no_entity_bias` of `validate_dataset` (condition C-3) is the first gate; the run-time check is the second |
| **Existing tests** | The existing entity-bias tests (`tests/test_entity_bias.py`: NOVA versus `novedades`, `NOVA Direct`, `NOVA.`, accents, aliases) **continue to define the detector** and are **not modified**. Tests of the harness itself belong to the implementation phase and are new files |
| **Retriever neutrality** | No entity-specific parameter, boost, filter, stopword or alias expansion; the same configuration for every entity; no read of entity roles or names by a retriever |
| **Expansion** | Forbidden (Q-5): an expansion could reintroduce a name |
| **Reporting** | Results MUST be reported **per entity** (ER^aff, positions, `PeerPct`) in addition to aggregates |
| **Chunk-side name effects** | Neutral queries contain no names, but a **chunk** may contain its entity's name (lexical systems cannot match it through a neutral query; dense models may encode name prominence). The harness MUST report, per entity, the share of its chunks that contain an entity name (descriptive; whole-token rule) |
| **Optional pre-registered ablation `EN-MASK`** | The same run on a corpus in which tokens matching **any** entity name or alias are replaced by one neutral placeholder, applied **symmetrically to all entities**. It tests dependence on names; it is a separate registered configuration, never a replacement of the primary run |
| **Residual risks, to be stated in reports** | Differences in chunk length and verbosity between entities (BM25 length normalisation); document-type mix; multi-entity chunks; shared-text duplicates (section 18) |

## 16. Reproducibility

A retrieval run MUST be reconstructible from its **Run Record**:

| Group | Fields |
|---|---|
| Identity | `run_id`; **dataset id; dataset version; dataset hash (C-4)**; pre-registration id and hash |
| Instrument | retriever id; specification version; **configuration hash**; model name and **revision**; SHA-256 of weight files; tokenizer; preprocessing id; all parameters (section 10); seed(s); `K` set; thresholds `t`; tie-breaking rule id |
| Inputs | for each query: query id; **query string** and its SHA-256; the string actually passed to the retriever (with prefix) |
| Environment | Python (version and implementation), OS, **architecture** and the versions of the relevant packages (`pydantic`, `torch`, `transformers`, `tokenizers`, `sentencepiece`, `numpy`, `safetensors`, `not_installed` when absent); `math.log` and `math.log2` are the platform's own functions, never replaced (owner decision C-9; the reproducibility tolerance is that of section 17); network: **`declared`** versus **`verified`** are distinct (owner decision C-12: `disabled` is a configuration declaration, never a measured fact); **`unicodedata.unidata_version`**; every package version and the **lockfile hash**; thread count; CPU model/cores/RAM; GPU = none; network = disabled; **timestamp (UTC)** of start and end |
| Outputs | for each query: the **full ranked list** (all `N` chunk ids) with **scores**; the number of chunks with `score > 0`; SHA-256 of the embedding matrix (DEN-1) |
| Integrity | SHA-256 of the whole Run Record |

**Embedding-matrix hash (owner decision C-1).** The Run Record's "SHA-256 of the embedding matrix (DEN-1)" is computed as follows: the `N x dimension` matrix of the **raw model output of every chunk (before normalisation)**, each component as the **float64 value derived from the exact float32 output**, **little-endian**, in the **order of the chunk file**, **concatenated without header or separator**; the SHA-256 of the resulting `N * dimension * 8` bytes. **Queries are not part of the hash.** It is an identifier of reproducibility of the embedding artefact: it is **not** a metric, a methodological variable, a measure of quality or a ranking criterion. The definition is stored in the Run Record.

Rules:
- Metrics are computed by a **separate evaluator**, from the stored rankings and the frozen Ground Truth only; the evaluator's version is recorded. Every reported number MUST be **recomputable** from the Run Record and the dataset (cf. FS 27.1 H-14); a number that is not is invalid.
- A Run Record is **write-once**. A correction is a new run.
- The storage convention is `results/controlled_retrieval/<run_id>/` (the reserved `results/` directory); no file is created by this specification.

## 17. Determinism

| Component | Class | Requirement |
|---|---|---|
| LEX-1, HYB-1 | **Deterministic** | Same corpus, same configuration ⇒ **bit-identical** ranked lists and scores |
| DEN-1 | **Deterministic *given a pinned environment*** | Same weights, library versions, dtype, device, thread count, batch size ⇒ bit-identical embeddings and rankings. This is **verified, not assumed** |

**Verification.** Every primary run is executed **twice** in the same environment and the two Run Records compared. Any difference in an embedding hash or in a ranked list **invalidates the run** and triggers the non-determinism protocol.

**Cross-environment replication.** On a different machine or library version, exact equality of last-bit scores is **not** required; the replication criterion is **identical top-`K` sets for every query and every `K` of the reported set**. Differences are reported, not hidden.

**Non-determinism protocol.** If any variability is detected (or a GPU, a hosted service or a non-pinned dependency is used in a *separately registered* configuration): execute **`R = 10`** repetitions (fixed in advance), store all of them, report per query the **minimum, median and maximum rank** of each evidence chunk and per metric the **minimum, median and maximum** value, and **do not average away** the variability. The extra uncertainty it introduces is stated next to every affected result.

**Not allowed in the primary configuration:** GPU inference, hosted/API models, non-pinned weights, network access.

## 18. Tie-breaking

A rule MUST exist, be deterministic, and not favour any entity.

**Rule `TIE-1`.** At **every** stage that forms an order (LEX-1, DEN-1, HYB-1) and for the document view:

1. **Score**, descending, compared as exact IEEE-754 binary64 values (no rounding, no tolerance).
2. **Tie-break key**, ascending: the SHA-256 hexadecimal digest of the UTF-8 string `dataset_hash + ":" + chunk_id` (for the document view, `document_id`). `dataset_hash` is the **lowercase hexadecimal** digest of C-4; digests are compared as lowercase strings. (In the document view a tie cannot occur, because two documents never share the same best-ranked chunk; the rule is stated for completeness.)

**Justification and rejected alternative.** The simple rule *"then stable chunk id ascending"* is deterministic, but chunk ids are assigned **sequentially in dataset order** (by entity and document), so identical scores would systematically favour earlier entities. This is not hypothetical: **exact duplicate chunks across entities are allowed** (FS 18.5: shared group text, identical `content_sha256`) and **zero-score lexical ties are massive**. The hashed key is deterministic, reproducible from the dataset hash, and uncorrelated with entity order.

**Reporting.** A report MUST list (a) the exact-duplicate chunks of the corpus and the share of `R_t(n)` that belongs to duplicate groups, and (b) per query, whether a **tie straddles the cut-off `K`** (equal scores at ranks `K` and `K+1`), because there the metric depends on `TIE-1`. Test vector **TV-TIE-1** (appendix C).

## 19. Evaluation set

**Zero-tuning protocol (version 0.1.0).** No retriever parameter is tuned on the dataset. Every value in sections 8 and 10 is fixed **a priori** (documented defaults, rule-derived model, a constant from the literature). Consequently **all queries of the dataset are the evaluation set**, and no development or validation split is needed or created.

**All queries of the dataset constitute the evaluation set. This is valid only because the protocol is no tuning / no parameter fitting.**

**Evaluation results are NOT used to:** choose the model; change the BM25 parameters; change the dense model; change `K`; change a threshold; change the RRF constant or the fusion; change the peer set; change the Evidence Recall definition (or any other definition of this specification). (Also not: any retriever, `π`, metric or gain function.) Any such change after a result exists is a **new experimental configuration** (section 8.1).

**If any parameter is ever to be fitted**, a **development split, pre-registered by Information Need, MUST exist before the work continues**: it requires its own pre-registered protocol (leave-one-Information-Need-out). **The split unit is the need, never the variant:** the three variants of a need share one relevant set, so a variant-level split would leak. Parameters selected on one set of needs MUST NOT be reported on those same needs. **No split is introduced now**: with nothing to fit, an artificial split would add no protection.

### 19.1 Verification run and evaluation run

| | **Verification run** | **Evaluation run** |
|---|---|---|
| Purpose | Check that the implemented instrument is correct and deterministic | Produce experimental results on a dataset |
| Data | **Synthetic** corpora, synthetic vectors, unit cases, the test vectors of appendix C | A **frozen** dataset (Financial Services; Hospitality as a historical baseline) |
| Allowed content | Mathematical checks, hashes, determinism comparisons (two runs, equal ranking and embedding hashes), schema and integrity checks | Retrieval, ranking and the metrics of sections 11–14 |
| Metrics on Hospitality or Financial Services | **MUST NOT be produced** (a verification run never runs a retriever on a real dataset's queries) | Produced |
| Requires the pre-registration record | **No** | **Yes** |
| May run before pre-registration | **Yes** | **No** |

An **evaluation run cannot start until** (1) the pre-registration record exists (section 20), (2) the dataset is frozen (C-1 to C-4) and (3) the experimental conditions are fixed. This applies to **every** evaluation run, **including Hospitality**: a Hospitality evaluation run is executed only after the Financial Services record is fixed and is labelled *baseline, historical* (section 22). A frozen dataset MAY be **loaded, validated and integrity-checked** at any time; that is neither run kind and produces no retrieval result.

**Multiplicity.** All registered configurations are reported; no configuration is omitted after seeing results.

## 20. Pre-registration

No **evaluation run** (section 19.1) is executed until a **Pre-registration Record** is complete, **dated and tagged in Git**, and its hash recorded. Verification runs do not need it. Because some values exist only after the environment is built, the record has **two stages**:

| Stage | When | Content |
|---|---|---|
| **1. Design record** | After the dataset is frozen and **before implementation** | Everything below **except** the items of stage 2; includes the materialisation of M4 on the frozen corpus (the DEN-1 decision or the "dense retrieval unavailable" outcome, 8.4) |
| **2. Execution addendum** | After implementation and **before the first evaluation run** | Library names and exact versions, the lockfile hash, the SHA-256 of every weight and tokenizer file, the configuration hashes, the thread count, the hardware, ENV-1 conformance |

The addendum may not change any stage-1 item. **The record is a typed structure** (owner decision C-10): lists of ids where ordered sets are expected, mappings `id -> hash`, the dataset, query, retriever, model and entity identifiers, the explicit parameters, the Evidence Recall variant, `pi`, `need_class`, `variation_type` and the peer sets. A free string is not accepted where a structured collection is required; the validator **fails closed** on a missing, unknown or mistyped field, an unknown id, a wrong hash and an empty collection where it is not allowed, and checks every id, hash and the peer sets against the frozen dataset. `entity_ids` (the reported entities) and `additional_configurations` are pre-registered; every executed configuration is kept in the append-only run index (owner decision C-13: no run is hidden and none is selected afterwards). Hashes are of three kinds and none is invented (owner decision C-11): **mandatory** (dataset hash, query hashes, weight-file hashes of a dense retriever, configuration hashes, lockfile hash, the Run Record hash), **execution** (pre-registration record hash, embedding-matrix hash) and **optional** (tokenizer and configuration file hashes, only if they can be recorded without changing the methodology); stage 2 completes the hashes before the first evaluation run. Stage 1 records `m5` as `NOT MATERIALIZED`; stage 2 carries the real M5 evidence and the M7 attestation. The record MUST fix:

| Item | Fixed in |
|---|---|
| Retrievers and their ids | section 8 |
| Models (identity, revision; weight hashes in stage 2) | `MSR-1`, 8.4 |
| Environment policy | ENV-1, 10.1 |
| All parameters | section 10 |
| Queries (dataset id, version, hash) | section 7 |
| `K` set and primary `K` | section 10 |
| Metrics and their definitions | sections 11–12 |
| Thresholds `t` (relevance threshold) | section 11 |
| Definition of relevant evidence (evidence cell, strata) | section 12 |
| Competitive position (form, `π`, variant aggregation) | section 14 |
| Tie-breaking | section 18 |
| Treatment of undefined metrics | section 13 |
| Seeds | section 10 |
| Comparison protocol (paired, descriptive, with/without IN_104) | section 11.3 |
| Any thresholds of a Black-Box Gap study that uses these results (C2 threshold and **which Evidence Recall variant of section 12 feeds C2**; C3 `π`) | the study's own pre-registration |

> **If any parameter is decided after looking at results, the run is a new experimental configuration.** The earlier configuration and its results remain reported; the new one is labelled *post hoc*. Deviations are recorded and never silently corrected.

The template of the record is appendix B.

## 21. Financial Services compatibility

Target: `financial_services_es_retail_banking@0.4.0` (draft manifest, **no records**; **not runnable** until built and frozen, because the corpus must be frozen before any retrieval run: FS 18.3).

| Element of the Ground Truth | Compatible? | Treatment |
|---|---|---|
| `EvidenceAnnotation` (need, dimension, type, scope, polarity, strength, relevance) | **Yes** | Read **only at evaluation** |
| Relevance 0–3, `g`, `D`, `S`, `absent_stated` | **Yes** | `R_t(n)`, `g_e`, `S` as implemented (`src/data/derivation.py`) |
| Conditional evidence | **Yes** | The chunk is condition-complete (FS 11); the **conditional stratum** (12.4) uses polarity `conditional`. `condition_text` is not implemented and is **not** required |
| Subject attribution (`subject_entity_id`, implicit owner) | **Yes** | Evidence subject `subj*`; entity metrics use `attrib` |
| Entity × Information Need | **Yes** | `S(e,n)`, `E_n^t`, `ER^aff_e`, `PeerPct` |
| Frozen corpus | **Yes** | C-1…C-4; FS status `frozen` + `MANIFEST.sha256` |
| Source classes (OFFICIAL / REGULATORY_PUBLIC / EXTERNAL) | **Yes** | Source-class stratum; not read by retrievers |
| Temporal metadata, superseded documents | **Yes** | Stale chunks stay as distractors with `g = 0`; `as_of` recorded |
| Absence states S1–S3 | **Yes** | Section 13 (U4–U8) |
| Readiness criteria (≥ 20 relevant chunks per need; hard negatives; 3 variants; source-class mix; one snapshot; undefined-case rule) | **Yes** | They are **preconditions** of interpretation (FS 22.2); this specification supplies the undefined-case rule |
| Query set (`Q_101…Q_115`, 3 `variation_type`s per need) | **Yes** | Per-`variation_type` tables; IN_104 reported with and without |

**Findings (reported; apart from the documentary clarification of FS 15 for F-2, the Financial Services specification is NOT modified):**

| # | Finding | Effect |
|---|---|---|
| F-1 | **Implementation prerequisite, BLOCKING for the implementation and execution of Evidence Recall.** `DerivedRelevance` aggregates annotations per `(chunk, need)` and **does not retain the dimension** (nor the `conditional`/`exists` distinction); Evidence Recall needs per-`(need, dimension, subject)` bases | No change to `g`, `D`, `S`; a derivation extension (code) is required at implementation, contract in 12.9 (**code change deferred; no data-model or dataset change**) |
| F-2 | **Wording tension, now clarified.** FS 15 said, for S2, that the entity "should not be expected in a relevant set", while FS 12.3 and 14.2 place an `absent` chunk **in** the relevant set of the need (never in the entity's support) | Resolved by naming the level: **chunk relevance** `g >= 2` (set `R_t(n)`; a chunk declaring an absence can be relevant) versus **entity support** `S >= t` (set `E_n^t`). FS 15 was clarified in its revision 6 (documentary, owner-authorised); this specification already used the separation (U5) |
| F-3 | **Tie-breaking and duplicate chunks.** FS 18.5 allows identical chunks across entities | Resolved by `TIE-1` (section 18); duplicate groups are reported |
| F-4 | `product_label` and `CaptureAttempt` are specified but **not implemented** | **Dataset prerequisites** (the Financial Services dataset cannot be validly built and frozen without them). For the instrument: the product-level stratum (12.4.1) needs `product_label`; U6 uses a generic code until `CaptureAttempt` exists |

**No incompatibility requiring a stop was found.**

## 22. Hospitality compatibility

`hospitality_es_hotels@0.3.2` is a **frozen historical baseline** (Charter 18). It is not modified, and this specification is **not adapted to its peculiarities**.

**Descriptive facts of its Ground Truth** (read-only, from the derivation of this checkout; **not retrieval results**):

| Fact | Value |
|---|---|
| Chunks / documents / entities / needs / queries | 181 / 60 / 10 / 5 / 15 (all `es`; 3 per need) |
| Chunking | `sentence_per_chunk`; words per chunk: min 7, mean 21.8, max 42 |
| Annotations | 62 (evidence 29, claim 12, noise 11, inference 10); polarity: exists 47, typical 11, absent 4 |
| `count(R_2(n))` by need (IN_001…IN_005) | 4, 6, 4, 5, 2 |
| `count(R_3(n))` by need | 3, 1, 2, 2, 1 |
| Evidence cells at `t = 2` / `t = 3` | 17 / 8 in total (4,5,3,3,2 and 3,1,2,1,1 by need) |
| Validation | 0 issues |
| `subject_entity_id` | absent (every owner is a subject; implicit attribution applies) |

**Methodological use.**

1. It is a **frozen historical baseline** that can be loaded, validated and integrity-checked at any time. Running a retriever on it is an **evaluation run** (section 19.1): it requires the pre-registration record, is executed only after the Financial Services record is fixed, and its outputs never set a parameter. Verification of the implementation uses synthetic data, not Hospitality.
2. It does **not** meet the Financial Services readiness criterion (**≥ 20 relevant chunks per need**; here 2–6). With so few relevant chunks and cells, `Recall@K`, `Evidence Recall@K` and `nDCG@K` are heavily quantised; **no inferential or comparative claim** is made from it. Results are **descriptive** and labelled *baseline, historical*.
3. They are **not comparable** with Financial Services results (different chunking, size, anchors; FS 13.4).
4. **Legacy anomaly.** Five frozen `evidence` annotations carry `relevance = "none"` (EVID_011, 023, 055, 057, 058); the derivation gives them `base = 0`. They are **not corrected**; any Hospitality analysis MUST be reported **with and without** the chunks they annotate, and flagged.
5. `RelevanceLabel` (entity suitability) is **not used** by this specification.
6. It has no `product_label`: the product-level stratum is `undefined` there (`product_label_unavailable`).

## 23. Phase mapping

**Sequence (pipeline B only; never merged with an Answer Engine):**

```text
Corpus → Ground Truth → Retrieval → Ranking → Evaluation
```

**Overlap detected and resolved.** The roadmap had *Phase 4 — Ground-Truth Evidence evaluation* and *Phase 8 — Evaluation*, and the pipeline stage "Ground-Truth Evidence" already exists as data in Phase 1. Proposal:

| Phase | Name | Content | Pipeline |
|---|---|---|---|
| 1 | Corpus and Ground Truth | Controlled Corpus, Ground-Truth Evidence (annotations, derivation, validation, hashing). **Implemented** | B |
| 2 | Controlled Retrieval | Retrievers LEX-1, DEN-1 (section 8): **scores** for every chunk | B |
| 3 | Controlled Ranking | Ordering, `TIE-1`, RRF fusion (HYB-1): **ranked lists** | B |
| 4 | **Controlled Evaluation** | The metrics of sections 11–14 on the Run Records. **Absorbs the former "Ground-Truth Evidence evaluation"**: the Ground-Truth Evidence itself is Phase 1 | B |
| 5–6 | Context, Generation | Outside the Diagnostic Lab pipeline; deferred (Charter 15) | — |
| 7 | Experiments | Pre-registered controlled experiments (ablations, `EN-MASK`, `QT-*`) and interventions | B, linked to A only by the pre-registered comparison |
| 8 | **External Evaluation** | Answer Engine observable metrics (P1 specifications) and the comparison that can declare a Black-Box Participation Gap | A and the bridge |

The change makes the two "Evaluation" notions explicit: **Phase 4 evaluates the controlled pipeline; Phase 8 evaluates Answer Engine observations and the pre-registered comparison.** Nothing here is applied to other documents until approval (appendix D).

## 24. Approval gate

### G4 APPROVAL CRITERIA

**G4 was approved by the owner.** In this revision the methodological content of the 13 criteria is **closed**: **CLOSED** means complete and internally consistent and approved by the owner. Whatever must exist before the instrument can be implemented or executed is listed separately as an **IMPLEMENTATION PRECONDITION**; those are not open methodological decisions.

| # | Criterion | Section | Content of this revision | State |
|---|---|---|---|---|
| 1 | **Retriever registry** | 8 | LEX-1, DEN-1, HYB-1; the registry is **closed** (8.1); DEN-1's identity is the output of `MSR-1` in three stages (provisional `intfloat/multilingual-e5-base`, materialised at the frozen corpus, with the no-eligible-model clause) | CLOSED |
| 2 | **Parameter protocol** | 8, 10 | Configuration Manifest and hash; BM25 arithmetic and summation order; DEN-1 pooling, prefixes and length written explicitly; ENV-1; no implicit parameter | CLOSED |
| 3 | **Query protocol** | 7 | `Query.text` only; identical across retrievers; no expansion or rewriting; run-time neutrality gate | CLOSED |
| 4 | **`K`** | 10 | Primary `K = 10`; reported `{1,3,5,10,20}`; fixed a priori | CLOSED |
| 5 | **Relevance threshold** | 11 | `t = 2` primary, `t = 3` alongside | CLOSED |
| 6 | **Evidence Recall** | 12 | Entity-level cell `(need, dimension, subject)` primary; product-level stratum `(need, dimension, subject, product)` predefined, separate denominator; "evidence covered @ K" defined with its exclusions; limitations stated | CLOSED |
| 7 | **Metric definitions** | 11 | Hit Rate, Precision, Recall (with ceiling), MRR, nDCG (ordinal grades; linear primary, exponential sensitivity; direction rule), aggregation and reporting | CLOSED |
| 8 | **Undefined cases** | 13 | U1–U14; two kinds of undefined; precedence of entity-level codes; never 0 | CLOSED |
| 9 | **Competitive position** | 14 | Peer-relative percentile; peer set fixed by the frozen Ground Truth before retrieval; `π` pre-registered per study | CLOSED |
| 10 | **Tie-breaking** | 18 | `TIE-1` (score, then hashed key) | CLOSED |
| 11 | **Reproducibility** | 16–17 | Run Record (including the Unicode data version); double-run verification; replication criterion; ENV-1 | CLOSED |
| 12 | **Evaluation protocol** | 19 | Zero tuning; all dataset queries are the evaluation set; list of what results are never used for; verification run versus evaluation run; need-level split only if tuning is ever pre-registered | CLOSED |
| 13 | **Pre-registration** | 20 | Two-stage record (design record, execution addendum); post hoc means a new configuration | CLOSED |

### Owner decisions applied (2026-10-05)

| Id | Decision | Where |
|---|---|---|
| BD-1a | `MSR-1` applied literally: M2 requires Spanish documented on the model card; the paper is not a substitute; `BAAI/bge-m3` is not selected; provisional `intfloat/multilingual-e5-base` | 8.4 |
| BD-1b | If no candidate satisfies M4 on the frozen corpus, DEN-1 is not executed ("Dense retrieval unavailable under the preregistered model-selection protocol"); no later replacement | 8.4 |
| D-P | Product-level Evidence Recall registered now as a predefined stratum; primary stays entity-level; denominators never mixed | 12.4.1 |
| D-E | ENV-1: CPU only, local, no external API, offline after download, SHA-256 verified, float32, batch 1, fixed threads (at most 8), target 8 GB RAM, no GPU; a condition of reproducibility, not an optimisation | 10.1 |
| A-2 to A-14 | Amendments of the closure audit applied (closed registry; BM25 arithmetic; DEN-1 fields; HYB-1 rules; nDCG rationale; Evidence Recall meaning; undefined cases; competitive position reporting; tie-break notes; verification versus evaluation runs; two-stage pre-registration; criteria table; FS 15 reference; Run Record and tests) | throughout |

### Implementation preconditions (not methodological decisions)

**Retrieval MUST NOT start before G4 is approved and all of the following hold.**

| Id | Precondition | Notes |
|---|---|---|
| IP-1 | The Financial Services dataset is **built and frozen** (C-1 to C-4) | Separate gates A, B, D and their own authorisation; not part of G4 |
| IP-2 | **M4 materialised** on the frozen corpus: token lengths under the eligible tokenizer; DEN-1 decision or "dense retrieval unavailable" recorded | 8.4; part of the design record |
| IP-3 | **F-1: derivation extension** so that the evaluator can access dimension, subject, polarity, scope, `base`, stale state and source class | 12.9. **BLOCKING for the implementation and execution of Evidence Recall** |
| IP-4 | `product_label` and `CaptureAttempt` **exist in the data model and the dataset** | F-4; needed to build a valid Financial Services dataset and for the product-level stratum and U6/U7 |
| IP-5 | **Dependencies** approved at implementation: PyTorch (CPU) and `transformers` as an optional group; lockfile; availability for the Python version in use checked | LEX-1, HYB-1 and the evaluator use the standard library only |
| IP-6 | **Pre-registration**: design record (stage 1) before implementation; execution addendum (stage 2) before the first evaluation run | 20 |
| IP-7 | **Tests** at implementation: TV-LEX-1, TV-HYB-1, TV-TIE-1; `PRE-1` equals `data.validation._entity_tokens` on a fixed fixture; the cell-consistency check of 12.9 | Appendix C |

The dependence of DEN-1 on M4 is a **staged decision by design** (8.4), not an open methodological question.

---

## Appendix A — Decision register (PROPOSED until G4 is approved; owner decisions of 2026-10-05 marked)

| Id | Decision | Choice | Rationale |
|---|---|---|---|
| CR-01 | Primary retrieved unit | Chunk | Unit of the Ground Truth; condition-complete (FS 3.2, 11, 22.1) |
| CR-02 | Indexed text | `Chunk.text` only | No entity/metadata leakage; chunks are self-sufficient |
| CR-03 | Corpus eligibility | Frozen + hash verified + zero validation issues; identity `id@version#hash` | Reproducibility; corpus frozen before any retrieval run |
| CR-04 | Query string | `Query.text` only | `context` is shared metadata; adding it is an expansion |
| CR-05 | Registry | LEX-1, DEN-1, HYB-1 | Minimal set covering lexical, dense, hybrid; each pre-registrable |
| CR-06 | BM25 | Lucene form, `k1 = 1.2`, `b = 0.75`, `PRE-1`, no stopwords/stemming, pure-Python reference | Documented defaults, no tuning; one tokenisation shared with the entity-bias detector; formula over library |
| CR-07 | Dense model | `MSR-1` criteria and tie-break; facts verified 2026-10-05; literal output `intfloat/multilingual-e5-base` (owner decision BD-1a), provisional until M4 is materialised on the frozen corpus (BD-1b) | Choice by criteria, not by performance (M1–M7) |
| CR-08 | Dense numerics | CPU, float32, batch 1, exact cosine, offline, pinned revision | Removes padding, hardware and drift sources |
| CR-09 | Hybrid | RRF, `k = 60`, equal weights | Scale-free, weightless, untuned |
| CR-10 | Ranking depth | Full corpus `N` | Any `K` recomputable from one run |
| CR-11 | Primary `K` | 10; reported `{1,3,5,10,20}` | Reference of FS 27.2; no conclusion rests on one `K` |
| CR-12 | Relevance threshold | `t = 2` primary; `t = 3` alongside | FS 13.3 |
| CR-13 | nDCG gain | Linear primary; exponential sensitivity; direction rule | Ordinal grades: no calibrated scale is claimed |
| CR-14 | Evidence unit | Primary cell = (need, dimension, subject); product-level stratum predefined (CR-24) | Dimension structure + FS 10.3; redundancy-robust |
| CR-15 | Conditional evidence | Stratum requiring a `conditional` qualifying chunk | An unconditional chunk must not "cover" conditional evidence |
| CR-16 | Undefined | Reason-coded `undefined`, never 0 | FS 22.2 rule 6; honesty about denominators |
| CR-17 | Competitive position | Peer-relative percentile; `π` pre-registered | Answers "relative to what"; distinct from C2 |
| CR-18 | Tie-break | Score, then SHA-256 key of `dataset_hash:chunk_id` | Deterministic and entity-order-neutral; duplicates exist |
| CR-19 | Evaluation split | Zero-tuning; all queries; a pre-registered need-level development split only if fitting is ever introduced | Avoids leakage between variants of a need |
| CR-20 | Determinism | Verified by double run; replication = same top-K sets | Do not assume determinism of a model |
| CR-21 | Phase mapping | Phase 4 = Controlled Evaluation; Phase 8 = External Evaluation | Resolves the overlap |
| CR-22 | M2 reading (**owner decision BD-1a, 2026-10-05**) | Literal: Spanish documented on the model card; the paper is not a substitute | The selection rule is applied exactly as written and is not modified because it favours a model |
| CR-23 | No-eligible-model clause (**owner decision BD-1b**) | If no candidate satisfies M4 on the frozen corpus, DEN-1 (and HYB-1) is not executed: "Dense retrieval unavailable under the preregistered model-selection protocol" | Better than changing the criterion retrospectively |
| CR-24 | Product-level stratum (**owner decision D-P**) | Predefined stratum `(need, dimension, subject, product)`; primary stays entity-level; denominators never mixed | Avoids a post hoc choice |
| CR-25 | Environment (**owner decision D-E**) | ENV-1: CPU only, local, offline after download, SHA-256, float32, batch 1, at most 8 threads, 8 GB target, no GPU | Reproducibility and comparability, not performance |
| CR-26 | Run kinds and registry closure | Verification run (synthetic data, no metrics on real datasets) versus evaluation run (record, frozen dataset, fixed conditions); registry closed; two-stage record | Removes the risk of looking at results before the protocol is closed |

## Appendix B — Pre-registration Record (template)

```text
=== STAGE 1 — DESIGN RECORD (after the dataset is frozen, before implementation) ===
record_id / date / author                 owner approval reference (G4)
dataset:        dataset_id@version#hash   (C-4)         as_of / capture window
queries:        ids and SHA-256 of each query string
retrievers:     ids, specification version (registry closed)
models:         MSR-1 application: repository id, immutable revision, licence, criteria M1-M7 with facts and sources,
                M4 materialised on the frozen corpus (token lengths, longest input) -> DEN-1 model OR
                "Dense retrieval unavailable under the preregistered model-selection protocol"
parameters:     the Configuration Manifest of each retriever (explicit pooling, prefixes, maximum length, k1, b, RRF constant)
environment:    ENV-1 (CPU only, <= 8 threads, 8 GB target, offline, SHA-256 verified)
K set / primary K / thresholds t
metrics:        list; gain functions (linear primary, exponential sensitivity); strata (conditional, absent-only, source class,
                essential, product-level); evidence-cell definition versions (entity-level, product-level)
undefined-case treatment: version of section 13
competitive position:     form, pi, variant aggregation rule
tie-breaking:   TIE-1
seeds / repetitions R (non-determinism protocol)
comparison protocol: paired; with/without IN_104; reference values reported
black-box gap link (if any): thresholds for C2 and C3 (pi) fixed here; comparator of C5 fixed in the study's own record
git tag / record hash (stage 1)

=== STAGE 2 — EXECUTION ADDENDUM (after implementation, before the first evaluation run; changes no stage-1 item) ===
libraries and exact versions; lockfile hash; unicodedata version
SHA-256 of every weight and tokenizer file (verified against the downloaded files)
configuration hash of each retriever; thread count; hardware; ENV-1 conformance
verification-run report (synthetic data only; test vectors passed)
deviations log: (empty before execution)
git tag / record hash (stage 2)
```

## Appendix C — Test vectors and worked examples (invented; not results)

### TV-LEX-1 (LEX-1)

Corpus of three invented chunks (`PRE-1` tokens), `k1 = 1.2`, `b = 0.75`:

| Chunk | Text | Tokens |
|---|---|---|
| T1 | Cuenta sin comisión si domicilias la nómina | 7 |
| T2 | La hipoteca exige novedades estables y documentación | 7 |
| T3 | Abrir una cuenta online es sencillo y la cuenta no tiene comisión | 12 |

`N = 3`, `avgdl = 8.666667`. Query `cuenta sin comisiones nómina` → distinct tokens `{comisiones, cuenta, nomina, sin}`; document frequencies: `comisiones` 0, `cuenta` 2, `nomina` 1, `sin` 1.

| Chunk | BM25 score (6 decimals) |
|---|---|
| T1 | **2.639299** |
| T3 | **0.583172** |
| T2 | **0.000000** |

(The plural `comisiones` matches nothing: the lexical gap that `PRE-1` deliberately does not hide.)

### TV-HYB-1 (RRF, `k = 60`)

`ranks (1,3)` → 0.032266; `ranks (2,2)` → 0.032258; `ranks (1,1)` → 0.032787 (⇒ order: (1,1), (1,3), (2,2)).

### TV-TIE-1 (tie key)

With the dummy dataset hash `"0" × 64`, the first 16 hexadecimal digits of the key are: `CHUNK_001` → `101a3a886029d5a1`; `CHUNK_003` → `554fec1a6d0671eb`; `CHUNK_002` → `880cf5fddb2b6300`. **Ascending key order is `CHUNK_001`, `CHUNK_003`, `CHUNK_002`** — different from id order, as intended.

### Metrics example (K = 10, t = 2)

Chunks: `c1` g=3 (cell A), `c2` g=2 (cell A), `c3` g=2 (cell B), `c4` g=1, `c5` g=1, `c6–c8` g=0. Ranks: `c4`=1, `c1`=2, `c5`=4, `c3`=7, `c2`=15; other top-10 slots are `g = 0` chunks.

| Metric | Value |
|---|---|
| Hit Rate@10 | 1 |
| Precision@10 | 2/10 = 0.2 (denominator `K`) |
| Recall@10 | 2/3 = 0.6667 (`c1`, `c3` of `{c1,c2,c3}`); ceiling `min(1, 10/3) = 1` |
| MRR | `1/2 = 0.5` (first relevant: `c1` at rank 2) |
| nDCG@10, linear | DCG 3.9901 / IDCG 6.0794 = **0.6563** |
| nDCG@10, exponential | **0.6108** |
| **Evidence Recall@10** | **2/2 = 1.0** (cell A via `c1`, cell B via `c3`) |
| Recall@3 / Evidence Recall@3 | 1/3 / 1/2 |

### Reference values by chance (formulas, computed per need at pre-registration)

With `N` chunks, `m = count(R_t(n))`: `E[Precision@K] = m/N`; `E[Recall@K] = K/N`; `E[Hit@K] = 1 − C(N−m, K) / C(N, K)`.

## Appendix E — Owner decisions of G4.1 (implementation audit; no methodological change)

| Id | Decision | Where |
|---|---|---|
| C-4 | `covered(cell, K) = exists qualifying chunk within the top K`; the chunk meets need, subject, dimension, affirmative polarity, scope, base, not stale, source/product conditions; no majority, redundancy, second source or second document | 12.5 |
| C-5 | `weak_support_only` for `0 < S < 3` at `t = 3` (rule C-5), distinct from U8 (exactly `S = 1`), from U4 and from 0 | 13 |
| C-7 | H-2 stays a pure function over explicit `(entity_id, slot)` pairs; `support_status` receives `slot -> needs` explicitly and fails closed without it; nothing is inferred or invented | implementation |
| C-10 | Typed, fail-closed pre-registration | 20 |
| C-1 | Embedding-matrix hash procedure recorded | 16 |
| C-2 | M5 is `NOT MATERIALIZED` until real ENV-1 evidence exists; a failure makes dense unavailable; nothing is changed to make it pass | 8.4 |
| C-3 | M7 is an explicit recorded attestation | 8.4, 16 |
| C-6 | BM25 expression order is kept exactly | 8.3 |
| C-8 | `need_class` and `variation_type` are inputs, not data-model fields, not inferred | 11.3, 20 |
| C-9 | `math.log`, `math.log2` kept; platform and versions recorded | 16 |
| C-11 | Mandatory / execution / optional hashes; none invented; stage 2 completes them | 20 |
| C-12 | `network: disabled` is declared, not verified | 16 |
| C-13 | Multiplicity is a process rule; entity ids and additional configurations pre-registered; append-only run index | 20 |

## Appendix D — Documents to align after approval (not changed now)

`README.md` / `README.en.md` and `docs/architecture.md` (phase table, section 23); `docs/EPISTEMIC_CHARTER.md` section 15 and the G4 row of section 19; `docs/methodology.md` ("Future: Controlled Retrieval Evaluation" → pointer to this specification); Financial Services specification section 22 (pointer; the FS 15 clarification of F-2 **has already been applied**, revision 6, owner-authorised); `src/data/derivation.py` (dimension retention, F-1 — code, deferred); the interface text and config placeholders (already recorded as code changes deferred).
