# Controlled Retrieval — Implementation audit (G4.1)

| | |
|---|---|
| **Result** | **IMPLEMENTATION AUDIT — PASS WITH DOCUMENTED AMBIGUITIES** (accepted by the owner). G4.1 closure of the ambiguities: **section L** — all 13 are decided; none is open as a methodological question |
| **Date** | 2026-10-05 |
| **Audited** | `src/retrieval/` (18 modules), `src/data/{capture,derivation,textnorm}.py`, the `product_label`/`CaptureAttempt` additions to `models.py`, `loader.py`, `validation.py` |
| **Against** | `docs/CONTROLLED_RETRIEVAL_SPECIFICATION.md` (G4, approved), `docs/financial_services/…v0.4.0.md` (12.2, 13, 14.2, 15, 24.3) |
| **Nature** | Static and dynamic audit of the implementation. The methodology was not changed, no evaluation was executed, Financial Services was not built, no model was downloaded, nothing was committed |
| **Classification used** | `SPEC_COMPLIANT` · `IMPLEMENTATION_BUG` (corrected: the specification determines the solution) · `SPECIFICATION_AMBIGUITY` (reported, **not** closed) · `NEW_METHODOLOGICAL_DECISION_REQUIRED` (none found) |

Eleven implementation bugs were found and corrected (section B); thirteen ambiguities were documented (section C) and **decided by the owner in G4.1 (section L)**. Sections A–K are the first-pass record and are kept as written where they describe the audit; section L records what changed. No new methodological decision is required to continue, but the ambiguities of section C need the owner's confirmation before the pre-registration is written.

---

## A. Traceability matrix

`PASS` = the rule is implemented by the named function, a test exercises it, and the audit found no deviation. Test files are under `tests/`.

