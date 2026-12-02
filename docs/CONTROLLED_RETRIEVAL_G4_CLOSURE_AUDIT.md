# Controlled Retrieval — G4 closure audit

| | |
|---|---|
| **Status (second pass, 2026-10-05, after the owner's decisions — section 8)** | **READY FOR G4 APPROVAL.** G4 remains **DRAFT — NOT APPROVED**: the approval belongs to the owner. |
| **Status of the first pass** | *NOT READY FOR G4 APPROVAL* (one blocking decision, BD-1, and amendments A-2 to A-14). Sections 1 to 7 below are the **first-pass record** and are kept as written; section 8 records their resolution. |
| **Date** | 2026-10-05 |
| **Audited document** | `docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md` (CR-SPEC 0.1.0-draft) |
| **Nature** | Audit and verification record. No retrieval code, no execution, no dataset or data change, no benchmark, no model weights downloaded, no commit. |
| **Changes to the specification** | First pass: one factual correction (the output of `MSR-1`). Second pass: the owner's decisions and amendments A-2 to A-14 applied (section 8). |

---

## 1. OD-1 — Dense model verification

### 1.1 Method

The facts used by the selection rule `MSR-1` (criteria M1–M7) were read from the **primary files of each candidate** on the Hugging Face Hub (model card `README.md`, `config.json`, `sentence_bert_config.json`, `1_Pooling/config.json`, `modules.json`, `tokenizer_config.json`, repository API metadata with file hashes) and, for `BAAI/bge-m3`, from the primary publication the card links (arXiv 2402.03216). Files were fetched as raw text and read directly, not through a summariser. **Consultation date: 2026-10-05.** No model weights were downloaded and nothing was executed on any model. No retrieval result exists, so M7 holds.

### 1.2 Verified facts

| Property | `BAAI/bge-m3` | `intfloat/multilingual-e5-base` | `intfloat/multilingual-e5-large` | Source |
|---|---|---|---|---|
| Licence | MIT | MIT | MIT | `license: mit` in the card metadata (API `cardData`, tag `license:mit`) |
| Languages on the card | "more than 100 working languages"; **no language named; no `language:` metadata** | `language:` metadata lists 100 codes **including `es`** and `multilingual`; text: "supports 100 languages from xlm-roberta" | same as base | card `README.md` and API `cardData` |
| Spanish in the primary paper | The word "Spanish" does not occur; the MIRACL table has a column `es` (an evaluation language); training sources are named as Wikipedia, S2ORC, xP3, mC4, CC-News, MTP, Mr. TyDi and MIRACL without a language list | not consulted (card is sufficient) | not consulted | arXiv 2402.03216 (HTML) |
| Immutable revision (commit) | `5617a9f61b028005a4858fdac845db406aefb181` (last modified 2024-07-03) | `d128750597153bb5987e10b1c3493a34e5a4502a` (last modified 2026-04-02) | `3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3` (last modified 2026-04-02) | repository API `sha` at consultation |
| Weight file(s) and SHA-256 | `pytorch_model.bin` 2,271,145,830 B, `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38` (no safetensors file) | `model.safetensors` 1,112,201,288 B, `a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7`; `pytorch_model.bin` `f061cb76…` | `model.safetensors` 2,239,611,368 B, `020afdebf2762b29fcaf286629a96c3b3b65af241f6a08226b1cfee60a21def6`; `pytorch_model.bin` `9aaa222c…` | API `siblings[].lfs.sha256` |
| Tokenizer | XLM-RoBERTa sentencepiece; `sentencepiece.bpe.model` SHA-256 `cfc8146a…2865`; `tokenizer.json` `21106b6d…dd08` | same sentencepiece file `cfc8146a…2865`; `tokenizer.json` `62c24cdc…5626` | same as base | API `siblings` |
| Maximum input length | **8192** (`sentence_bert_config.json` `max_seq_length`; `tokenizer_config.json` `model_max_length`; `max_position_embeddings` 8194) | **512** (`max_seq_length` 512; card: "Long texts will be truncated to at most 512 tokens"; `max_position_embeddings` 514) | **512** (same) | config files and card |
| Dense dimension | 1024 | 768 | 1024 | `1_Pooling/config.json` |
| Pooling | **CLS token** (`pooling_mode_cls_token: true`); paper: normalised hidden state of `[CLS]` | **mean** (`pooling_mode_mean_tokens: true`; card code `average_pool` with attention mask) | **mean** | `1_Pooling/config.json`, card, paper |
| Normalisation | `2_Normalize` module (L2) | `2_Normalize` module; card code `F.normalize(p=2)` | same | `modules.json`, card |
| Prefixes | **None required**; card: no instructions needed for queries | **Required**: `"query: "` and `"passage: "`, "even for non-English texts" | same | cards |
| Hosted / API only | No (open weights) | No | No | — |
| Parameters / architecture | XLM-RoBERTa large (24 layers, hidden 1024) | XLM-RoBERTa base (12 layers, hidden 768) | XLM-RoBERTa large (24 layers, hidden 1024) | `config.json` |

### 1.3 Reapplication of `MSR-1`, exactly as written

| # | Criterion (as written in section 8.4) | `bge-m3` | `e5-base` | `e5-large` |
|---|---|---|---|---|
| M1 | Open weights, permissive licence (MIT, Apache-2.0, BSD), local research use | **Pass** | **Pass** | **Pass** |
| M2 | Multilingual **by training design, including Spanish, as documented on its model card** | **Not satisfied as written** (multilingual is claimed; Spanish is not documented on the card) | **Pass** (`es` in the card metadata) | **Pass** |
| M3 | Public immutable revision and reproducible tokenizer | **Pass** | **Pass** | **Pass** |
| M4 | Maximum input length ≥ longest chunk of the frozen corpus in tokens under the model's tokenizer (no truncation) | 8192 — **pending** (corpus not frozen); expected pass | 512 — **pending** | 512 — **pending** |
| M5 | CPU float32 within the owner's declared resource budget | Fits (weights 2.27 GB) — budget **not yet declared** (OD-2) | Fits (1.11 GB) — budget not yet declared | Fits (2.24 GB) — budget not yet declared |
| M6 | Not hosted / API | **Pass** | **Pass** | **Pass** |
| M7 | Decided without any retrieval result | **Pass** | **Pass** | **Pass** |

**Eligible set under the literal rule:** `e5-base`, `e5-large` (subject to M4 and M5).
**Tie-break (as written):** largest maximum input length → both 512, tied → alphabetical repository id → `intfloat/multilingual-e5-base` precedes `intfloat/multilingual-e5-large`.
**Literal output of `MSR-1`: `intfloat/multilingual-e5-base`, provisional until M4 is verified on the frozen corpus.**

`BAAI/bge-m3` is therefore **not** the output of the rule as written. The earlier draft named it without verification; that was an error and has been corrected in the specification.

### 1.4 What decides the outcome (stated, not resolved)

1. **M2 evidence source.** M2 says "as documented on its model card". If the owner reads it as "on its model card **or in the primary publication the card links**", `bge-m3` is arguably admitted (the paper evaluates on MIRACL, whose table has an `es` column; it does not name Spanish as a training language), and the existing tie-break (largest maximum input length) would then select `bge-m3`. This specification applies the **literal** text and does not choose between the readings. Whichever reading is adopted must be fixed **before pre-registration** and stated independently of model names or results.
2. **M4 against the Financial Services chunk bound.** FS 11.3/D-5 allows chunks up to **350 words** (target 60–250). For Spanish text with an XLM-RoBERTa sentencepiece vocabulary, a 350-word chunk plausibly exceeds 512 tokens once numbers, symbols, the `"passage: "` prefix and the two special tokens are counted (a plausibility estimate, **not measured**: no tokenizer was run). Chunks of the target size would not. M4 can only be decided on the frozen corpus. The specification has **no clause for the case in which no candidate satisfies M4**. Proposed clause (amendment A-4): *DEN-1 is not executed for that dataset, this is reported, no replacement model is chosen after the fact, and a new candidate pool requires a new specification version and a new pre-registration before any run.* A Hospitality check is vacuous (longest chunk: 42 words).
3. The dense model is **not** chosen because it performs better; no benchmark was consulted and none was run.

---

## 2. OD-2 — Resources and dependencies

| Component | Needs | Dependencies | GPU | Memory (order of magnitude, **estimated, not measured**) | External services |
|---|---|---|---|---|---|
| LEX-1 (BM25) | Tokenisation, counting, the BM25 formula | **Python standard library only** (`unicodedata`, `re`, `math`) | No | Megabytes | None |
| HYB-1 (RRF) | Sorting and the RRF formula over two rankings | **Standard library only** | No | Megabytes | None |
| DEN-1 (dense) | Transformer inference, mean/CLS pooling, normalisation | A numerical/ML stack: at minimum **PyTorch (CPU)** and **`transformers`** (the model cards' own reference code uses both); sentencepiece/`tokenizers` as transitive dependencies | **Not required** | Model weights 1.1–2.3 GB; working set a small multiple of that at batch size 1 | **None at run time**; a **one-time download** from the Hugging Face Hub at a pinned revision |
| Evaluator | Metrics from stored rankings | Standard library | No | Megabytes | None |

Facts about the current repository and workstation (read-only): the only runtime dependency of `pyproject.toml` is `pydantic>=2.6,<3`; Python 3.13; PyTorch and NumPy are **not installed**; CPU Intel Core i3-N305, 8 cores / 8 threads; about 7.7 GB RAM; no GPU is used.

**Is CPU enough for the defined scope?** Yes in principle: the corpus is a few hundred to low thousands of chunks and 15 queries; the model is embedded once per corpus and once per query; there is no training. No timing was measured (a benchmark is outside this task); the expectation is **minutes to tens of minutes** on this CPU at batch size 1, to be confirmed at implementation. Running time is irrelevant to the scientific objective; reproducibility and comparability are not.

**Offline reproducibility.** Yes, once the weights are downloaded: pin the revision, record the SHA-256 of every weight and tokenizer file (values in 1.2), and run with network access disabled (`local_files_only`/offline mode). A copy of the weight files can be archived privately (MIT licence). Note: `bge-m3` ships only a pickle-based `pytorch_model.bin`; both e5 models also ship `model.safetensors`.

**Proposed environment policy `ENV-1` (for owner approval):**

> **CPU-only. Local inference. No external API for the experimental retrieval. Offline after a one-time, hash-verified download at a pinned revision. Float32, batch size 1, fixed thread count, deterministic algorithms. GPU and hosted/API models are not part of the primary configuration; they may exist only as separately pre-registered configurations under the non-determinism protocol (section 17).**

Justification, with respect to the scientific objective: a GPU or a hosted model adds hardware- and version-dependent numerics (or an unpinned model) and would force repetition and uncertainty reporting (section 17) for no scientific gain; CPU is sufficient, so the owner's preference for CPU-first without an external API is **adopted because the scope supports it**, not automatically. Dependencies to approve **at implementation time** (not now): PyTorch (CPU wheel) and `transformers`, declared as an **optional** dependency group (for example `retrieval-dense`) so that LEX-1, HYB-1 and the evaluator keep running on the standard library; a lockfile whose hash goes into the Run Record. Whether PyTorch wheels exist for the Python version in use must be checked at implementation. Resource budget to declare (M5): *CPU only; up to 8 threads; up to 8 GB RAM; no GPU* (this workstation).

**OD-2 status:** analysis complete and policy proposed; **owner approval pending** (it is a G4 approval item, not an open research question).

---

## 3. Audit of the 13 G4 criteria

States: **CLOSED** = complete and consistent, only the owner's approval is pending. **OPEN** = a non-blocking gap, closed by a stated amendment. **BLOCKING** = an unresolved methodological decision that prevents approval.

| ID | Criterion | State | Problem | Action |
|---|---|---|---|---|
| 1 | Retriever set (LEX-1, DEN-1, HYB-1) | **BLOCKING** | The set is closed in intent, but DEN-1's model identity depends on the unresolved readings of M2 and M4 (1.4); the set is not stated to be closed against later additions | Owner decides 1.4 (1) and (2); amendment A-2 (closed-set clause) |
| 2 | Parameter protocol | OPEN | BM25 summation order, the logarithm function and the Unicode data version are not fixed, so "bit-identical" (section 17) is not fully determined; DEN-1 pooling/prefixes are "per model card" | A-3, A-4 |
| 3 | Query protocol | CLOSED | — (PRE-1 is verified identical to `validation._entity_tokens`; the run-time neutrality gate includes model prefixes) | Approve |
| 4 | `K` | CLOSED | `K = 10` is justified a priori (FS 27.2 reference; no result exists); it becomes *pre-registered* only when the dated, tagged record exists | Approve |
| 5 | Relevance threshold | CLOSED | `t = 2` is FS 13.3, fixed before any retrieval | Approve |
| 6 | Evidence Recall | OPEN | No explicit statement of what "covered" does **not** mean; product merge, single-chunk sufficiency and multi-cell chunks are not stated; "Equal when" row imprecise; F-1 contract not stated | A-7; owner decision on the product-resolved stratum (section 5) |
| 7 | Hit Rate definition | OPEN | The criterion omits the other metric definitions (Precision, Recall, MRR, nDCG gain, aggregation); the gain rationale misstates linear gain as "least assumptive" | Widen to "Metric definitions"; A-6 |
| 8 | Undefined cases | OPEN | "Zero denominator" and "no positive exists" are two different kinds of undefined; reason code for `S = 1` with `absent_stated` is ambiguous | A-8 |
| 9 | Competitive position | CLOSED | Peer set is fixed by the Ground Truth before retrieval and never uses an Answer Engine ranking; `π` is a per-study pre-registration parameter. Two residual notes (A-9) are reporting additions | Approve |
| 10 | Tie-breaking | CLOSED | Verified deterministic, reproducible, entity-independent, input-order-independent and machine-independent (section 6) | Approve |
| 11 | Reproducibility | OPEN | Run Record lacks the `unicodedata` version; PRE-1 equality with the entity-bias tokeniser should be a test requirement | A-14 |
| 12 | Evaluation split | OPEN | Section 19 allows a frozen dataset (Hospitality) for determinism checks while section 20 says nothing is executed before pre-registration; "verification run" is not defined and could leak | A-11 |
| 13 | Pre-registration requirements | OPEN | The principle puts pre-registration before implementation, but the record contains values that exist only after the environment is built (lockfile hash, weight hashes); needs two stages | A-11 |

**BLOCKING: 1. OPEN: 7. CLOSED: 5.**

---

## 4. Specific points requested

### 4.1 Retriever registry
LEX-1, DEN-1, HYB-1 are defined with immutable ids, a configuration hash and no tuned parameter (8.1, 10). The set is closed *in the text of 8.1* but the consequence of adding a retriever, model, `K`, `t`, metric, `π` or gain **after results exist** is stated only for parameters (section 20). **Amendment A-2:** any such addition or change after any result exists is a **new experimental configuration**, labelled post hoc; the earlier configuration and its results stay reported.

### 4.2 BM25
Fixed: `k1 = 1.2`, `b = 0.75`, Lucene IDF, no stopwords, no stemming, distinct query terms, `PRE-1` (NFKD → remove combining marks → casefold → `[0-9a-z]+`). Verified against code: `PRE-1` is **exactly** `data.validation._entity_tokens`.
Gaps to close (A-3): (a) **summation order** over the query terms is unspecified; floating-point addition is not associative and Python set order of strings varies between processes, so a canonical order (ascending lexicographic order of the token) must be fixed; (b) the **logarithm** must be named (`ln(1 + x)` computed as `math.log(1.0 + x)` in binary64); `avgdl` = integer total divided by `N`; (c) **special characters**: every character outside `[0-9a-z]` after normalisation is a separator, so `€`, `%`, apostrophes and decimal commas split or vanish (`2,5 %` → tokens `2`, `5`); this loses information relevant to banking text and must be reported as a limitation; (d) record `unicodedata.unidata_version` in the Run Record.
**Own implementation or reference implementation?** The formula and the test vector are the instrument; a pure-Python implementation of ~20 lines is the cheapest way to make it exact, dependency-free and bit-reproducible, whereas libraries differ in IDF form, flooring and tokenisation. It is therefore a **reference implementation of the normative formula**, not an "own algorithm"; library cross-checks stay optional. No change proposed.

### 4.3 Dense model
Determined once the model is fixed: repository id, revision, weight SHA-256, dimension, pooling, normalisation, prefixes, maximum length, dtype, device, batch size, library versions are all recorded (10, 16). For the provisional `e5-base`: mean pooling over the last hidden state with the attention mask, L2 normalisation, `"query: "` / `"passage: "` prefixes, dimension 768, maximum 512. Gaps (A-4): the M4 token count must include the prefix and the two special tokens; the "no eligible model" clause (1.4); the Configuration Manifest must name pooling and prefix strings explicitly instead of "per model card". The rule `MSR-1` excludes "the model that works best".

### 4.4 Hybrid RRF
Lists are generated as **total orders over all `N` chunks** (after `TIE-1`), so there is **no "chunk missing from a list"** case; the combination is `1/(60 + rank_LEX) + 1/(60 + rank_DEN)`; ties are resolved by `TIE-1`. The "equal weights" are **constants of 1 in the formula, not parameters**; they need not appear in the Configuration Manifest as free values. One real subtlety: chunks with a LEX-1 score of 0 are ordered among themselves by the hashed key, and that arbitrary rank enters the RRF sum. It is deterministic and unbiased with respect to relevance, but it is noise; the specification already reports the number of chunks with positive score. **Decision proposed (A-5): keep as specified**, state it, and report per query whether any HYB-1 top-`K` chunk has LEX-1 score 0. Changing it is not justified: the alternative (zero contribution for unmatched chunks) would be a different retriever id.
RRF arithmetic uses IEEE division only, which is correctly rounded, so it is machine-independent.

### 5. K and thresholds — can they be called pre-registered?
They are **specified a priori**: no retrieval result exists (verified: no retrieval code, no `results/` content), and the justifications do not depend on data (`K = 10` from the FS reference and the usual cut-off; `t = 2` from FS 13.3 written before). They become **pre-registered** only when the Pre-registration Record (section 20) exists, is dated and tagged in Git. Hospitality descriptive facts (relevant-set sizes) were read, but they are Ground Truth properties, not retrieval results, and no value was changed after reading them. Known consequence, already stated: with at least 20 relevant chunks per need, `Recall@10 ≤ 0.5`, which is why the ceiling is printed and `K = 20` is reported.

### 6. nDCG and ordinal grades
The specification states that grades are ordinal and that a gain function is an assumption — correct — but then calls the linear gain "the least assumptive monotone transform" that "makes no claim" about multiples. That is **not accurate**: a linear gain asserts equal spacing (0→1 is worth the same as 2→3), which is an interval-scale claim; the exponential gain asserts another spacing. **Neither is neutral.** Proposed correction (A-6): (1) both gains are *assumptions*; linear is registered as the conventional default, exponential as the sensitivity; (2) nDCG differences are interpreted only **under the stated gain**, never as "x % more useful"; (3) a difference is *gain-robust* only if its direction agrees under both gains (already in the text); (4) the **threshold metrics** (Hit Rate, Recall, Precision, MRR) use only the order of the grades and are the ordinal-valid metrics; nDCG is the only metric that depends on spacing; (5) a stale chunk has grade 0 as a temporal-utility statement. The design (two gains, direction rule) is sound; the rationale text is wrong and must change.

### 7. Evidence Recall
- **Multiple equivalent chunks:** one qualifying chunk covers the cell; the others add nothing → no redundancy inflation. A chunk that qualifies for several cells covers all of them — legitimate (it contains that evidence), but it means Evidence Recall and Recall differ in both directions; the row "Equal when every cell has exactly one qualifying chunk" is incomplete (A-7).
- **Conditional evidence:** covered in the overall measure by any qualifying chunk; the **conditional stratum** requires a chunk with a `conditional` annotation of that cell. Sound.
- **Product vs entity evidence:** the cell is `(dimension, subject)`; `product_label` is not implemented, so evidence about two different products of one entity in the same dimension is **one cell**, covered by either. This can overstate coverage for entities with several products. It is a declared limitation, and **a decision for the owner**: keep it deferred, or **register now** a *product-resolved stratum* `(dimension, subject, product_label)` computed whenever `product_label` exists in the dataset (primary value unchanged). It must be decided before pre-registration, because adding it after results would be post hoc. FS requires `product_label` for every `product`-scope annotation, so the Financial Services dataset will carry it.
- **Several evidences needed to answer a need:** Evidence Recall is the share of distinct evidence cells retrieved; it does **not** say the need is answerable, does not weight cells by importance (the `essential` stratum at `t = 3` is the partial answer), and assumes **each chunk is sufficient evidence for the cell** (FS 11: condition-complete chunks). Multi-chunk joint evidence is not modelled.
- **A positive annotation not sufficient by itself:** `claim`/`inference` annotations have `base ≤ 1`, never qualify at `t ≥ 2`, and do not enter the denominator.
- **Explicit meaning (amendment A-7), to be added:** *a cell is "evidence covered" at `K` when at least one chunk that independently qualifies as evidence for that need, dimension and subject (non-stale, `base ≥ t`) is within the first `K` ranks of our controlled ranking. It does not mean the need is answered, that all evidence was retrieved, that all conditions or products were retrieved, or that an Answer Engine used it.*

### 8. S1 / S2 / S3 and undefined cases (U1–U12)
The cases are kept apart in the text: absence of evidence in the corpus (U1, U3), absence of affirmative entity evidence (U4, U8), stated absence (U5), failed capture (U6, U7), absence of product (not representable until F-4), absence of an annotation (valid only inside the controlled corpus: grade 0, D-12) and mathematical impossibility (U1–U3, U11, U12). Findings (A-8): (a) the general rule speaks of "zero denominator", but U1 also makes Hit Rate, Precision and MRR undefined when no relevant chunk exists even though their denominators (`K`, one per query) are not zero; both are legitimate but are **two kinds of undefined** and the text should say so; (b) if an entity has `S = 1` **and** `absent_stated`, U5 and U8 both apply — the reason code must follow the FS 15 order (`supported` > `absent_stated` > `source_unretrieved` > `not_in_corpus`), under which `absent_stated` prevails; (c) `PeerPct` is undefined for an entity that has no affirmative cell — this follows from U4–U8 and should be stated.

### 9. Competitive position
Peer set `E_n^t = {e : S(e,n) ≥ t}`: **entities with affirmative supporting evidence at the threshold for the need**; source-role entities are not subjects and never enter; entities with `S < t`, S1, S2 and S3 states are outside. It is a function of the **frozen Ground Truth**, so it is known **before any retrieval**. With fewer than two peers the value is undefined (`fewer_than_two_peers`); with exactly two peers `PeerPct ∈ {0, 1}` (coarse; the number of peers must accompany every value). `π` is fixed in each study's pre-registration and never derived from observed ranks. **The Answer Engine's ranking is never used.** Residual notes (A-9): `pos(e)` is a minimum over a variable number of qualifying chunks, so an entity with more qualifying chunks has a mechanical advantage — report the number of qualifying chunks per entity; evidence may come from third-party (EXTERNAL) documents attributed to the entity.

### 10. Tie-breaking
`TIE-1` (score as exact binary64, then the SHA-256 hexadecimal digest of `dataset_hash + ":" + chunk_id`, ascending, as lowercase strings): **deterministic** (pure function of two strings and the score), **reproducible** (standard SHA-256, ASCII comparison), **independent of entity** (the digest is a pseudo-random function of the id; no entity field is read), **independent of input order** (the key is not positional and ids are unique), **independent of the machine**. Test vector TV-TIE-1 was recomputed with `hashlib`. **Kept.** Not replaced by numeric id, file order or dataset position. Trivial clarification (A-10): `dataset_hash` is the lowercase hexadecimal digest; for documents the tie cannot occur (distinct best ranks).

### 11. Evaluation set and leakage
"All queries are the evaluation set" is **compatible** with a zero-tuning protocol: nothing is fitted, so no split is needed, and none is introduced. Routes checked: model selection by rule (M7) — closed; `K` and `t` fixed a priori — closed; retriever set fixed — closed except the closed-set clause (A-2); `π` per study — closed; tuning only through a need-level split — closed. **Real ambiguity:** section 19 permits running a frozen dataset for "determinism and schema checks", while section 20 forbids executing before pre-registration. A run on Hospitality that prints retrieval metrics would let the researchers see results before the Financial Services design is fixed. **Amendment A-11:** define a *verification run* (synthetic corpora, test vectors, and equality of ranking hashes between two runs; **no metric is computed or shown**) versus an *experimental run* (needs the record); Hospitality metrics are computed only after the Financial Services record is fixed, and labelled historical. Residual, unobservable: the dense model's pre-training data may include the public pages captured in the corpus; it is a limitation of an OBS-LAB statement, not a leak of our results.

### 12. F-1 — dimension in `EvidenceAnnotation`
1. **What Evidence Recall needs per annotation:** `information_need_id`, **`dimension`**, **attributed subject** (`attrib(a)`, only for scope `property`/`product`), **polarity** (to tell `conditional` and `absent` apart), `evidence_scope`, `base(a)`, the stale flag of its document, the chunk id, and (for the source-class stratum) the document's `source_class`.
2. **Where it exists:** all of it is **stored** in `EvidenceAnnotation` (`dimension`, `evidence_scope`, `evidence_polarity`, `subject_entity_id`, strength, relevance) and in the document fields.
3. **Where it is lost:** in `DerivedRelevance.__init__` (`src/data/derivation.py`), which keeps, per `(chunk, need)`, only `(base, subject, supports, absent_evidence)`: the **dimension is dropped**, and `conditional` versus `exists` collapse into one boolean.
4. **Minimum change:** **no change to the data model or to any dataset.** A derivation extension (code) that exposes, per need, the qualifying `(dimension, subject, chunk, polarity-class)` tuples, computed from the same stored annotations and the same `base`/stale rules, without altering `g`, `D`, `S` or `absent_stated`. The extension needs its own test vectors, including the consistency check *`R_t(n)` = union of the cells' chunks*.
5. **Classification: BLOCKING for the implementation and execution of the evaluator** (Evidence Recall is a defined metric of the specification and cannot be computed without it); **not blocking for G4 approval**, because the information exists and the contract is now stated here. The G4 approval checklist must include "the derivation extension is specified, not implemented". It is already listed under the preconditions of implementation.

### 13. F-2 — contradiction on S2
Texts: FS 15, S2, last column: *"the entity should not be expected in a relevant set; its absence is a correct outcome"*. FS 12.3 and 14.2: an `absent` statement *"is relevant to the need (its chunk can be in a relevant set, 13.2) but is never entity support"*.
Reading by level, without new semantics:
- **`absent` (evidence level):** an annotation whose polarity says the source explicitly states the entity does not offer the thing. It is a **statement about the corpus**, with a verified `evidence_text`.
- **"relevant" (chunk level):** `g(c,n) ≥ 2` — the chunk is useful evidence for the need, including a stated absence. This is `R_t(n)`.
- **"relevant" (entity level):** `S(e,n) ≥ t` — the entity has affirmative support. This is `E_n^t`.
The S2 sentence talks about the **entity-level** set (the entity is not among the supported entities); 12.3 and 14.2 talk about the **chunk-level** set (the chunk stating the absence is relevant to the need). They are not contradictory once the level is named. **A documentary clarification of FS 15 suffices** (replace "relevant set" by "the set of entities with support for the need, `E_n^t`; the chunk that states the absence stays in `R_t(n)`"). **Not applied** (the Financial Services specification is not modified without authorisation). **NON-BLOCKING** for G4; the Controlled Retrieval specification already resolves it by levels (U5).

### 14. F-3 — duplicates
Confirmed: exact duplicate chunks across entities are allowed (FS 18.5) and `TIE-1` makes the order between them deterministic and entity-neutral. Other points where duplicates matter (document only; no dataset change):
- **Recall@K / Precision@K:** each duplicate is a distinct relevant chunk and counts; a shared passage therefore weighs more. It affects all retrievers equally (paired comparison) but is redundancy-sensitive by construction — the reason Evidence Recall exists.
- **MRR:** unaffected except for rank offsets. **nDCG:** duplicates enter both DCG and IDCG.
- **Evidence Recall:** duplicates of the **same subject** do not inflate (one covers the cell). Duplicates attributed to **different subjects** create separate cells; at the cut-off `K` the hash order decides which subject's copy is inside — chance, not a systematic bias, and exactly what the "tie straddles `K`" report exposes.
- **BM25 statistics:** duplicates raise document frequency and lower the IDF of their terms for every query; intrinsic to the corpus.
- **Entity bias:** random with respect to entity, not systematic. Optional addition (A-9): report the share of `R_t(n)` that belongs to duplicate groups.

### 15. F-4 — `product_label` and `CaptureAttempt`
| Item | Problem of the **instrument** | Problem of the **dataset** |
|---|---|---|
| `product_label` | The evidence cell cannot be product-resolved; the product merge in section 7 is a declared limitation of the instrument. Mitigation: the product-resolved stratum (decision in section 7) | FS requires it **iff** `evidence_scope = product`; the current `EvidenceAnnotation` model has no such field, so the Financial Services dataset **cannot be built validly** until it exists |
| `CaptureAttempt` | U6/U7 cannot be flagged; the generic reason code is used until it exists | FS hard criterion H-2 (every slot resolves to a document or a `CaptureAttempt`) cannot be met; without it a failed capture is indistinguishable from S1 (survivorship) |
Neither affects the **definition** of the instrument's primary metrics. Both **block the construction and freezing of the Financial Services dataset** (a different gate), not the approval of G4. Not solved here.

---

## 5. Amendments proposed (none applied except A-1)

| ID | Where | Amendment |
|---|---|---|
| A-1 | 8.4, 24 (OD-1), Appendix A (CR-07) | **APPLIED** — factual correction of the output of `MSR-1` and of the status of OD-1 |
| A-2 | 8.1, 19, 20 | Closed-set clause: any change or addition of retriever, model, `K`, `t`, metric, gain or `π` after any result exists is a new experimental configuration, labelled post hoc |
| A-3 | 8.2, 8.3, 16 | BM25 summation in ascending lexicographic order of tokens; `math.log(1.0 + x)`; `avgdl` = integer total / `N`; symbols and decimal separators are separators (limitation); record `unicodedata.unidata_version` |
| A-4 | 8.4, 10, 24 | Name pooling and prefix strings in the DEN-1 manifest; M4 counts prefix and special tokens; **no-eligible-model clause** (DEN-1 not executed, reported, no post hoc replacement) |
| A-5 | 8.5 | Total-order inputs (no missing chunk); weights are constants; zero-score LEX tail enters RRF by its `TIE-1` rank; per-query report of HYB-1 top-`K` chunks with LEX-1 score 0 |
| A-6 | 11.2 | Correct the gain rationale (section 6 above) |
| A-7 | 12 | "Evidence covered" definition and non-meanings; limitations (product merge, single-chunk sufficiency, multi-cell chunks, equal weighting); fix the "Equal when" row; F-1 contract; owner decision on the product-resolved stratum |
| A-8 | 13 | Two kinds of undefined; precedence for entity-level reason codes; `PeerPct` for entities without affirmative cells |
| A-9 | 14, 18 | Report number of qualifying chunks and of peers per value; optional report of the duplicate-group share of `R_t(n)` |
| A-10 | 18 | `dataset_hash` lowercase hex; note that the document-view tie cannot occur |
| A-11 | 19, 20 | Verification run vs experimental run (no metrics in verification runs); two-stage pre-registration (design record before implementation; execution addendum with lockfile and weight hashes before the first experimental run) |
| A-12 | 24 | Criterion 7 widened to all metric definitions; OD-1 residual points; ENV-1 as the OD-2 proposal |
| A-13 | 21 (F-2) | Cite the proposed one-line clarification of FS 15 (not applied to the FS specification) |
| A-14 | 16 | Test requirement at implementation: LEX-1 `PRE-1` equals `validation._entity_tokens` on a fixed fixture |

---

## 6. Decisions the owner must take (the only methodological ones)

| ID | Decision | Options | Blocks |
|---|---|---|---|
| BD-1a | Evidence admitted by M2 | **Literal** (model card only) → provisional `intfloat/multilingual-e5-base`; **or** card plus the primary publication it links → `BAAI/bge-m3` by the existing tie-break | Criterion 1 |
| BD-1b | Behaviour when no candidate satisfies M4 on the frozen corpus | **Proposed:** DEN-1 not executed for that dataset, reported, no post hoc replacement | Criterion 1 |
| D-P | Product-resolved evidence stratum | Register now (recommended: adding it after results would be post hoc) **or** keep it deferred as a declared limitation | Criterion 6 (non-blocking) |
| D-E | Environment policy `ENV-1` and resource budget | Approve as proposed **or** amend | OD-2 |

---

## 7. Final status

**NOT READY FOR G4 APPROVAL.** One methodological decision is blocking (BD-1: the outcome of `MSR-1` depends on how M2's evidence is read, and the rule has no clause for the case where M4 fails). The remaining items are textual or reporting amendments (A-2 … A-14) that change no design decision except, if the owner so decides, the registration of the product-resolved stratum. After BD-1 is decided and the amendment pass is authorised and applied, the status can change to READY without a new audit round, and the G4 approval checklist can be issued.

No retrieval code implemented. No retrieval executed. No dataset modified. No frozen data modified. No model weights downloaded.

---

## 8. Resolution (second pass, 2026-10-05)

The owner decided BD-1a, BD-1b, D-P and D-E, authorised amendments A-2 to A-14 (only where already justified), confirmed F-1, and authorised the documentary clarification of Financial Services section 15. No other methodological decision was introduced.

### 8.1 Changes applied

| ID | Change | Status |
|---|---|---|
| A-1 | Factual correction of the output of `MSR-1` (first pass) | APPLIED |
| BD-1a | `MSR-1` applied literally; paper not a substitute for the card; `bge-m3` not selected; provisional `intfloat/multilingual-e5-base`; provisional manifest values recorded (8.4) | APPLIED |
| BD-1b | Three stages of the DEN-1 decision; no-eligible-model clause with the exact report sentence; HYB-1 consequence stated (8.4) | APPLIED |
| D-P | Product-level Evidence Recall as a predefined stratum with its own denominator; entity-level unchanged; codes `product_label_unavailable`, `no_product_cells` (12.2, 12.4, 12.4.1, 13) | APPLIED |
| D-E | ENV-1 recorded as section 10.1 and referenced by M5 and the DEN-1 numerics (8.4, 10) | APPLIED |
| A-2 | Closed-registry clause (8.1) | APPLIED |
| A-3 | BM25 arithmetic, logarithm, `avgdl`, summation order; separators and symbols limitation; `unidata_version` (8.2, 8.3, 10, 16) | APPLIED |
| A-4 | DEN-1 manifest fields explicit; M4 counts prefix and special tokens; no-eligible-model clause (8.4, 10) | APPLIED |
| A-5 | HYB-1: total-order inputs, constant weights, zero-score tail kept and reported (8.5) | APPLIED |
| A-6 | nDCG rationale rewritten (ordinal grades; neither gain neutral; threshold metrics use only order) (11, 11.2) | APPLIED |
| A-7 | "Evidence covered @ K" and its exclusions; limitations; table row fixed; F-1 contract (12.3, 12.6, 12.8, 12.9) | APPLIED |
| A-8 | Two kinds of undefined; precedence of entity-level codes; separation of absences (13) | APPLIED |
| A-9 | Peer set statement; per-value reporting; duplicate-group share (14, 18) | APPLIED |
| A-10 | Lowercase `dataset_hash`; document-view tie note (18) | APPLIED |
| A-11 | No-use-of-results list; development split only if pre-registered; verification run versus evaluation run; two-stage pre-registration; Hospitality as evaluation run (19, 19.1, 20, 22) | APPLIED |
| A-12 | Approval gate rewritten: 13 criteria, decisions applied, implementation preconditions IP-1 to IP-7 (24) | APPLIED |
| A-13 | F-2 row updated to cite the applied clarification (21) | APPLIED |
| A-14 | `unidata_version` in the Run Record; `PRE-1` equality test requirement (8.2, 16, 24 IP-7) | APPLIED |
| F-2 | Financial Services section 15 clarified (revision 6): chunk relevance (`g >= 2`, `R_t(n)`) versus entity support (`S >= t`, `E_n^t`); no other S2 semantics changed | APPLIED |
| F-1 | Confirmed BLOCKING for implementation and execution of Evidence Recall; contract documented (12.9); not implemented | DOCUMENTED |

Not changed: `src/` (including `derivation.py`), tests, data models, any dataset, any frozen data.

### 8.2 The 13 criteria after the second pass

| ID | Criterion | State | Implementation precondition |
|---|---|---|---|
| 1 | Retriever registry | CLOSED | IP-2 (M4 on the frozen corpus), IP-5 (dependencies) |
| 2 | Parameter protocol | CLOSED | IP-5 |
| 3 | Query protocol | CLOSED | — |
| 4 | `K` | CLOSED | — |
| 5 | Threshold | CLOSED | — |
| 6 | Evidence Recall | CLOSED | **IP-3 (F-1, BLOCKING for execution)**, IP-4 (`product_label` for the stratum) |
| 7 | Metric definitions | CLOSED | — |
| 8 | Undefined cases | CLOSED | IP-4 (`CaptureAttempt` for U6/U7) |
| 9 | Competitive position | CLOSED | — |
| 10 | Tie-breaking | CLOSED | IP-7 (test vector) |
| 11 | Reproducibility | CLOSED | IP-5, IP-7 |
| 12 | Evaluation protocol | CLOSED | — |
| 13 | Pre-registration | CLOSED | IP-6 |

### 8.3 Question of closure

*Is the specification now defined well enough for another person to implement exactly the instrument without taking new methodological decisions?* **Yes.** What remains is either an implementation prerequisite (IP-1 to IP-7) or a value that the specification already says how to obtain (the DEN-1 model through the staged M4 decision; thread count at most 8 and recorded; library versions in the execution addendum; `π`, the variant-aggregation rule and the C2 variant in each study's own record). None of these is a methodological choice left open.

**Final status: READY FOR G4 APPROVAL.** G4 is not approved by this document; the approval belongs to the owner.

No retrieval code implemented. No retrieval executed. No dataset modified. No frozen data modified. No benchmark executed. No model weights downloaded. No commit or push.
