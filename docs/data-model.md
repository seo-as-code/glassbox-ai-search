# Data Model

This document explains each Phase 1 model, why it exists as its own concept, and how the five models relate to each other. The implementation lives in [`src/data/models.py`](../src/data/models.py); this file is the narrative version of that code.

## Why five separate models instead of one

A future retrieval/generation pipeline needs to answer questions like *"which chunk was retrieved, from which document, about which entity, in response to which query, expressing which information need?"* — five distinct questions. Collapsing any two of these concepts into one model would make that question unanswerable later without a rewrite. Phase 1 exists specifically to avoid that rewrite (see the repository root README, "Current Scope").

## Entity

```json
{
  "id": "HOTEL_001",
  "name": "Hotel Alfa",
  "category": "hotel",
  "location": "Madrid, España (junto a Feria de Madrid / IFEMA)",
  "attributes": ["business", "IFEMA-adjacent", "meeting_facilities", "airport-access"]
}
```

The real-world subject a future Answer Engine could mention, cite, or recommend. Phase 1 scope is intentionally narrow: **hotels only**. `attributes` is a free-form tag list, not a controlled vocabulary — Phase 1 does not need one, and inventing one before it's needed would be speculative design.

## Document

```json
{
  "id": "DOC_002",
  "entity_id": "HOTEL_001",
  "source": "public_directory",
  "title": "Hotel Alfa — Ubicación y transporte",
  "content": "...",
  "url": null,
  "metadata": {"theme": "location_transport", "content_status": "illustrative_unverified"}
}
```

**Relationship: one Entity → many Documents.** A Document is a single piece of source content about exactly one entity, with a stated `source` type (see "Source model" below). Documents are not themselves retrievable in later phases — they exist so Chunks can trace back to a coherent origin.

`metadata` is an open dict on purpose. Phase 1 uses it for two keys (`theme`, `content_status`) but the schema does not enforce that — a later phase might need different metadata, and the model should not have to change for that.

## Chunk

```json
{
  "id": "CHUNK_003",
  "document_id": "DOC_002",
  "entity_id": "HOTEL_001",
  "text": "El hotel se encuentra contiguo al recinto de IFEMA - Feria de Madrid, en la zona ferial del norte de Madrid.",
  "metadata": {"position": 1}
}
```

**Relationship: one Document → many Chunks.** The Chunk is the unit a future retrieval step will actually return. Two things about this model are deliberate, not incidental:

1. **`entity_id` is duplicated from the parent Document.** A retrieval experiment in a later phase needs to map a returned chunk back to an entity cheaply, on every one of potentially thousands of retrieved chunks, without a join through Document each time. `data/validation.py` enforces that this duplicated value can never drift out of sync with `document.entity_id` — see the `entity_consistency` rule.
2. **Chunking is manual in Phase 1.** No automatic chunker is implemented (see repo root README, "Current Limitations"). Each chunk in the seed dataset is one sentence, split by hand. This keeps Phase 1 focused on the data model rather than on chunking strategy, which belongs to a later phase once retrieval exists to evaluate it against.

## Information Need

```json
{
  "id": "IN_001",
  "name": "Business travel near IFEMA",
  "description": "...",
  "intent": "commercial",
  "context": "2-4 night weekday business trip tied to a trade fair or congress at IFEMA.",
  "constraints": ["short_stay_2_4_nights", "weekday_travel"],
  "dimensions": ["business", "IFEMA_proximity", "meeting_facilities", "quiet_room", "airport_access"]
}
```

*Why* someone is searching, independent of the words they'll type. See `docs/methodology.md` for the full argument for keeping this separate from Query — the short version: the same need produces multiple, linguistically different queries, and that one-to-many relationship is the whole reason this model exists.

`dimensions` are **not keywords** — see methodology.md, "Dimensions are not keywords."

## Query