| # | Specification | Code (`src/…`) | Test | Status |
|---|---|---|---|---|
| 1 | Q-1/Q-2 retrieval string is `Query.text` only; `context` never added | `retrieval/harness.py:rank_queries` | `test_retrieval_reproducibility::test_the_string_passed_to_a_retriever_is_query_text_only_never_the_context`; `test_retrieval_integration::test_the_context_of_a_query_does_not_reach_any_retriever` | PASS |
| 2 | 5.2, R-1, R-2 chunk is the unit; every chunk indexed, text verbatim | `retrieval/corpus.py:corpus_texts` | `test_retrieval_integration::test_every_retriever_ranks_every_chunk_of_every_query` | PASS |
| 3 | 6.1 C-1…C-4 corpus eligibility, `dataset_hash` = SHA-256 of `MANIFEST.sha256` | `retrieval/corpus.py:check_corpus_eligibility`, `dataset_hash` | `test_retrieval_reproducibility::test_refuses_a_dataset_that_is_not_frozen`, `…not_eligible`, `…names_a_different_dataset_identity` | PASS |
| 4 | 8.2 PRE-1 (NFKD, strip marks, casefold, `[0-9a-z]+`, symbols are separators) | `data/textnorm.py:pre1_tokens` | `test_retrieval_vectors::test_pre1_definition`; `…::test_pre1_equals_the_entity_mention_tokenizer`; `test_product_label::test_pre1_equals_entity_tokens_exactly_on_a_fixed_fixture` | PASS |
| 5 | 8.3 BM25 Lucene form, `k1 = 1.2`, `b = 0.75`, `math.log`, `avgdl` = integer total / N, ascending summation, distinct terms, no stemming/stopwords/expansion | `retrieval/lex.py:LexIndex.idf`, `LexIndex.scores`, `LexIndex.rank`, `K1`, `B` | `test_retrieval_vectors::test_tv_lex_1_*`, `…::test_lex_1_*` | PASS (see C-6) |
| 6 | 8.3 independence of `PYTHONHASHSEED` | same | `test_retrieval_vectors::test_lex_1_scores_are_bit_identical_across_processes_…`, `…::test_tv_lex_1_is_reproduced_in_independent_processes_…` | PASS |
| 7 | 8.4 DEN-1: NFC + prefix, no truncation, exact cosine in binary64, batch 1, float32, CPU | `retrieval/dense.py:DenseIndex`, `passage_input`, `query_input`, `l2_normalise`, `dot`, `DenseConfig`, `InputTooLong` | `test_retrieval_dense::*`, `test_implementation_audit::test_the_dense_configuration_cannot_record_something_other_than_env_1` | PASS (reference encoder never run against a real model) |
| 8 | 8.4 M1–M7, tie-break, closed pool, M4 on the frozen corpus | `retrieval/model_selection.py:apply_msr1`, `evaluate_criteria`, `materialise_longest_input` | `test_retrieval_dense::test_the_literal_application_of_m2_*`, `…tie_break_*`, `…m4_*`; `test_implementation_audit::test_the_selector_never_changes_model_when_m4_fails` | PASS (see C-2, C-3) |
| 9 | 8.4 BD-1b no-eligible-model clause; HYB-1 not executed without DEN-1 | `ModelDecision.hybrid_available`, `DENSE_UNAVAILABLE_MESSAGE`; `retrieval/harness.py:run_evaluation` | `test_retrieval_dense::test_if_no_candidate_satisfies_m4_*`; `test_retrieval_reproducibility::test_refuses_dense_without_a_materialised_m4_and_hybrid_without_dense` | PASS |
| 10 | 8.5 HYB-1: RRF `k = 60`, total-order inputs, constant weights, zero-score tail kept | `retrieval/rrf.py:fuse`, `zero_lex_in_top_k` | `test_retrieval_vectors::test_tv_hyb_1_*`, `…::test_hyb_1_*` | PASS |
| 11 | 18 `TIE-1`: score, then SHA-256(`dataset_hash:chunk_id`) | `retrieval/tie.py:tie_key`, `order_ids` | `test_retrieval_vectors::test_tv_tie_1_*`, `…::test_tie_1_*`; `test_implementation_audit::test_the_tie_break_reads_no_entity_document_or_position` | PASS |
| 12 | 9 ranking depth `N`, total order | `retrieval/ranking.py:Ranking`; `harness.evaluate_ranking` (coverage check) | `test_retrieval_vectors::test_rankings_are_total_orders_*`; `test_retrieval_reproducibility::test_evaluate_ranking_refuses_an_unregistered_cut_off_or_threshold` | PASS |
| 13 | 10 `K` set `{1,3,5,10,20}`, primary 10, `1 ≤ K ≤ N` | `retrieval/metrics.py:REPORTED_K`, `PRIMARY_K`, `check_k`, `InvalidK` | `test_retrieval_metrics::test_an_invalid_k_is_refused_not_scored`; `…::test_the_registered_cut_offs_thresholds_and_gains` | PASS |
| 14 | 11 thresholds `t = 2` primary, `t = 3` alongside; no other | `metrics.THRESHOLDS`; `harness.evaluate_ranking` | same + `…::test_evaluate_ranking_refuses_an_unregistered_cut_off_or_threshold` | PASS |
| 15 | 5.1 / FS 13 `R_t(n)`, `g`, `g_e`, `D`, `S`, `absent_stated` | `data/derivation.py:DerivedRelevance.*` | `test_implementation_audit::test_g_ge_D_S_and_absent_stated_equal_the_specification_formulas` (40 seeded worlds vs an independent reference); `test_derived_relevance.py` (50 tests, unchanged) | PASS |
| 16 | 11 Hit Rate, Precision (denominator `K`), Recall (+ ceiling), MRR (full list), nDCG linear/exponential | `retrieval/metrics.py:hit_rate_at_k`, `precision_at_k`, `recall_at_k`, `recall_ceiling`, `reciprocal_rank`, `ndcg_at_k`, `gain_*` | `test_retrieval_metrics::*` (appendix C worked example) | PASS |
| 17 | 12.3 Evidence Recall: cell → qualifying chunk → covered (not chunk counts) | `retrieval/evidence.py:build_entity_cells`, `qualifies`, `cell_coverage`, `evidence_recall` | `test_retrieval_evidence::test_one_qualifying_chunk_covers_a_cell_*`, `…per_dimension_and_per_subject`, `…several_cells_*`, `…the_relevant_set_is_the_union_of_the_cells` | PASS |
| 18 | 12.4 strata: conditional, absent-only, source class, essential (`t = 3`) | `evidence.py:conditional_stratum`, `absent_only_stratum`, `source_class_stratum` | `test_retrieval_evidence::test_the_conditional_stratum_*`, `…absent_only_*`, `…source_class_*` | PASS |
| 19 | 12.4.1 product-level stratum, own denominator, never mixed | `evidence.py:build_product_cells`, `product_level_recall`, `dataset_has_product_labels`; `derivation.py:normalise_product_label` | `test_retrieval_evidence::test_entity_level_recall_can_hide_*`, `…product_cells_use_the_normalised_label_*`, `…product_level_undefined_reasons`; `test_product_label.py` | PASS |
| 20 | 12.5 `ER^aff_e` | `evidence.py:entity_evidence_recall`, `entity_undefined_reason` | `test_retrieval_evidence::test_entity_recall_uses_only_affirmative_cells_*` | PASS (see C-4) |
| 21 | 12.9 F-1 contract | `derivation.py:AnnotationFact`, `DerivedRelevance.annotation_facts` | `test_derivation_facts.py`; `test_implementation_audit::test_annotation_fact_exposes_exactly_the_contract_attributes` | PASS |
| 22 | 13 undefined, never 0; aggregates over defined values | `retrieval/undefined.py:Undefined`, `aggregate`; `aggregation.py` | section 10 matrix; `test_retrieval_metrics::test_aggregates_are_means_over_defined_values_*` | PASS |
| 23 | 14 competitive position, peer set from the Ground Truth, `π` an input | `retrieval/position.py:peer_set`, `best_position`, `peer_position`, `is_competitive` | `test_retrieval_position.py` (10) | PASS |
| 24 | 15 run-time neutrality gate on the exact string incl. prefix | `retrieval/neutrality.py:check_query_strings`; called in `harness.run_evaluation` | `test_retrieval_reproducibility::test_the_run_time_neutrality_gate_*` | PASS |
| 25 | 16 Run Record (identity, instrument, inputs, environment, outputs, integrity); write-once | `retrieval/runrecord.py:RunRecord.missing_fields`, `finalize`, `write_run_record`, `output_entry`, `input_entry` | `test_retrieval_reproducibility::test_a_run_cannot_be_registered_without_the_required_fields`, `…write_once`, `…dense_run_record_*` | PASS |
| 26 | 10.1 ENV-1 (≤ 8 threads, float32, batch 1, offline, SHA-256 artefacts) | `retrieval/environment.py`, `dense.DenseConfig.__post_init__`, `dense.verify_artifacts`, `TransformersEncoder` | `test_retrieval_dense::test_threads_are_fixed_and_at_most_eight`, `…artifacts_*`; `test_implementation_audit::*` | PASS (see C-12) |
| 27 | 17 determinism: double run, replication criterion | `harness.run_evaluation`, `runrecord.compare_runs`, `numeric.sequential_sum` | `test_retrieval_reproducibility::test_the_determinism_check_*`; `test_retrieval_integration::test_the_pipeline_is_deterministic_in_process_and_across_hash_seeds` | PASS (see C-9) |
| 28 | 19 / 19.1 no tuning; verification vs evaluation run | `harness.run_evaluation` (no parameter inputs), `evaluate_ranking` | `test_retrieval_reproducibility::test_there_is_no_input_through_which_a_result_or_a_parameter_could_enter` | PASS |
| 29 | 20 pre-registration, two stages, run must match | `retrieval/preregistration.py:missing_fields`, `require_complete`, `check_run_matches` | `test_retrieval_reproducibility::test_the_preregistration_must_be_complete_*`, `…test_a_run_must_match_its_preregistration_exactly` | PASS (see C-10) |
| 30 | evaluation guard | `harness.run_evaluation`, `require_evaluation_conditions` | `test_retrieval_reproducibility::test_refuses_*` (10 cases) | PASS |
| 31 | 11.3 aggregation (per need, with/without control, per group), chance values | `retrieval/aggregation.py` | `test_retrieval_aggregation.py` (5) | PASS (see C-8) |
| 32 | FS 12.2 `product_label` iff scope product; normalisation = PRE-1 | `models.py:EvidenceAnnotation.product_label`; `derivation.py:product_label_issues`; `validation.py` rule `product_label` | `test_product_label.py` (10) | PASS |
| 33 | FS 24.3 `CaptureAttempt`; 15 S3; H-2 | `models.py:CaptureAttempt`; `data/capture.py:capture_attempt_issues`, `failed_capture_slots`, `unresolved_slots`; `derivation.py:support_status` | `test_capture_attempt.py` (16); `test_implementation_audit::test_a_failed_capture_whose_slot_is_not_in_the_mapping_*` | PASS (see C-7) |

