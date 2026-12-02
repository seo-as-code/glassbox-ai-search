"""A SYNTHETIC Financial Services world for tests (invented text, invented URLs, no real bank content).

``build_world`` assembles an in-memory ``Dataset`` that satisfies the Financial Services rules: the
real design records (entities, needs, queries and manifest of ``data.fs_seed``) plus invented
documents, chunks, annotations and capture attempts generated deterministically. Tests mutate copies
of it to prove that each rule fires. **Nothing here is, or imitates, a captured document**: every text
is a placeholder such as "Cuenta Alfa: ..." and every URL is ``https://example.invalid/...``.
"""
from __future__ import annotations

import copy
import hashlib
from datetime import date

from data import fs_seed
from data.loader import Dataset
from data.manifest import DatasetManifest
from data.models import (
    CandidateRecord,
    CaptureAttempt,
    Chunk,
    Document,
    Entity,
    EvidenceAnnotation,
    InformationNeed,
    Query,
    ReviewLogEntry,
)

AS_OF = date(2026, 11, 20)
RETRIEVED = date(2026, 11, 10)
GATE_HASH = "a" * 64

#: Placeholder bodies per document type: two condition-complete paragraphs each (so >= 2 chunks).
_BODY = {
    "product_page": (
        "Cuenta Alfa\nSin comisión de mantenimiento si domicilias una nómina de al menos 700 euros. En otro caso, 5 euros al mes.",
        "Cuenta Alfa\nIncluye tarjeta de débito y operaciones por app y web.",
    ),
    "fee_schedule": (
        "Tarifas Cuenta Alfa\nComisión de administración: 0 euros si se cumple la condición de domiciliación; en otro caso 3 euros al trimestre.",
        "Tarifas Cuenta Alfa\nTransferencias en euros: sin coste en canales digitales.",
    ),
    "eligibility_requirements": (
        "Requisitos de la hipoteca\nFinanciación de hasta el 80 por ciento del valor de tasación. Para financiar más se requiere garantía adicional.",
        "Requisitos de la hipoteca\nDocumentación: DNI, últimas nóminas y declaración de la renta.",
    ),
    "help_faq": (
        "¿Cómo abro una cuenta?\nPuedes abrirla en la app con tu DNI y una verificación por vídeo.",
        "¿Quién puede abrir una cuenta?\nPersonas mayores de edad residentes en España.",
    ),
    "corporate_information": (
        "Sobre la empresa\nInformación corporativa y de sostenibilidad del grupo.",
        "Relación con inversores\nCalendario financiero y resultados trimestrales.",
    ),
    "regulatory_text": (
        "Artículo 1\nLas entidades informarán de las comisiones de las cuentas de pago.",
        "Artículo 2\nLa información será clara y comprensible para el consumidor.",
    ),
    "consumer_guidance": (
        "Guía del cliente bancario\nAntes de contratar una hipoteca, la entidad debe entregar información precontractual.",
        "Guía del cliente bancario\nPara abrir una cuenta se debe acreditar la identidad del titular.",
    ),
    "comparison_page": (
        "Comparativa de cuentas\nCuenta Alfa: sin comisión con nómina domiciliada. Cuenta Beta: comisión de 4 euros al mes.",
        "Comparativa de cuentas\nCuenta Alfa: tarjeta de débito incluida. Cuenta Beta: tarjeta con coste.",
    ),
    "editorial_article": (
        "Cuentas para autónomos\nAlgunas entidades ofrecen cuentas específicas para autónomos con condiciones propias.",
        "Cuentas para autónomos\nLa cuota puede bonificarse si se cumplen determinados requisitos de facturación.",
    ),
}