```json
{
  "id": "Q_001",
  "information_need_id": "IN_001",
  "text": "¿Qué hotel recomendarías para un viaje de negocios cerca de IFEMA?",
  "language": "es",
  "context": "3-day business trip"
}
```

**Relationship: one Information Need → many Queries.** One concrete, linguistically specific formulation. Phase 1 ships 5 Information Needs × 3 queries = 15 queries, mixing Spanish and English formulations of the same need on purpose (see methodology.md, "Query variation").

## RelevanceLabel

```json
{
  "id": "REL_027",
  "entity_id": "HOTEL_006",
  "information_need_id": "IN_002",
  "score": 3,
  "basis": "derived_label",
  "rationale": "Verified 1,300+ sqm wellness area and adults-oriented, waterfront positioning (DOC_034, DOC_035) directly match the need."
}
```

**Relationship: one (Entity, InformationNeed) pair → at most one RelevanceLabel.** This is the one deliberate exception to "no edge between Information Need and Entity yet" (see below) — and it exists specifically because the [Dataset Acceptance Criteria](methodology.md#ground-truth-vs-derived-label) require the corpus to demonstrably have non-trivial, balanced competition per need, which is not something a human reader can verify by eyeballing 60 documents. `score` follows a documented 0–3 scale (0 = irrelevant, 1 = weakly relevant, 2 = relevant, 3 = highly relevant); `basis` is fixed to `"derived_label"` so this can never be mistaken for a fact a document states verbatim. Full rationale for why this is a *label*, not *ground truth*: `docs/methodology.md`. It is the researcher's entity-level **suitability judgment** within the controlled corpus (not comparable with the Financial Services *corpus-derived entity support*); it is not an eligibility to be recommended by any Answer Engine.

## EvidenceAnnotation

```json
{
  "id": "EVID_035",
  "chunk_id": "CHUNK_100",
  "information_need_id": "IN_002",
  "dimension": "wellness",
  "evidence_type": "evidence",
  "evidence_scope": "property",
  "evidence_polarity": "exists",
  "evidence_strength": "high",
  "relevance": "high",
  "evidence_text": "El propio sitio del hotel indica que su zona de bienestar ocupa más de 1.300 metros cuadrados, incluyendo spa, zona de belleza y gimnasio.",
  "rationale": "A specific stated area (1,300+ sqm) and named facility sections — the strongest wellness evidence in the corpus."
}
```

**Relationship: one Chunk → many EvidenceAnnotations** (and one EvidenceAnnotation → exactly one InformationNeed). This is the chunk-level ground-truth layer for the Lab's **controlled** retrieval evaluation — distinct from and more granular than `RelevanceLabel`'s entity-level suitability score (see `docs/methodology.md`, "Suitability vs. retrieval-relevance ground truth"). **Semantics (2026-10-05, `docs/EPISTEMIC_CHARTER.md` section 8):** an `EvidenceAnnotation` is a reproducible, protocol-governed *judgment* of the suitability of a chunk as evidence for an Information Need — Ground Truth about the controlled corpus, "what evidence should be useful". It is **not** the evidence any Answer Engine used or would use, and it carries no probability of that. Its `relevance` field and the derived grades are *corpus-derived relevance*. `dimension` must be one of a *fixed, observable* subset of the parent need's `dimensions` — `data.validation.DIMENSIONS_BY_NEED` is the controlled vocabulary, and abstract-outcome dimensions (e.g. `disconnection`) are permanently excluded from it because they are not directly checkable in text (`docs/methodology.md`, "Evidence must be observable"). `evidence_text` must be traceable to (a substring of) the referenced chunk's `text` — `validate_dataset`'s `evidence_not_traceable` rule enforces this; it may be a sub-span of the chunk, not necessarily the whole thing (`docs/methodology.md`, "Annotation granularity").

`evidence_scope` (`property` / `brand` / `format` / `locality`) and `evidence_polarity` (`exists` / `absent` / `typical`) — added in the v0.3.1 Ground Truth Audit — together answer "who/what is this about, and does the text say it's present, absent, or merely typical?" independently of `evidence_type`. `validate_dataset` enforces one cross-field rule: `evidence_polarity: "typical"` can never pair with `evidence_scope: "property"` (see `docs/methodology.md`, "Evidence scope" and "Evidence polarity" for the full reasoning and the four annotations this rule was written to catch).

## Relationship diagram

```
Entity (1) ──< Document (many) ──< Chunk (many) ──< EvidenceAnnotation (many) >── InformationNeed (1)
   │                                     │                                              │
   │                                entity_id (denormalized, validated)                 │
   │                                                                                    │
   └──< RelevanceLabel (many) >────────────────────────────────────────────────────────┘ ──< Query (many)
```

`RelevanceLabel` is the **only** edge between the Information Need side and the Entity side. It is a researcher judgment, not a retrieval result — the Lab's Controlled Retrieval (Phase 2), Controlled Ranking (Phase 3) and Ground-Truth Evidence evaluation (Phase 4) will compute their own, independent connections between queries and entities (none of which describes an Answer Engine's internals); `RelevanceLabel` exists so Phase 1 can already prove the dataset *supports* a non-trivial version of that future computation, without pretending to perform it.