**Rules audited: 33. PASS: 33. FAIL: 0.** (After the corrections of section B.)

---

## B. Implementation bugs found and corrected

All of them are cases in which the specification determines the behaviour; none changes a definition.

| ID | Bug | Effect | Correction | Test |
|---|---|---|---|---|
| B-1 | `evaluate_ranking(capture_attempts=())` and the entity-level functions defaulted to **no** capture failures | A failed capture (S3, "unknown") would silently be reported as an entity without evidence (S1) | `evaluate_ranking` defaults to the dataset's own `capture_attempts`; `capture_attempts` has **no default** in `entity_evidence_recall`, `entity_undefined_reason`, `peer_position` and `support_status` | `test_implementation_audit::test_the_defaults_that_would_hide_a_failed_capture_*` |
| B-2 | A failed capture on a slot **missing** from the `slot_needs` mapping was ignored (`.get(slot, ())`) | Same as B-1, and a guessed "serves no need" | `failed_capture_slots` raises for an unmapped slot (fail closed) | `…::test_a_failed_capture_whose_slot_is_not_in_the_mapping_is_refused_not_ignored`, `…::test_the_slot_mapping_is_never_inferred_from_names` |
| B-3 | Built-in `sum` was used for float sums (dot product, L2 norm, DCG/IDCG, aggregate means). **Python ≥ 3.12 uses compensated summation**: `sum([0.1]*10)` is `1.0` on 3.13 and `0.9999999999999999` on ≤ 3.11 | Scores and metrics could differ in the last bit between Python versions (a tie could break differently) | `retrieval/numeric.py:sequential_sum`: fixed left-to-right binary64 accumulation, used everywhere a float is summed | `…::test_sequential_sum_is_plain_left_to_right_*`, `…::test_every_float_sum_of_the_instrument_is_a_fixed_order_sum` |
| B-4 | `m7=True` was hard-coded; `CandidateFacts` defaulted `has_immutable_revision=True`, `reproducible_tokenizer=True`, `hosted_api_only=False` | A criterion could be satisfied by omission | M7 is an explicit keyword attestation with no default (`False` makes every candidate ineligible); the three facts have no defaults | `…::test_m7_is_an_explicit_attestation_*`, `…::test_a_candidate_fact_can_never_be_assumed` |
| B-5 | `DenseConfig` accepted any `dtype`/`batch_size`/`seed`/`pooling`; `verify_artifacts({})` verified nothing and passed | A record could claim float32/batch 1 while recording otherwise; any file could pass the SHA-256 check | `DenseConfig.__post_init__` enforces ENV-1 and the closed DEN-1 definition; an empty artefact map is refused | `…::test_the_dense_configuration_cannot_record_something_other_than_env_1`, `…::test_verifying_zero_artefacts_is_refused` |
| B-6 | The Run Record could be built without required fields: `lockfile_hash=None` allowed, no embedding-matrix hash stored (it was computed for the determinism check only), `n_score_positive` null for DEN-1/HYB-1, a single timestamp instead of start and end | A run was not reconstructible from its record (specification 16) | `RunRecord.finalize` refuses a record lacking any required field (`RunRecordIncomplete`); `output_entry` computes `n_score_positive` for every retriever; `output_summary` stores the embedding hash and its definition; `timestamp_utc_start`/`timestamp_utc_end` | `test_retrieval_reproducibility::test_a_run_cannot_be_registered_without_the_required_fields` and 3 more |
| B-7 | The evaluation guard checked completeness, eligibility and dataset identity only. It did **not** check that the requested retrievers, the Configuration Manifest hashes, the lockfile hash, the thread count, the `K` set, the thresholds and the tie rule were the **pre-registered** ones; `lockfile_hash` was optional; an arbitrary encoder could be injected | A run on an un-registered or altered configuration would have started | `check_run_matches` (fail closed on any difference); `lockfile_hash` required; the encoder must be a `TransformersEncoder` built from exactly the materialised configuration | `…::test_refuses_a_retriever_that_is_not_in_the_registry_or_not_preregistered`, `…::test_refuses_a_configuration_that_differs_*`, `…::test_refuses_an_encoder_that_is_not_the_preregistered_reference_encoder` |
| B-8 | `evaluate_ranking` accepted any `K` or threshold and a ranking that did not cover the corpus | An unregistered cut-off or threshold, or a partial ranking, could be scored | Refused (`ConfigurationNotRegistered`; ranking must equal the corpus) | `…::test_evaluate_ranking_refuses_an_unregistered_cut_off_or_threshold` |
| B-9 | `Ranking` accepted NaN/inf scores | An undefined order | Refused | `…::test_a_ranking_with_a_non_finite_score_is_refused` |
| B-10 | U10 (`stale_only`) was a reason code that was **never reported**: stale-only evidence was silently dropped | The specification requires it to be reported | `evidence.stale_only_cells`; reported per need and threshold in `evaluate_ranking` | `test_retrieval_evidence::test_u10_*` |
| B-11 | `snapshot()` claimed `"network": "disabled"` as if measured | A declaration presented as a fact | Recorded as `disabled (declared; …)`; the field says it is a declaration | `…::test_the_environment_snapshot_records_the_required_fields` |