_EXTERNAL_PUBLISHERS = [
    ("SRC_003", "Comparador Uno", "comparator"),
    ("SRC_004", "Diario Dos", "press"),
    ("SRC_005", "Revista Tres", "specialist_publication"),
    ("SRC_006", "Comparador Cuatro", "comparator"),
]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _doc(doc_id: str, owner: str, doc_type: str, klass: str, authority: str, slot_url: str, tag: str) -> Document:
    first, second = _BODY[doc_type]
    content = f"{first}\n\n{second}"
    return Document(
        id=doc_id,
        entity_id=owner,
        source={"OFFICIAL": "official_website", "REGULATORY_PUBLIC": "other_public_source", "EXTERNAL": "editorial"}[klass],
        title=f"{tag} {doc_type}",
        content=content,
        url=slot_url,
        source_class=klass,
        source_authority=authority,
        retrieved_at=RETRIEVED,
        content_sha256=_sha(content + doc_id),
        document_status="current",
        document_type=doc_type,
        access_method="manual_copy",
        language="es",
        representation_kind="excerpt",
        verification_status="verified_against_raw",
    )


def _chunks_of(doc: Document, next_chunk: int) -> list[Chunk]:
    first, second = _BODY[doc.document_type]
    start2 = len(first) + 2
    out = []
    for i, (text, start) in enumerate(((first, 0), (second, start2))):
        out.append(
            Chunk(
                id=f"CHUNK_{next_chunk + i:03d}",
                document_id=doc.id,
                entity_id=doc.entity_id,
                text=text,
                char_start=start,
                char_end=start + len(text),
                metadata={"position": i + 1},
            )
        )
    return out