## Source model

Every Document declares a `source` from a closed set:

| Value | Meaning |
|---|---|
| `official_website` | The entity's own marketing/informational site |
| `official_hotel_page` | A hotel-specific official page (e.g. on a booking or chain platform) |
| `public_directory` | A general-purpose public directory or listing |
| `editorial` | Third-party written coverage (press, guides) |
| `other_public_source` | Anything public not covered above |

Phase 1 does not verify these against a live fetch (see "URL handling" below and root README, "Current Limitations") — the field records what *kind* of source the content is modeled on, not a fetched-and-checked provenance.

## URL handling

`url` is metadata only. Phase 1 does not fetch, crawl, or verify any URL — every document in the seed dataset ships with `url: null` rather than an unverified guess at a real link. `data/validation.py` still checks URL *structure* when a URL is present (scheme + netloc), and `tests/test_documents.py` exercises that check with a fixture, precisely so the rule is proven correct even though the shipped dataset doesn't use it yet.

## Dataset directories, manifest and the v0.4.0 fields

*(Added in Step 1 of the v0.3.2 → v0.4.0 transition; see `docs/methodology.md`, "Dataset registry, versioning and preservation".)*

Datasets live in `data/<domain>/v<version>/` — inner layout unchanged (`entities/entities.jsonl`, `documents/documents.jsonl`, …). Each directory carries a **`dataset.json`** (`data.manifest.DatasetManifest`): `dataset_id`, `version`, `domain`, `description`, `status` (`draft`|`frozen`), `language`, `as_of`, `chunking_policy` (`sentence_per_chunk`|`condition_complete`), `annotation_basis` (EvidenceAnnotations) and `record_provenance` (other layers; absent = `not_recorded`), `require_document_provenance`, `validation` (the numeric thresholds), `id_patterns`, `tangential_themes` and `dimensions_by_need`. A frozen dataset also carries `MANIFEST.sha256`. `load_dataset(settings)` requires the manifest and attaches it to the `Dataset`; `settings_for("dataset_id@version")` selects a registered dataset, and the default (`DEFAULT_SETTINGS`) is the frozen Hospitality baseline.

Optional fields added to the models in v0.4.0 (all default to "absent", so v0.3.2 loads unchanged):

| Model | New field(s) | Purpose |
|---|---|---|
| `Entity` | `role`: `subject` (default) \| `source`; `public_name`; `aliases` | `source` = regulator/sector publisher; never a recommendation candidate. `public_name` and `aliases` feed the query entity-mention check (whole-token matching; see methodology) |
| `Document` | `source_class`, `source_authority`, `retrieved_at`, `content_sha256`, `published_at`, `valid_from`, `valid_until`, `document_status` | capture provenance and temporal state; mandatory subset when `require_document_provenance` |
| `EvidenceAnnotation` | `annotation_basis`; scope values `product`, `sector`; polarity value `conditional` | annotation provenance; financial vocabulary (see methodology) |