After the corrections the Hospitality baseline, the frozen data and all earlier tests are unchanged.

---

## C. Ambiguities (documented, **not** closed)

None is closed unilaterally. Each has a minimal reading in the code, listed so that the owner can confirm or amend it before the pre-registration.

| ID | Ambiguity | Reading implemented | Affects results? |
|---|---|---|---|
| C-1 | **Embedding-matrix hash** (16): the specification says "SHA-256 of the embedding matrix" without a serialisation | See section D: raw (pre-normalisation) vectors, little-endian float64, concatenated in chunk-file order, no header; the definition string is stored in the Run Record. Class: `SPECIFICATION_AMBIGUITY`, **non-methodological** (used only to compare runs and for provenance) | No |
| C-2 | **M5** (CPU float32 within the ENV-1 budget) has no operational test | A necessary condition only: the weight file is smaller than the 8 GB RAM target. The real check is the run itself under ENV-1 | No (selection) |
| C-3 | **M7** (decided without any retrieval result): who attests it and how it is verified | The caller must pass an explicit boolean attestation; there is no mechanical verification | No |
| C-4 | **`ER^aff_e` coverage rule** (12.5 selects the cells; it does not restate how a cell is covered) | The coverage rule of 12.3 (any qualifying chunk of the cell) | Yes (entity-level metric) |
| C-5 | **Reason code at `t = 3`** for an entity with `0 < S < 3` (U8 names only `S = 1`) | `weak_support_only` | Yes (a label, not a value) |
| C-6 | **Parenthesisation** of the BM25 formula as printed | Evaluated left to right: `idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl))` | Last bits only |
| C-7 | **H-2 and `support_status`**: how `required_document_slots` is encoded in the manifest and where the slot → needs mapping comes from (the Slot Matrix is not approved) | Pure functions over explicit `(entity_id, slot)` pairs and an explicit `slot_needs` mapping; not connected to the manifest; nothing is invented | Yes if the mapping is wrong |
| C-8 | **`need_class` and `variation_type`** are specified (FS 24.5, 24.6) but not in the data model | `aggregation` takes the control needs and the group of each query as inputs | No |
| C-9 | **libm**: `math.log` and `math.log2` may differ in the last bit between platforms; the specification requires binary64 but does not name a libm | Recorded (`os`, `python`); the cross-environment criterion of 17 (identical top-`K` sets) applies | Last bits only |
| C-10 | **Pre-registration record schema**: Appendix B lists fields, not types | The guard needs `stage1.retrievers` (list of ids), `stage2.configuration_hashes` (id → hash), `stage2.thread_count`, `stage2.lockfile_hash`, `stage1.k_set`, `primary_k`, `thresholds`, `tie_breaking` | No (process) |
| C-11 | **Artefact set** for the SHA-256 check: ENV-1 says weight *and tokenizer* files; the hub gives a hash only for the weight and for large tokenizer files, none for `config.json` etc. | `CandidateFacts` carries the weight hash; the complete map is the stage-2 addendum's, supplied to `verify_artifacts` | No |
| C-12 | **Offline / network**: ENV-1 requires an offline run; code cannot prove the absence of network access | The harness performs none; `OFFLINE_ENV` is set for the encoder; recorded as a declaration | No |
| C-13 | **Multiplicity** (19: every registered configuration is reported) is a process rule | Not enforceable in code; `write_run_record` is write-once and each run is recorded | No |