def build_world(
    n_subjects: int = 3, *, stage: str = "pilot", status: str = "draft", with_externals: bool = True, lint_reviewed: bool = True
) -> Dataset:
    """A valid synthetic FS dataset: ``n_subjects`` subjects with all 6 mandatory slots resolved, 2 documents of each
    sector slot, and (optionally) four external publishers with one document each. Annotations are added for the
    condition-bearing chunks."""
    manifest_data = fs_seed.manifest_record({g: GATE_HASH for g in fs_seed.GATE_DOCUMENTS}, status=status, as_of=AS_OF)
    subjects = [r["id"] for r in fs_seed.entity_records() if r["role"] == "subject"][:n_subjects]
    manifest_data["construction_stage"] = stage
    if stage == "pilot":
        manifest_data["pilot_entity_ids"] = ["WEB_001", "WEB_005", "WEB_008"]
        subjects = ["WEB_001", "WEB_005", "WEB_008"]
    manifest = DatasetManifest.model_validate(manifest_data)
    entities = [Entity.model_validate(r) for r in fs_seed.entity_records()]
    if with_externals:
        for entity_id, name, category in _EXTERNAL_PUBLISHERS:
            entities.append(Entity(id=entity_id, name=name, category=category, location="España", role="source", public_name=name))
    needs = [InformationNeed.model_validate(r) for r in fs_seed.information_need_records()]
    queries = [Query.model_validate(r) for r in fs_seed.query_records()]

    documents: list[Document] = []
    chunks: list[Chunk] = []
    attempts: list[CaptureAttempt] = []
    candidates: list[CandidateRecord] = []
    counters = {"doc": 0, "chunk": 0, "cap": 0, "cand": 0, "ext": 0}

    def add(owner: str, doc_type: str, klass: str, authority: str, slot: str, tag: str) -> Document:
        counters["doc"] += 1
        counters["chunk"] += 1
        url = f"https://example.invalid/{owner.lower()}/{slot}"
        doc = _doc(f"DOC_{counters['doc']:03d}", owner, doc_type, klass, authority, url, tag)
        documents.append(doc)
        new_chunks = _chunks_of(doc, counters["chunk"])
        chunks.extend(new_chunks)
        counters["chunk"] += len(new_chunks) - 1
        counters["cap"] += 1
        attempts.append(CaptureAttempt(id=f"CAP_{counters['cap']:03d}", entity_id=owner, slot=slot, attempted_at=RETRIEVED, outcome="ok", document_id=doc.id, access_method="manual_copy"))
        counters["cand"] += 1
        scope = "subject_slot" if klass == "OFFICIAL" else ("sector_slot" if klass == "REGULATORY_PUBLIC" else "external_page")
        if scope == "external_page":
            counters["ext"] += 1
            candidates.append(CandidateRecord(id=f"EXT_C{counters['ext']:03d}", scope=scope, entity_id=owner, need_id="IN_102", term="comparativa cuentas corrientes", url=url, date_seen=RETRIEVED, decision="include", reason_code="ok"))
        else:
            candidates.append(CandidateRecord(id=f"CAND_{counters['cand']:03d}", scope=scope, slot=slot, entity_id=owner, url=url, date_seen=RETRIEVED, decision="include", reason_code="ok"))
        return doc

    for entity_id in subjects:
        for slot in manifest.required_document_slots:
            if slot.scope == "subject" and slot.obligation == "mandatory":
                add(entity_id, slot.document_type, "OFFICIAL", "primary_issuer", slot.slot, entity_id)
    for slot_name, doc_type, owner in (("regulatory_text", "regulatory_text", "SRC_002"), ("consumer_guidance", "consumer_guidance", "SRC_001")):
        for i in range(2):
            add(owner, doc_type, "REGULATORY_PUBLIC", "primary_regulator", slot_name, f"{slot_name}{i}")
            documents[-1] = documents[-1].model_copy(update={"url": f"https://example.invalid/{owner.lower()}/{slot_name}/{i}"})
            candidates[-1] = candidates[-1].model_copy(update={"url": documents[-1].url})
    if with_externals:
        for (owner, _name, _cat), (slot, doc_type) in zip(_EXTERNAL_PUBLISHERS, [("comparison", "comparison_page"), ("editorial", "editorial_article"), ("editorial", "editorial_article"), ("comparison", "comparison_page")]):
            add(owner, doc_type, "EXTERNAL", "secondary_editorial", slot, owner)

    # annotations: the first chunk of every product_page / fee_schedule document is a conditional fee statement
    annotations: list[EvidenceAnnotation] = []
    doc_by_id = {d.id: d for d in documents}
    for chunk in chunks:
        doc = doc_by_id[chunk.document_id]
        if doc.document_type in {"product_page", "fee_schedule"} and chunk.metadata["position"] == 1 and doc.source_class == "OFFICIAL":
            condition = "si domicilias una nómina de al menos 700 euros" if doc.document_type == "product_page" else "si se cumple la condición de domiciliación"
            if condition in chunk.text:
                annotations.append(
                    EvidenceAnnotation(
                        id=f"EVID_{len(annotations) + 1:03d}",
                        chunk_id=chunk.id,
                        information_need_id="IN_101",
                        dimension="fee_waiver_conditions",
                        evidence_type="evidence",
                        evidence_scope="product",
                        evidence_polarity="conditional",
                        evidence_strength="high",
                        relevance="high",
                        evidence_text=chunk.text,
                        condition_text=condition,
                        rationale="invented: the chunk states the waiver and its condition",
                        product_label="Cuenta Alfa",
                        annotation_basis="llm_drafted",
                    )
                )
    ds = Dataset(
        manifest=manifest,
        entities=entities,
        documents=documents,
        chunks=chunks,
        information_needs=needs,
        queries=queries,
        relevance_labels=[],
        evidence_annotations=annotations,
        capture_attempts=attempts,
        candidates=candidates,
        review_log=[review("REV_001", "lint_review", "chunks", [c.id for c in chunks])] if lint_reviewed else [],
        source_conflicts=[],
    )
    return ds


def clone(dataset: Dataset) -> Dataset:
    """A deep copy that tests can mutate."""
    return copy.deepcopy(dataset)


def review(entry_id: str, kind: str, layer: str, ids: list[str], outcome: str = "confirmed") -> ReviewLogEntry:
    return ReviewLogEntry(id=entry_id, kind=kind, layer=layer, record_ids=ids, reviewer="reviewer-1", reviewed_at=RETRIEVED, outcome=outcome)