Two manifest switches protect closed methodological decisions, with defaults that preserve v0.3.2: `relevance_semantics` (`legacy_v0_3` default | `strict_topical`: `relevance = none` only for `noise`) and `entity_level_relevance` (`stored` default | `derived`: no stored `RelevanceLabel`s). The query entity-bias rule now matches whole tokens over `name`, `public_name` and `aliases`.

New manifest-conditional validation rules (silent for v0.3.2): `relevance_label_for_source_entity`, `source_class_entity_role`, `document_provenance_required`, `relevance_polarity_conflation`, `stored_relevance_label_in_derived_dataset`, `subject_attribution` (active when the manifest declares `entity_level_relevance = derived`); `invalid_scope_polarity_combination` now also rejects `typical` + `product`. `EvidenceAnnotation` gained the optional `subject_entity_id` (v0.4.0; absent from every frozen v0.3.2 record): omitted means the document owner, but only when the owner is a subject and the scope is property/product/brand; required for those scopes when the owner is a source; forbidden for sector/format/locality. The derivation of chunk grade, document relevance and entity support (`g`, `D`, `S`, `absent_stated`) lives in `src/data/derivation.py` (`DerivedRelevance`); it is read-only, reads no file and is not used by the Hospitality v0.3.2 pipeline. Per-subject rules (minimum entities, documents per entity, distributed evidence) count `role=subject` entities only.

### Financial Services fields (IP-1, specification 24)

All optional, so frozen v0.3.2 loads unchanged; `data.fs_rules` requires them when the manifest is a Financial Services profile (it declares `document_type_rules`).

| Model | New field(s) |
|---|---|
| `Entity` | `segment` (`large_incumbent` \| `other_domestic` \| `digital_challenger`), `parent_group` (null = *no relationship documented*, not independence) |
| `Document` | `document_type` (ten types), `final_url`, `data_as_of`, `source_version`, `access_method`, `extraction_method`, `language`, `representation_kind`, `verification_status` |
| `Chunk` | `char_start`, `char_end` (`content[start:end] == text`) |
| `InformationNeed` | `expected_answer_type`, `need_class` |
| `Query` | `variation_type` |
| `EvidenceAnnotation` | `condition_text` (required for `conditional`, forbidden for `exists`) |
| new `SourceConflict`, `ReviewLogEntry`, `CandidateRecord` | optional layers `source_conflicts/`, `review_log/`, `candidates/` (a missing file means the dataset has none; never read as a number) |
| `DatasetManifest` | `status` also `freeze_candidate`; the fields of specification 24.8 (`document_type_rules`, `required_document_slots`, `acceptance_thresholds` locked, `external_share_limits`, `chunk_limits`, `dimension_criteria`, `pre_registration` gate records, `construction_stage`, ...) |

Rules: `fs_*` rules in `src/data/fs_rules.py` in two tiers (structural always; completeness when the status is `freeze_candidate`/`frozen`). Reports and freeze: `fs_quality.py`, `fs_freeze.py`. Build log: `docs/financial_services/IP1_BUILD_STATUS.md`.

## Dataset validation checklist

Implemented in [`src/data/validation.py`](../src/data/validation.py). The dataset now has to satisfy two layers of rules: the original Phase 1 structural/semantic checklist, and the [Dataset Acceptance Criteria](methodology.md) brief's much stricter experimental-integrity requirements. Every rule in the code carries the acceptance-criteria section number it implements (`§N`) as a comment.

**Structural** (unique IDs, valid references, naming convention, URL structure) — unchanged in spirit from Phase 1's first draft, extended to cover `RelevanceLabel`.