---

## D. Embedding hash — what the code does today (audit item 15)

| Aspect | Current behaviour |
|---|---|
| Vectors hashed | The **raw model output** of each chunk, **before** L2 normalisation |
| dtype | little-endian IEEE-754 **binary64** (`struct.pack("<{d}d")`); each component is the exact float64 value of the float32 output |
| Shape | `N × dimension` (every vector is checked to have `dimension` components) |
| Serialisation | the `N` vectors concatenated; no header, no separators, no shape prefix |
| Bytes hashed | `N · dimension · 8` |
| Chunk order | the order of the frozen chunk file (the insertion order of `corpus_texts`) |
| Query vectors | not included |
| Recorded | `output_summary.embedding_matrix_sha256` and `embedding_hash_definition` |

Classification: **SPECIFICATION_AMBIGUITY (non-methodological)**. It cannot change a ranking or a metric; it only serves to compare the two runs and as provenance. It is not closed here.

---

## E. Defaults

Every default value of a function of the instrument is pinned by `tests/test_implementation_audit.py::test_every_default_of_the_instrument_is_on_the_allowlist`: a new default fails the test until it is justified.

| Default | Verdict |
|---|---|
| `slot_needs = None` (`entity_undefined_reason`, `entity_evidence_recall`, `peer_position`, `support_status`, `evaluate_ranking`) | **Permitted**: it means "mapping not supplied" and **fails closed** if a failed capture needs it |
| `dense_index = None` (`rank_queries`) | Permitted: DEN-1/HYB-1 without an index are refused |
| `evaluate_ranking(ks = REPORTED_K, thresholds = THRESHOLDS)` | Permitted: they are the registered values; any other value is refused |
| `evaluate_ranking(capture_attempts = None)` | Permitted: it means the dataset's own records, never "none" |
| `evaluate_ranking(entity_ids = None)` | Permitted: every subject is reported (15); an explicit subset must be pre-registered |
| `run_evaluation(model_decision = None, encoder_factory = None)` | Permitted: no dense retriever; DEN-1/HYB-1 refused |
| `apply_msr1(candidates = VERIFIED_CANDIDATES)` | Permitted: the closed pool; another pool cannot pass the configuration-hash check of an evaluation |
| `apply_msr1(longest_input_tokens = None)` | Permitted: M4 not yet evaluated, the decision is **provisional** and cannot run (BD-1b) |
| `output_entry(extra = None)`, `compare_runs(embedding_hash_* = None)` | Permitted: a DEN-1/HYB-1 record without an embedding hash cannot be finalised |
| `relevant_chunks(threshold = 2)` | Permitted: the primary threshold of FS 13.3 / 11 |
| `lockfile_hash`, `seeds`, `capture_attempts` (low-level), `no_retrieval_result_exists`, the three candidate facts | **Removed** (B-1, B-4, B-6): no default |
| Constants `K1`, `B`, `RRF_K`, `REPORTED_K`, `PRIMARY_K`, `THRESHOLDS`, `MAX_THREADS`, `DTYPE`, `BATCH_SIZE`, `SEED` | Permitted: fixed by the specification; none is an argument of `run_evaluation` |
| `None` converted to a value | None remains except `capture_attempts → dataset records` (above) |
| `0` as a substitute for undefined | **None**: `Undefined` has no truth value and no numeric form; tests `test_no_undefined_is_ever_a_number`, `test_an_undefined_value_cannot_be_used_as_a_number` |
| Implicit thresholds, `K`, weights, peer sets | None: constants above; the peer set is `{e : S(e,n) ≥ t}` from the Ground Truth; weights are the constants 1 of RRF (no argument) |
| Retriever or model selected automatically | None: the registry is closed; `apply_msr1` has no fallback; the model decision is an input of the run |
| Silent fallback | None found after B-1…B-9 |
| Orderings | `sorted(tokens)` (code points), `order_ids` (score, SHA-256 key); `sorted` of dict keys in reports. No insertion-order dependence in a ranking |
| Seeds / random | No randomness anywhere (test forbids `random`, `secrets`); the recorded seed `0` has no effect; `torch.manual_seed(0)` only in the encoder |
| Hash functions | SHA-256 (`hashlib`) only; builtin `hash` is forbidden by test |
| Locale | Not used (test forbids `locale`); `casefold` and `sorted` are locale-independent |
| Unicode | NFKD+casefold (PRE-1), NFC (dense); `unicodedata.unidata_version` recorded |
| Float precision | binary64; `sequential_sum` (B-3); `math.log`, `math.log2` (C-9) |
| Rounding | None in the instrument (rounding appears only in test assertions) |
| Truncation | None: `InputTooLong` instead |

