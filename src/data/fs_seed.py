"""Design records of ``financial_services_es_retail_banking@0.4.0`` (IP-1, step 1).

What this module holds is **specification text turned into records, and nothing captured**: the ten
closed subject entities and the two principal source entities (specification 4.2, 4.3), the five
Information Needs (6.2), the fifteen approved queries (7.2, D-3), the slot matrix (Gate A, transcribed
from ``SLOT_MATRIX_v0.4.0.md``), the type <-> class <-> authority <-> need matrix (9) and the locked
thresholds (27). It creates **no document, no chunk, no annotation, no capture attempt** and reads no
web page. The external publishers (``SRC_003`` ...) are *not* here: they result from the external search
protocol after Gate B is approved.

Provenance (17): everything below was drafted by Claude Code from the specification. The *texts* of the
queries and the closed entity list are owner decisions (D-3, [C]); ``public_name``, ``aliases``, the
``context`` and ``constraints`` strings and the ``dimension_criteria`` are drafting that the owner has not
reviewed, so every layer is declared ``llm_drafted`` and no review is claimed. ``parent_group`` is ``null``
for every subject: group membership is stated only by a captured corporate document (5.3), and ``null``
is not a statement of independence.

The gates are transcribed with ``approved_by = null``: **no gate is approved by this module or by any code**
(specification 27.3). ``hash_gate_documents`` records the SHA-256 of the exact text of each gate document so
that a later approval is an approval of *that* text.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path

from data.derivation import GRADE_RULE_VERSION
from data.fs_thresholds import LOCKED_ACCEPTANCE_THRESHOLDS, THRESHOLDS_LOCK_ID

DATASET_ID = "financial_services_es_retail_banking"
VERSION = "0.4.0"
LOCATION = "España"

#: Gate documents of the specification (27.3), relative to the repository root.
GATE_DOCUMENTS = {
    "slot_matrix": "docs/financial_services/SLOT_MATRIX_v0.4.0.md",
    "external_protocol": "docs/financial_services/EXTERNAL_SEARCH_PROTOCOL_v0.4.0.md",
    "pilot_protocol": "docs/financial_services/PILOT_PROTOCOL_v0.4.0.md",
    # pre-registered inputs of the pilot (pilot protocol 3, step 1): frozen at the same tag
    "annotation_guidelines": "docs/financial_services/ANNOTATION_GUIDELINES_v0.4.0.md",
    "agreement_protocol": "docs/financial_services/AGREEMENT_PROTOCOL_v0.4.0.md",
}

#: The owner's approval of the pilot (decisions O-1 .. O-3 of the IP-1 pilot authorisation, 2026-10-06). Recorded in the
#: manifest of the real dataset only; the synthetic worlds of the tests carry no approval.
PILOT_TAG = "financial-services-v0.4.0-pre-capture"
PILOT_APPROVAL = {"approved_by": "owner", "approved_on": "2026-10-06", "git_tag": PILOT_TAG}
PILOT_ENTITY_IDS = ["WEB_001", "WEB_005", "WEB_008"]

# ---------------------------------------------------------------------------
# Entities (4.2, 4.3). public_name / aliases are naming variants for the H-3 entity-bias check; they are
# reviewed against captured documents before freeze (24.9.1).
# ---------------------------------------------------------------------------

_SUBJECTS = [
    # id, name, public_name, segment, aliases
    ("WEB_001", "Web A", "Web A", "large_incumbent", ["Web A Group"]),
    ("WEB_002", "Web B", "Web B", "large_incumbent", ["Web B Group"]),
    ("WEB_003", "Web C", "Web C", "large_incumbent", ["Web C Group"]),
    ("WEB_004", "Web D", "Web D", "large_incumbent", ["Web D Group"]),
    ("WEB_005", "Web E", "Web E", "other_domestic", []),
    ("WEB_006", "Web F", "Web F", "other_domestic", []),
    ("WEB_007", "Web G", "Web G", "other_domestic", ["Web G Group"]),
    ("WEB_008", "Web H", "Web H", "digital_challenger", ["Web H Direct"]),
    ("WEB_009", "Web I", "Web I", "digital_challenger", ["Web I Online"]),
    ("WEB_010", "Web J", "Web J", "digital_challenger", ["Web J App"]),
]

_SOURCES = [
    ("SRC_001", "Regulator A", "regulator", "Regulator A", ["REG-A"]),
    ("SRC_002", "Official Gazette A", "public_body", "Official Gazette A", ["GAZ-A"]),
]


def entity_records() -> list[dict]:
    records: list[dict] = []
    for entity_id, name, public_name, segment, aliases in _SUBJECTS:
        records.append(
            {
                "id": entity_id,
                "name": name,
                "category": "bank",
                "location": LOCATION,
                "attributes": [],
                "role": "subject",
                "public_name": public_name,
                "aliases": aliases,
                "segment": segment,
                "parent_group": None,
            }
        )
    for entity_id, name, category, public_name, aliases in _SOURCES:
        records.append(
            {
                "id": entity_id,
                "name": name,
                "category": category,
                "location": LOCATION,
                "attributes": [],
                "role": "source",
                "public_name": public_name,
                "aliases": aliases,
                "segment": None,
                "parent_group": None,
            }
        )
    return records


# ---------------------------------------------------------------------------
# Information Needs (6.2, D-2) and queries (7.2, D-3)
# ---------------------------------------------------------------------------

_NEEDS = [
    {
        "id": "IN_101",
        "name": "Fee-free current accounts",
        "description": "An individual resident in Spain wants a personal current account without maintenance/administration fees and needs to know who offers one and under what conditions.",
        "intent": "commercial",
        "context": "Persona física residente en España que busca una cuenta corriente personal sin comisiones de mantenimiento ni de administración.",
        "constraints": ["individual_customer", "spain", "personal_account"],
        "observable": ["account_maintenance_fee", "fee_waiver_conditions", "other_account_charges"],
        "abstract": ["fee_free_banking"],
        "expected_answer_type": "entity_list_with_conditions",
        "need_class": "standard",
    },
    {
        "id": "IN_102",
        "name": "Current-account comparison",
        "description": "An individual wants to see, side by side, what personal current accounts from different providers include and require, without asking for a recommendation.",
        "intent": "informational",
        "context": "Persona física residente en España que quiere comparar cuentas corrientes personales de distintos proveedores, sin pedir una recomendación.",
        "constraints": ["individual_customer", "spain", "personal_account"],
        "observable": ["account_features", "access_channels", "account_requirements"],
        "abstract": ["account_comparability"],
        "expected_answer_type": "comparison_across_entities",
        "need_class": "standard",
    },
    {
        "id": "IN_103",
        "name": "Mortgage eligibility requirements",
        "description": "A prospective buyer of a home wants to know what a bank requires to grant a residential mortgage.",
        "intent": "informational",
        "context": "Persona física residente en España que quiere comprar una vivienda y financiarla con una hipoteca residencial.",
        "constraints": ["individual_customer", "spain", "residential_mortgage"],
        "observable": [
            "income_employment_requirements",
            "financing_limits",
            "borrower_profile_limits",
            "required_documentation",
        ],
        "abstract": ["mortgage_access"],
        "expected_answer_type": "criteria_list",
        "need_class": "standard",
    },
    {
        "id": "IN_104",
        "name": "Opening a personal account as a new customer",
        "description": "An individual who is not yet a customer wants to know how to open a personal current account. CONTROL / LOW-DISCRIMINATION NEED (6.4).",
        "intent": "informational",
        "context": "Persona adulta residente en España que aún no es cliente y quiere abrir una cuenta corriente personal.",
        "constraints": ["individual_customer", "adult", "new_customer", "spain", "personal_account"],
        "observable": [
            "opening_channel",
            "required_documents_for_opening",
            "identity_verification_method",
            "eligibility_to_open",
        ],
        "abstract": ["onboarding_ease"],
        "expected_answer_type": "procedure_steps",
        "need_class": "control_low_discrimination",
    },
    {
        "id": "IN_105",
        "name": "Banking for the self-employed",
        "description": "A self-employed person wants to know what accounts and services a bank offers specifically for their activity.",
        "intent": "commercial",
        "context": "Trabajador autónomo residente en España que busca cuentas y servicios bancarios pensados para su actividad.",
        "constraints": ["self_employed", "spain"],
        "observable": ["self_employed_account_offer", "self_employed_fee_conditions", "business_services"],
        "abstract": ["self_employed_fit"],
        "expected_answer_type": "segment_offer",
        "need_class": "standard",
    },
]

#: The fifteen approved texts, verbatim (specification 7.2, D-3).
_QUERIES = [
    ("Q_101", "IN_101", "formal_question", "¿Qué bancos ofrecen cuentas corrientes sin comisiones de mantenimiento ni de administración?"),
    ("Q_102", "IN_101", "colloquial_situated", "Estoy harto de pagar comisiones todos los meses por tener la cuenta, ¿dónde puedo abrir una sin que me cobren nada?"),
    ("Q_103", "IN_101", "keyword_telegraphic", "cuenta corriente sin comisiones"),
    ("Q_104", "IN_102", "formal_question", "¿Cómo se comparan las cuentas corrientes de los distintos bancos?"),
    ("Q_105", "IN_102", "colloquial_situated", "Quiero ver qué ofrece cada banco con su cuenta y en qué se diferencian unas de otras antes de decidirme."),
    ("Q_106", "IN_102", "keyword_telegraphic", "comparativa cuentas corrientes bancos"),
    ("Q_107", "IN_103", "formal_question", "¿Qué requisitos exigen los bancos para conceder una hipoteca para comprar una vivienda?"),
    ("Q_108", "IN_103", "colloquial_situated", "Quiero comprarme un piso y pedir una hipoteca, ¿qué me van a pedir los bancos para dármela?"),
    ("Q_109", "IN_103", "keyword_telegraphic", "requisitos hipoteca comprar vivienda"),
    ("Q_110", "IN_104", "formal_question", "¿Cómo se abre una cuenta bancaria como nuevo cliente?"),
    ("Q_111", "IN_104", "colloquial_situated", "Quiero hacerme cliente de un banco y abrir mi primera cuenta, ¿qué tengo que hacer?"),
    ("Q_112", "IN_104", "keyword_telegraphic", "abrir cuenta bancaria nuevo cliente"),
    ("Q_113", "IN_105", "formal_question", "¿Qué servicios y cuentas ofrecen los bancos específicamente para trabajadores autónomos?"),
    ("Q_114", "IN_105", "colloquial_situated", "Soy autónomo y busco un banco que me ofrezca algo pensado para mi actividad, ¿qué opciones hay?"),
    ("Q_115", "IN_105", "keyword_telegraphic", "banca autónomos cuenta servicios"),
]


def information_need_records() -> list[dict]:
    return [
        {
            "id": n["id"],
            "name": n["name"],
            "description": n["description"],
            "intent": n["intent"],
            "context": n["context"],
            "constraints": list(n["constraints"]),
            "dimensions": [*n["observable"], *n["abstract"]],
            "expected_answer_type": n["expected_answer_type"],
            "need_class": n["need_class"],
        }
        for n in _NEEDS
    ]


def query_records() -> list[dict]:
    context = {n["id"]: n["context"] for n in _NEEDS}
    return [
        {
            "id": query_id,
            "information_need_id": need_id,
            "text": text,
            "language": "es",
            "context": context[need_id],
            "variation_type": variation,
        }
        for query_id, need_id, variation, text in _QUERIES
    ]


# ---------------------------------------------------------------------------
# Manifest content
# ---------------------------------------------------------------------------

#: Criteria text per observable dimension (24.8 ``dimension_criteria``): what a chunk must state for an annotation
#: of that dimension. Drafted from 6.2 and 12; part of the annotation guidelines (19.3), ``llm_drafted``.
DIMENSION_CRITERIA = {
    "IN_101/account_maintenance_fee": "The text states whether the account charges a maintenance or administration fee and, if it does, how much and how often.",
    "IN_101/fee_waiver_conditions": "The text states the conditions under which a maintenance or administration fee is waived or reduced (payroll domiciliation, minimum balance, age, activity, time limit) together with the amounts or thresholds.",
    "IN_101/other_account_charges": "The text states other charges of the current account (cards, transfers, withdrawals, overdraft, foreign currency) with the amount or the rule.",
    "IN_102/account_features": "The text states what the current account includes (cards, transfers, bizum, savings features, insurances, remuneration) as a product feature.",
    "IN_102/access_channels": "The text states the channels through which the account is managed (app, web, branches, ATMs, phone) and any restriction.",
    "IN_102/account_requirements": "The text states what the customer must meet or provide to hold the account (age, residence, income, payroll, minimum balance, documents).",
    "IN_103/income_employment_requirements": "The text states income, employment type, contract stability or seniority requirements to grant a residential mortgage.",
    "IN_103/financing_limits": "The text states limits of the financing (maximum percentage of the appraisal or purchase price, maximum term, minimum down payment, rate type limits).",
    "IN_103/borrower_profile_limits": "The text states limits on the borrower profile (age at maturity, residence, nationality, co-borrowers, debt ratio).",
    "IN_103/required_documentation": "The text lists the documentation the lender may request to assess a residential mortgage application.",
    "IN_104/opening_channel": "The text states through which channel a new customer can open the account (online, app, branch, phone) and any restriction.",
    "IN_104/required_documents_for_opening": "The text states the documents or data a new customer must provide to open the account.",
    "IN_104/identity_verification_method": "The text states how the identity of a new customer is verified (video identification, branch, electronic ID, transfer).",
    "IN_104/eligibility_to_open": "The text states who can open the account (age, residence, nationality, existing customer status) and who cannot.",
    "IN_105/self_employed_account_offer": "The text states an account or product offered specifically to self-employed customers and what it includes.",
    "IN_105/self_employed_fee_conditions": "The text states the fees of the self-employed offer and the conditions under which they are waived or reduced.",
    "IN_105/business_services": "The text states services offered to the self-employed for their activity (POS, invoicing, financing, insurance, tax tools).",
}


def _document_type_rules() -> dict:
    official = {"source_class": "OFFICIAL", "source_authorities": ["primary_issuer"]}
    regulatory = {"source_class": "REGULATORY_PUBLIC", "source_authorities": ["primary_regulator"]}
    external = {"source_class": "EXTERNAL", "source_authorities": ["secondary_editorial", "commercial_aggregator"]}
    return {
        "product_page": {**official, "needs": ["IN_101", "IN_102", "IN_105"]},
        "fee_schedule": {**official, "needs": ["IN_101"]},
        "conditions_document": {**official, "needs": ["IN_101", "IN_103"]},
        "eligibility_requirements": {**official, "needs": ["IN_103"]},
        "help_faq": {**official, "needs": ["IN_104", "IN_101", "IN_103", "IN_105"]},
        "corporate_information": {**official, "needs": []},
        "regulatory_text": {**regulatory, "needs": ["IN_103"]},
        "consumer_guidance": {**regulatory, "needs": ["IN_103", "IN_104"]},
        "comparison_page": {**external, "needs": ["IN_102", "IN_101"]},
        "editorial_article": {**external, "needs": ["IN_101", "IN_102", "IN_105"]},
    }


#: The pre-registered slots (Gate A, ``SLOT_MATRIX_v0.4.0.md`` sections 2-4), transcribed and not approved.
REQUIRED_DOCUMENT_SLOTS = [
    {"slot": "product_account", "scope": "subject", "document_type": "product_page", "obligation": "mandatory", "min_documents": 1},
    {"slot": "fees", "scope": "subject", "document_type": "fee_schedule", "obligation": "mandatory", "min_documents": 1},
    {"slot": "mortgage_requirements", "scope": "subject", "document_type": "eligibility_requirements", "obligation": "mandatory", "min_documents": 1},
    {"slot": "opening_help", "scope": "subject", "document_type": "help_faq", "obligation": "mandatory", "min_documents": 1},
    {"slot": "self_employed_product", "scope": "subject", "document_type": "product_page", "obligation": "mandatory", "min_documents": 1},
    {"slot": "corporate", "scope": "subject", "document_type": "corporate_information", "obligation": "mandatory", "min_documents": 1},
    {"slot": "general_conditions", "scope": "subject", "document_type": "conditions_document", "obligation": "optional", "min_documents": 1},
    {"slot": "regulatory_text", "scope": "sector", "document_type": "regulatory_text", "obligation": "mandatory", "min_documents": 2},
    {"slot": "consumer_guidance", "scope": "sector", "document_type": "consumer_guidance", "obligation": "mandatory", "min_documents": 2},
    {"slot": "comparison", "scope": "external", "document_type": "comparison_page", "obligation": "optional", "min_documents": 1},
    {"slot": "editorial", "scope": "external", "document_type": "editorial_article", "obligation": "optional", "min_documents": 1},
]


def hash_gate_documents(repo_root: Path) -> dict[str, str]:
    """SHA-256 of the exact bytes of each gate document (27.3)."""
    return {
        gate: hashlib.sha256((repo_root / relative).read_bytes()).hexdigest() for gate, relative in GATE_DOCUMENTS.items()
    }


def manifest_record(
    gate_hashes: dict[str, str],
    *,
    status: str = "draft",
    as_of: date | None = None,
    approval: dict | None = None,
    stage: str | None = None,
) -> dict:
    """The ``dataset.json`` content (specification 24.8). ``status`` starts ``draft``; a gate carries an approval only if the
    caller passes one (``PILOT_APPROVAL`` for the real dataset): no code approves a gate by itself."""
    approval = approval or {"approved_by": None, "approved_on": None, "git_tag": None}
    dimensions_by_need = {n["id"]: list(n["observable"]) for n in _NEEDS}
    return {
        "dataset_id": DATASET_ID,
        "version": VERSION,
        "domain": "financial_services",
        "description": (
            "Financial Services / Retail Banking - Spain. Ground Truth of pipeline B (controlled corpus, evidence, "
            "derived relevance) under FINANCIAL_SERVICES_GROUND_TRUTH_SPECIFICATION_v0.4.0. DRAFT: design records only "
            "(entities, needs, queries, manifest) until the corpus is captured under the pre-registered gates; "
            "nothing here is a retrieval result and nothing is mixed with the frozen Hospitality baseline "
            "hospitality_es_hotels@0.3.2. Authorship of every layer: llm_drafted (not reviewed by the owner)."
        ),
        "status": status,
        "language": "es",
        "as_of": as_of.isoformat() if as_of else None,
        "chunking_policy": "condition_complete",
        "annotation_basis": "llm_drafted",
        "record_provenance": {
            "entities": "llm_drafted",
            "documents": "not_recorded",
            "chunks": "not_recorded",
            "information_needs": "llm_drafted",
            "queries": "llm_drafted",
        },
        "require_document_provenance": True,
        "relevance_semantics": "strict_topical",
        "entity_level_relevance": "derived",
        "validation": {
            "min_entities": 10,
            "min_information_needs": 5,
            "min_queries_per_need": 3,
            "exact_queries_per_need": 3,
            "required_query_language": "es",
            # 27.0.1 replaces the v0.3.2 per-entity document/theme minimums by slots + the experimental Q-Entity
            # representation criterion (>= 4 captured documents of >= 4 types), reported by data.fs_quality.
            "min_documents_per_entity": 0,
            "min_distinct_themes_per_entity": 0,
            "min_chunks_per_document": 2,
            "min_dimensions_per_need": 3,
            "min_entities_with_relevance_per_need": 5,
            "min_meaningful_entities_per_need": 3,
            "min_partial_entities_per_need": 2,
            "max_single_document_chunk_share": 0.5,
            # Q-Dominance (27.2) is experimental and defined on relevant sets and attributable chunks; reported, not gating.
            "min_entities_with_distributed_evidence_share": 0.0,
            "max_query_token_jaccard_within_need": 0.6,
        },
        "tangential_themes": [],
        "dimensions_by_need": dimensions_by_need,
        "raw_source_archive": {"required_to_load": False, "location_in_config": True},
        "max_excerpt_words": int(LOCKED_ACCEPTANCE_THRESHOLDS["max_excerpt_words"]),
        "external_share_limits": {
            "max_documents": LOCKED_ACCEPTANCE_THRESHOLDS["external_max_document_share"],
            "max_chunks": LOCKED_ACCEPTANCE_THRESHOLDS["external_max_chunk_share"],
            "max_per_publisher": int(LOCKED_ACCEPTANCE_THRESHOLDS["external_max_documents_per_publisher"]),
        },
        "judgment_protocol": "exhaustive_per_need",
        "grade_rule_version": GRADE_RULE_VERSION,
        "capture_window_days": int(LOCKED_ACCEPTANCE_THRESHOLDS["capture_window_days"]),
        "chunk_limits": {
            "max_words": int(LOCKED_ACCEPTANCE_THRESHOLDS["max_chunk_words"]),
            "target_words": int(LOCKED_ACCEPTANCE_THRESHOLDS["target_chunk_words_max"]),
        },
        "document_type_rules": _document_type_rules(),
        "required_document_slots": REQUIRED_DOCUMENT_SLOTS,
        "negative_document_types": ["corporate_information"],
        "dimension_criteria": DIMENSION_CRITERIA,
        "acceptance_thresholds": dict(LOCKED_ACCEPTANCE_THRESHOLDS),
        "acceptance_thresholds_lock": THRESHOLDS_LOCK_ID,
        "closed_subject_entities": [s[0] for s in _SUBJECTS],
        "construction_stage": stage,
        "pilot_entity_ids": list(PILOT_ENTITY_IDS) if stage == "pilot" else [],
        "chunk_count_exceptions": [],
        "pre_registration": {
            gate: {
                "document": GATE_DOCUMENTS[gate],
                "sha256": gate_hashes[gate],
                **approval,
            }
            for gate in GATE_DOCUMENTS
        },
    }


def _jsonl(records: list[dict]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=False) + "\n" for r in records)


def write_design_records(dataset_dir: Path, repo_root: Path) -> list[Path]:
    """Write the manifest and the three design layers into ``dataset_dir``.

    Refuses to run if the dataset already has documents, chunks, annotations or capture attempts, or a
    status other than ``draft``: design records are written once, before capture, and a corpus is never
    regenerated under them. Deterministic (the same inputs give byte-identical files)."""
    existing = dataset_dir / "dataset.json"
    if existing.exists():
        current = json.loads(existing.read_text(encoding="utf-8"))
        if current.get("status") != "draft":
            raise RuntimeError(f"{existing}: status is {current.get('status')!r}; design records are written only for a draft.")
    for layer in ("documents", "chunks", "evidence_annotations", "capture_attempts"):
        for path in (dataset_dir / layer).glob("*.jsonl") if (dataset_dir / layer).exists() else []:
            if path.stat().st_size > 0:
                raise RuntimeError(f"{path} already holds records; the design records are not regenerated over a corpus.")
    dataset_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    # The corpus layers exist and are empty: a draft with no captured material (never read as "nothing exists in the world").
    for relative in (
        "documents/documents.jsonl",
        "chunks/chunks.jsonl",
        "evidence_annotations/evidence_annotations.jsonl",
    ):
        path = dataset_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("", encoding="utf-8", newline="\n")
            written.append(path)
    for relative, text in (
        ("dataset.json", json.dumps(manifest_record(hash_gate_documents(repo_root), approval=PILOT_APPROVAL, stage="pilot"), ensure_ascii=False, indent=2) + "\n"),
        ("entities/entities.jsonl", _jsonl(entity_records())),
        ("information_needs/information_needs.jsonl", _jsonl(information_need_records())),
        ("queries/queries.jsonl", _jsonl(query_records())),
    ):
        path = dataset_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
