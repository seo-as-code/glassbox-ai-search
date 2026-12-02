"""Synthetic builders for the Controlled Retrieval tests.

Everything is built in memory from abstract identifiers (E1, E2: subject entities; P, R: sources; N1: a need). No
file of any real dataset is read and no retrieval is run on Hospitality or Financial Services: these are verification
fixtures (specification 19.1), not data.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence

from data.derivation import DerivedRelevance
from data.loader import Dataset
from data.models import CaptureAttempt, Chunk, Document, Entity, EvidenceAnnotation, InformationNeed, Query
from retrieval.model_selection import M5Evidence, M7Attestation, RAM_TARGET_BYTES, VERIFIED_CANDIDATES
from retrieval.ranking import Ranking

N1 = "N1"
DH = "0" * 64  # dummy dataset hash (64 lowercase hex characters)


def entity(id_: str, role: str = "subject", name: str | None = None) -> Entity:
    return Entity(id=id_, name=name or id_, category="x", location="x", role=role)


def doc(id_: str, owner: str, status: str | None = "current", source_class: str | None = None) -> Document:
    return Document(
        id=id_, entity_id=owner, source="other_public_source", title="t", content="c",
        document_status=status, source_class=source_class,
    )


def chunk(id_: str, document: Document, text: str = "t") -> Chunk:
    return Chunk(id=id_, document_id=document.id, entity_id=document.entity_id, text=text)


def ann(id_: str, chunk_id: str, **overrides) -> EvidenceAnnotation:
    fields = dict(
        id=id_, chunk_id=chunk_id, information_need_id=N1, dimension="d", evidence_type="evidence",
        evidence_scope="property", evidence_polarity="exists", evidence_strength="high", relevance="high",
        evidence_text="t", rationale="r",
    )
    fields.update(overrides)
    return EvidenceAnnotation(**fields)


def need(id_: str = N1) -> InformationNeed:
    return InformationNeed(
        id=id_, name="n", description="d", intent="commercial", context="c", dimensions=["d"]
    )


def query(id_: str, text: str, need_id: str = N1, context: str = "c") -> Query:
    return Query(id=id_, information_need_id=need_id, text=text, language="es", context=context)


def capture(id_: str, entity_id: str, slot: str, outcome: str = "ok", document_id: str | None = None) -> CaptureAttempt:
    return CaptureAttempt(
        id=id_, entity_id=entity_id, slot=slot, attempted_at="2026-11-04", outcome=outcome, document_id=document_id
    )


def dataset(
    entities: Sequence[Entity],
    documents: Sequence[Document],
    chunks: Sequence[Chunk],
    annotations: Sequence[EvidenceAnnotation] = (),
    queries: Sequence[Query] = (),
    needs: Sequence[InformationNeed] = (),
    captures: Iterable[CaptureAttempt] = (),
) -> Dataset:
    return Dataset(
        entities=list(entities), documents=list(documents), chunks=list(chunks), information_needs=list(needs),
        queries=list(queries), relevance_labels=[], evidence_annotations=list(annotations),
        capture_attempts=list(captures),
    )


def ranking_of(order: Sequence[str], retriever_id: str = "T") -> Ranking:
    """A ranking with strictly decreasing dummy scores: ``order[0]`` is rank 1."""
    return Ranking(retriever_id, tuple(order), {cid: float(len(order) - i) for i, cid in enumerate(order)})


def world(annotations: Sequence[EvidenceAnnotation], extra_chunks: int = 0):
    """E1, E2, E3 subjects (E3 owns no document); P (comparator) and R (regulator) sources.

    Chunks: ``cE1`` (E1 page, OFFICIAL), ``cE1b`` (second page of E1), ``cE2`` (E2 page), ``cP`` (comparator page,
    EXTERNAL), ``cOLD`` (superseded page of E1), ``cR`` (regulator page, REGULATORY_PUBLIC), plus ``extra_chunks``
    unannotated filler chunks ``f1..`` owned by E2. Returns ``(dataset, DerivedRelevance)``."""
    entities = [entity("E1"), entity("E2"), entity("E3"), entity("P", "source"), entity("R", "source")]
    d_e1 = doc("dE1", "E1", source_class="OFFICIAL")
    d_e1b = doc("dE1b", "E1", source_class="OFFICIAL")
    d_e2 = doc("dE2", "E2", source_class="OFFICIAL")
    d_p = doc("dP", "P", source_class="EXTERNAL")
    d_old = doc("dOLD", "E1", "superseded", source_class="OFFICIAL")
    d_r = doc("dR", "R", source_class="REGULATORY_PUBLIC")
    docs = [d_e1, d_e1b, d_e2, d_p, d_old, d_r]
    chunks = [
        chunk("cE1", d_e1), chunk("cE1b", d_e1b), chunk("cE2", d_e2), chunk("cP", d_p), chunk("cOLD", d_old),
        chunk("cR", d_r),
    ] + [chunk(f"f{i}", d_e2) for i in range(1, extra_chunks + 1)]
    ds = dataset(entities, docs, chunks, annotations, needs=[need()])
    return ds, DerivedRelevance(ds)


#: An explicit M7 attestation for verification fixtures (synthetic: it attests nothing about any real dataset).
M7 = M7Attestation("tests (synthetic fixture)", "2026-10-06", ("synthetic-fixture",), True)


def m5_ok(repo_id: str = "intfloat/multilingual-e5-base", **overrides) -> M5Evidence:
    """Synthetic M5 evidence (never a real measurement)."""
    fields = dict(repo_id=repo_id, completed=True, peak_rss_bytes=2_000_000_000, threads=4, dtype="float32", batch_size=1,
                  cpu_only=True, chunks_encoded=181)
    fields.update(overrides)
    return M5Evidence(**fields)