---

## F. Leakage audit (audit item 18)

A "route" is a way in which a result could change a model, retriever, `K`, threshold, gain, peer set, `π`, variant, product stratum, query or tokenisation.

| Route | Exists? | Control |
|---|---|---|
| Result → model | No | `apply_msr1` reads facts and corpus token lengths only; `run_evaluation` has no model argument other than the pre-registered decision; configuration hash must match |
| Result → retriever / registry | No | Registry closed in code (`rank_queries`, `run_evaluation`); un-registered retriever refused |
| Result → `K`, thresholds | No | Constants; `evaluate_ranking` refuses others; `check_run_matches` compares with the record |
| Result → gain | No | The two gains are constants of `metrics.py`; no argument selects one by value |
| Result → peer set | No | `peer_set` takes no ranking (test `test_the_peer_set_does_not_depend_on_any_ranking`) |
| Result → `π`, variant aggregation | No | `is_competitive(pi)` has no default; aggregation takes pre-registered inputs (C-8) |
| Result → product stratum | No | Defined by the data (`product_label` present or not); cannot be switched on by values |
| Result → query / tokenisation | No | `Query.text` verbatim; PRE-1 and the dense preprocessing are fixed; `context` never read |
| **Reporting subset** (`entity_ids`) | Possible, **process-level** | A subset hides entities; the default reports all subjects; a subset must be pre-registered (reporting rule 15) |
| **Re-running with another `run_id`** | Possible, **process-level** | Each run is write-once and carries the pre-registration hash; spec 19 requires reporting all (C-13) |
| **Injected encoder** | Closed | Only a `TransformersEncoder` with the materialised configuration is accepted |
| **Hospitality as a dry run** | Closed by 19.1 | A retriever on a real dataset is an evaluation run: guard refuses without the record |
| Ground Truth built from retriever output | Out of scope of code | FS 22.3: the Ground Truth is fixed beforehand |

Result: **no route in code**; two process-level routes documented.

---

## G. Synthetic integration (audit item 20)

`tests/synthetic_pipeline.py` and `tests/test_retrieval_integration.py` (9 tests) run, on an invented corpus of 24 chunks, 3 queries, a Ground Truth with `exists`, `absent`, `conditional`, claim, stale and product-scope annotations, a stand-in dense encoder (SHA-256) and a validated in-memory dataset (0 validation issues): `Information Need → Query → corpus → Ground Truth → LEX-1 → synthetic dense → HYB-1 → ranking → metrics → Evidence Recall → Run Record`.