**Semantic:**
- Every Information Need has ≥3 dimensions, ≥3 queries (acceptance criteria §1/§6/§8 raised these from the original Phase 1 draft's ≥1/≥2)
- Every Entity has ≥5 documents, covering ≥5 *distinct* themes (§4, and D1's "must not simply repeat the same information")
- Every Entity has ≥1 document tagged with a tangential/low-relevance theme (§13, "negative evidence")
- No query names an entity by its canonical name (§8, Q3)
- Same-need queries are flagged if their lexical token overlap is high (§8, Q2 — a **heuristic proxy**, see `docs/methodology.md`)

**Experimental integrity** (via `RelevanceLabel`):
- Every document has ≥3 chunks (§1/§14)
- ≥50% of entities have no single document holding more than half of that entity's chunks (§12, distributed evidence — a **structural proxy**, see `docs/methodology.md`)
- Every Information Need has ≥5 entities with any relevance, ≥3 with "meaningful" (score ≥2) relevance, ≥2 with "partial" (score =1) relevance (§17)
- Every Information Need has ≥2 entities with meaningful relevance, so no single entity is an obvious, uncontested winner (§18, non-trivial recommendation)

**Evidence-layer integrity** (via `EvidenceAnnotation`, added in the Ground Truth Methodology Update):
- Every annotation's `chunk_id` and `information_need_id` reference real records
- Every annotation's `dimension` is a member of the *observable* set for its need (`DIMENSIONS_BY_NEED`) — abstract-outcome dimensions can never be targeted directly
- Every annotation's `evidence_text` is traceable to (a substring of) its chunk's text
- `evidence_polarity: "typical"` never pairs with `evidence_scope: "property"` (v0.3.1)
- IDs are unique and follow the `EVID_###` convention

(`evidence_type`, `evidence_scope`, `evidence_polarity`, `evidence_strength`, and `relevance` are each constrained to a fixed set of values directly by the Pydantic model — see `data/models.py` — so `validate_dataset` does not re-check enum membership, consistent with the "models check one record, validation checks the dataset" split described above.)

### Evidence Coverage classification (Ground Truth Freeze Review)

`classify_evidence_coverage(dataset)` in [`src/data/validation.py`](../src/data/validation.py) classifies every (`InformationNeed`, observable dimension) pair from `DIMENSIONS_BY_NEED` into exactly one of three states, purely for reporting — it does **not** feed into `validate_dataset()`'s pass/fail issue list, because `not_covered` is an accepted, documented property of this experimental corpus, not a defect:

- **`covered`** — at least one `EvidenceAnnotation` with `evidence_type="evidence"` and `evidence_strength` in `{high, medium}`: a clear, observable, evidence-grade statement exists for this dimension.
- **`partially_covered`** — not covered, but at least one `evidence_type="evidence"` (any strength) or `evidence_type="inference"` annotation exists: some related signal is present, but it is incomplete, indirect, or too weak to call evidence-grade.
- **`not_covered`** — no `evidence`- or `inference`-type annotation exists for this pair at all.

**`not_covered` does not mean "the hotel doesn't have that characteristic."** It means the experimental corpus, as currently built, lacks sufficient evidence-grade support for that dimension. See `docs/methodology.md`, "Corpus absence is not real-world absence." Gaps are preserved deliberately — the Ground Truth Freeze Review explicitly forbids adding documents, chunks, or annotations just to turn a `not_covered` or `partially_covered` result into `covered`.

"No required fields are empty" (§21, structural integrity) is enforced by `min_length=1` constraints directly on the Pydantic models, not by `validation.py` — a record with an empty required field never successfully becomes part of a `Dataset` in the first place. This is a deliberate division of labor: **models answer "is this one record well-formed?"; `validation.py` answers "is the dataset as a whole coherent, balanced, and non-trivial?"**

`src/data/report.py` turns the same data into the human-readable statistics report the acceptance criteria (§22) ask for — counts, per-record-type min/mean/max, per-need coverage breakdowns, and source-type distribution.