Results: every retriever ranks all 24 chunks of every query; HYB-1 equals the RRF of the two stored lists; the Ground-Truth semantics survive (7 relevant chunks and 4 entity-level cells at `t = 2`; the stale chunk and the claim are not relevant; the two stated absences are; the product-level stratum has its own denominator; an entity with only a claim is `weak_support_only`, never 0); no undefined value is a number; the three variants share one relevant set; the evaluator recomputes **identical** metrics from the stored Run Record; the whole result is bit-identical in-process and in separate interpreters with `PYTHONHASHSEED` ∈ {0, 1, 7, random}; `Query.context` does not reach any retriever.

---

## H. Test suite

`385` earlier tests + `87` new = **`472` passed**.

---

## I. Dataset, J. Evaluation, K. Git

- **Financial Services = NOT BUILT / NOT FROZEN** (`status = draft`, manifest only, no records). Hospitality v0.3.2: 7 of 7 data files identical to the tag; manifest verified.
- **Evaluation: NOT EXECUTED.** No retriever has run on Hospitality or Financial Services; no model weights downloaded; no benchmark.
- **Git:** HEAD `c0c85d0`, no commit, no push.

## Result

**IMPLEMENTATION AUDIT — PASS WITH DOCUMENTED AMBIGUITIES.** The bugs of section B are corrected; the ambiguities of section C (above all C-4, C-5, C-7, C-10) need the owner's confirmation before the pre-registration is written. The audit does not advance to the construction of the dataset or to any evaluation.


---

## L. G4.1 — Decisions of the owner and their application (2026-10-06)

The owner accepted the audit and decided the thirteen ambiguities. No new methodological decision was introduced: each item below is either one of those decisions, a consequence of it, or a documentation of what the code already did. No bug was found while applying them. The 11 bugs of section B stay corrected.

### L.1 Behaviour that changed *because of a decision* (not bugs)

| Decision | Before | After |
|---|---|---|
| C-4 | `ER^aff_e` covered a cell with *any* qualifying chunk of the cell, including a chunk whose only annotation of the cell was an `absent` statement | The covering chunk must itself be **affirmative** (`exists`/`conditional`), qualifying and not stale (`Cell.affirmative_chunks`); overall Evidence Recall keeps the 12.3 rule |
| C-2 | `m5 = weight file < 8 GB` (a pass) | `m5 = None` (**NOT MATERIALIZED**) until real ENV-1 evidence (`M5Evidence`, `dense.materialise_m5`); the size is `m5_sanity` only; failing evidence makes dense `unavailable` with no replacement; DEN-1/HYB-1 run only from status `materialised` |
| C-3 | `m7` came from a boolean | `M7Attestation` (who/what, when, artefacts, result) kept in the decision and in the Run Record |
| C-10 | free-form completeness check | typed, fail-closed validator (`validate_structure`, `validate_against_dataset`) |
| C-13 | none | `entity_ids`, `additional_configurations` pre-registered; append-only run index written **before** any ranking |
| C-12 | `network` a string | `{declared, verified}`; `verified` is `False`: nothing in the code proves absence of network |
| C-9 | Python, OS, packages | plus implementation, architecture and the relevant versions |

### L.2 The thirteen ambiguities after G4.1

Classes: **CLOSED** (decided and implemented), **IMPLEMENTATION DETAIL** (decided; remains a detail of how the code does it), **PENDING MATERIALIZATION** (decided; the value or evidence exists only when the frozen Financial Services corpus, a real run or the pre-registration exists).

| ID | Decision | Class | Where it lives | Tests |
|---|---|---|---|---|
| C-1 | The embedding-hash procedure is documented (spec 16) before any real run; algorithm unchanged; an identifier, never a metric | CLOSED + IMPLEMENTATION DETAIL | `dense.EMBEDDING_HASH_DEFINITION`, spec 16 | `test_c1_the_embedding_hash_is_the_documented_procedure`, `…_never_a_metric_or_a_ranking_input` |
| C-2 | M5 is `NOT MATERIALIZED` until real ENV-1 evidence; budget, dtype, batch, threads and model are never changed to pass | CLOSED; evidence **PENDING MATERIALIZATION** | `model_selection.M5Evidence`, `apply_msr1`, `dense.materialise_m5` | `test_c2_*` (7) |
| C-3 | Explicit attestation kept; recorded in the Run Record; no invented automatic check | CLOSED; the attestation itself **PENDING** (made at pre-registration) | `model_selection.M7Attestation`, `RunRecord` | `test_c3_*` (2) |
| C-4 | `covered(cell, K) = exists qualifying chunk within the top K` | CLOSED | `evidence.entity_evidence_recall`, `Cell.affirmative_chunks` | `test_c4_*` (5) |
| C-5 | `weak_support_only` for `0 < S < 3` at `t = 3`; distinct from U8, U4 and 0 | CLOSED | `evidence.weak_support_rule`, `entity_undefined_reason` | `test_c5_*` (9 cases for S = 0..3 at t = 2, 3) |
| C-6 | BM25 expression order kept exactly; formula not rewritten | IMPLEMENTATION DETAIL | `lex.LexIndex.scores` | TV-LEX-1 tests (unchanged) |
| C-7 | H-2 a pure function over explicit pairs; `support_status` takes `slot -> needs` explicitly and fails closed; nothing invented | CLOSED; the slot matrix and manifest encoding **PENDING** (Gate A not approved) | `data/capture.py`, `derivation.support_status` | `test_c7_*` (3) |
| C-8 | `need_class` and `variation_type` are aggregator inputs, not model fields, not inferred | CLOSED; values **PENDING** (pre-registration) | `retrieval/aggregation.py`, `preregistration` | `test_c8_*` (2) |
| C-9 | `math.log`, `math.log2` kept; platform and relevant versions recorded; tolerance is that of section 17 | IMPLEMENTATION DETAIL | `lex.py`, `metrics.py`, `environment.snapshot` | `test_c9_*`, `test_the_environment_records_the_platform_and_the_relevant_versions` |
| C-10 | The pre-registration is a typed structure; the validator fails closed | CLOSED; the record itself **PENDING** | `retrieval/preregistration.py` | `test_retrieval_preregistration.py` (about 150 cases) |
| C-11 | Mandatory / execution / optional hashes distinguished; none invented; stage 2 completes them | CLOSED; stage-2 hashes **PENDING MATERIALIZATION** | `preregistration.HASH_CATEGORIES`, `validate_structure` | `test_c11_*` |
| C-12 | `network: disabled` is declared, not verified; the code never claims proof | IMPLEMENTATION DETAIL | `environment.snapshot`, `RunRecord.missing_fields` | `test_c12_*`, `test_the_run_record_distinguishes_declared_from_verified_for_the_network` |
| C-13 | Process rule kept; `entity_ids` and additional configurations pre-registered; every run is kept | CLOSED (process rule + append-only index); reporting discipline **PENDING** | `retrieval/runindex.py`, `harness.run_evaluation` | `test_c13_*` (3) |

**Closed: C-2 (rule), C-3 (rule), C-4, C-5, C-7 (architecture), C-8 (architecture), C-10, C-11 (rule), C-13.** Implementation details: C-1, C-6, C-9, C-12. Pending materialisation: the M5 evidence, the M7 attestation, the slot matrix and mapping, the values of `need_class`/`variation_type`, the pre-registration record, the stage-2 hashes. **No new methodological decision.**

### L.3 State

- Tests: 472 (audit) → **628 passed**.
- Financial Services: **NOT BUILT / NOT FROZEN**. Evaluation: **NOT EXECUTED**. DEN-1: **NOT MATERIALIZED**. M4: **PENDING FS FROZEN CORPUS**. M5: **NOT MATERIALIZED**.
- Hospitality v0.3.2: frozen, byte-identical. No model weights downloaded. No commit, no push.
- The next gate, **IP-1 — Financial Services dataset construction**, is separate and has **not** been started.


---

## M. IP-1 note — two audit tests rewritten (2026-10-06)

IP-1 (Financial Services Ground Truth construction) implements the schema of the Financial Services specification section 24. Two G4.1 tests asserted that two things were **absent** from the data model; both are rewritten, not deleted, and the decisions they protect are unchanged.

| Test | What it asserted | What it asserts now | Decision it protects |
|---|---|---|---|
| `test_c7_h2_is_a_pure_function_over_explicit_pairs_and_does_not_read_the_manifest` | `DatasetManifest` has no `required_document_slots` | The manifest has the field because 24.8 defines it; `data.capture.unresolved_slots` is still pure over the pairs the caller supplies and does not read the manifest (`data.fs_rules.required_slot_pairs` derives the pairs and passes them in); `Dataset` has no slot field; the slot names are still absent from `capture.py`, `derivation.py` and `retrieval/` | C-7 (H-2 pure function; `support_status` receives `slot -> needs` explicitly and fails closed) |
| `test_c8_the_aggregator_receives_need_class_and_variation_type_and_defaults_nothing` | `InformationNeed` and `Query` have no `need_class` / `variation_type` | They have them (24.5, 24.6); the aggregator still receives both as explicit inputs, has no default and does not import `data.models` | C-8 (inputs of the aggregator; never inferred) |

**Reading to confirm (O-6 of `docs/financial_services/IP1_BUILD_STATUS.md`).** C-8 says the two are "aggregator inputs, not data-model fields"; 24.5 and 24.6 define them as dataset fields of the Financial Services dataset. They are compatible if "not model fields" is read as "the evaluator does not depend on them being model fields". If the owner meant that they must **not** be model fields, the fields are removed and H-1 (one query of each `variation_type`) must then be checked from the pre-registration instead of the dataset.

Tests: 628 → 728 passed (IP-1 adds 100). No retrieval ran; Hospitality is byte-identical.
