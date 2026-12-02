"""A complete, self-contained SYNTHETIC pipeline (audit item 20):

    Information Need -> Query -> synthetic corpus -> Ground Truth -> LEX-1 -> synthetic dense vectors -> HYB-1 -> ranking
    -> metrics -> Evidence Recall -> Run Record

Nothing here is Financial Services, Hospitality, an Answer Engine, the web or a real model: the corpus, the annotations and the
"dense" vectors are invented (the stand-in encoder is a SHA-256 of the string). The module has no import of pytest so it can be run in a
separate process (``python -c "from tests.synthetic_pipeline import digest; print(digest())"``) to prove that the result does not
depend on ``PYTHONHASHSEED``.
"""
from __future__ import annotations

import hashlib
import json

from data.derivation import DerivedRelevance
from data.loader import Dataset
from data.manifest import DatasetManifest, ValidationProfile
from data.models import Chunk, Document, Entity, EvidenceAnnotation, InformationNeed, Query
from retrieval import dense, harness
from retrieval.corpus import corpus_texts
from retrieval.model_selection import VERIFIED_CANDIDATES
from retrieval.runrecord import (
    RunRecord, compare_runs, configuration_hash, input_entry, instrument_section, lex1_manifest, hyb1_manifest,
    den1_manifest, output_entry,
)

DATASET_HASH = hashlib.sha256(b"synthetic dataset").hexdigest()
NEED = "IN_001"
TEXTS = {
    "CHUNK_001": "La cuenta nómina no cobra comisión de mantenimiento si domicilias una nómina de al menos 1.000 euros",
    "CHUNK_002": "La cuenta online no tiene comisiones de mantenimiento ni de administración",
    "CHUNK_003": "El banco no ofrece hipotecas a tipo variable",
    "CHUNK_004": "La cuenta nómina no cobra comisión de mantenimiento",
    "CHUNK_005": "Cuenta sin comisión para clientes que abran la cuenta por internet",
    "CHUNK_006": "No ofrecemos cuentas sin comisión de mantenimiento",
    "CHUNK_007": "Consulte nuestras tarifas en sucursal",
    "CHUNK_008": "En el comparador, Banco Alfa y Banco Beta ofrecen cuentas sin comisión",
    "CHUNK_009": "La normativa exige informar de las comisiones antes de contratar",
    **{f"CHUNK_{i:03d}": text for i, text in zip(range(10, 25), [
        "Banco Gamma es una entidad con sede en Madrid", "La tarjeta de crédito tiene una cuota anual de 20 euros",
        "Nuestra historia comenzó hace cien años", "Abrir una hipoteca requiere tasación previa del inmueble",
        "El plan de pensiones permite aportaciones periódicas", "Atención al cliente de lunes a viernes",
        "Los depósitos a plazo fijo garantizan el capital", "Consulta tu saldo desde la aplicación móvil",
        "El seguro de hogar cubre incendio y robo", "Transferencias inmediatas entre cuentas del mismo banco",
        "Financiación para la compra de un coche nuevo", "Cajeros automáticos disponibles las 24 horas",
        "Programa de puntos para clientes habituales", "Información sobre protección de datos personales",
        "Cómo cambiar el límite de la tarjeta de débito"])},
}
CHUNK_DOC = {
    **{c: "DOC_001" for c in ("CHUNK_001", "CHUNK_002", "CHUNK_003")}, "CHUNK_004": "DOC_002",
    "CHUNK_005": "DOC_003", "CHUNK_006": "DOC_003", "CHUNK_007": "DOC_004", "CHUNK_008": "DOC_005", "CHUNK_009": "DOC_006",
    **{f"CHUNK_{i:03d}": "DOC_004" for i in range(10, 25)},
}
DOCS = {  # id -> (owner, source_class, status)
    "DOC_001": ("WEB_001", "OFFICIAL", "current"), "DOC_002": ("WEB_001", "OFFICIAL", "superseded"),
    "DOC_003": ("WEB_002", "OFFICIAL", "current"), "DOC_004": ("WEB_003", "OFFICIAL", "current"),
    "DOC_005": ("SRC_001", "EXTERNAL", "current"), "DOC_006": ("SRC_002", "REGULATORY_PUBLIC", "current"),
}


def _ann(n: int, chunk: str, dimension: str, **fields) -> EvidenceAnnotation:
    base = dict(id=f"EVID_{n:03d}", chunk_id=chunk, information_need_id=NEED, dimension=dimension, evidence_type="evidence",
                evidence_scope="property", evidence_polarity="exists", evidence_strength="high", relevance="high",
                evidence_text=TEXTS[chunk], rationale="synthetic")
    base.update(fields)
    return EvidenceAnnotation(**base)


def build_dataset() -> Dataset:
    entities = [
        Entity(id="WEB_001", name="Banco Alfa", category="bank", location="Madrid"),
        Entity(id="WEB_002", name="Banco Beta", category="bank", location="Madrid"),
        Entity(id="WEB_003", name="Banco Gamma", category="bank", location="Madrid"),
        Entity(id="SRC_001", name="Comparador Uno", category="comparator", location="Madrid", role="source"),
        Entity(id="SRC_002", name="Regulador", category="regulator", location="Madrid", role="source"),
    ]
    documents = [
        Document(id=d, entity_id=o, source="other_public_source", title=d, content=" ".join(t for c, t in TEXTS.items() if CHUNK_DOC[c] == d),
                 source_class=sc, document_status=st)
        for d, (o, sc, st) in DOCS.items()
    ]
    chunks = [Chunk(id=c, document_id=CHUNK_DOC[c], entity_id=DOCS[CHUNK_DOC[c]][0], text=t) for c, t in TEXTS.items()]
    annotations = [
        _ann(1, "CHUNK_001", "fee", evidence_scope="product", evidence_polarity="conditional", product_label="Cuenta Nómina"),
        _ann(2, "CHUNK_002", "fee", evidence_scope="product", product_label="Cuenta Online"),
        _ann(3, "CHUNK_003", "requirements", evidence_polarity="absent"),
        _ann(4, "CHUNK_004", "fee", evidence_scope="product", product_label="cuenta   nómina"),               # superseded document
        _ann(5, "CHUNK_005", "fee", evidence_strength="medium"),
        _ann(6, "CHUNK_006", "fee", evidence_polarity="absent"),
        _ann(7, "CHUNK_007", "fee", evidence_type="claim"),                                                  # base 1
        _ann(8, "CHUNK_008", "fee", subject_entity_id="WEB_001", evidence_strength="medium", relevance="medium"),
        _ann(9, "CHUNK_008", "fee", subject_entity_id="WEB_002", evidence_strength="medium", relevance="medium"),
        _ann(10, "CHUNK_009", "requirements", evidence_scope="sector", evidence_polarity="typical", evidence_strength="medium"),
    ]
    need = InformationNeed(id=NEED, name="cuentas sin comisión", description="d", intent="commercial", context="c",
                           dimensions=["fee", "requirements"])
    queries = [
        Query(id="Q_001", information_need_id=NEED, text="cuenta sin comisiones de mantenimiento", language="es", context="c"),
        Query(id="Q_002", information_need_id=NEED, text="quiero abrir una cuenta que no cobre comisión", language="es", context="c"),
        Query(id="Q_003", information_need_id=NEED, text="cuenta gratis sin condiciones", language="es", context="c"),
    ]
    manifest = DatasetManifest(
        dataset_id="synthetic_pipeline", version="0.0.1", domain="synthetic", description="invented", status="draft", language="es",
        chunking_policy="condition_complete", entity_level_relevance="derived", relevance_semantics="strict_topical",
        dimensions_by_need={NEED: ["fee", "requirements"]},
        validation=ValidationProfile(min_entities=0, min_information_needs=0, min_queries_per_need=0, exact_queries_per_need=3,
                                     min_documents_per_entity=0, min_distinct_themes_per_entity=0, min_chunks_per_document=0,
                                     min_dimensions_per_need=0, min_entities_with_relevance_per_need=0,
                                     min_meaningful_entities_per_need=0, min_partial_entities_per_need=0,
                                     max_single_document_chunk_share=1.0, min_entities_with_distributed_evidence_share=0.0),
    )
    return Dataset(entities=entities, documents=documents, chunks=chunks, information_needs=[need], queries=queries,
                   relevance_labels=[], evidence_annotations=annotations, manifest=manifest)


class StandIn:
    """Deterministic stand-in for a dense encoder: a vector derived from the SHA-256 of the string (no model, no library)."""

    def encode(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [(digest[i] - 127.5) / 127.5 for i in range(16)]

    def token_count(self, text: str) -> int:
        return len(text.split()) + 2


def dense_config() -> dense.DenseConfig:
    return dense.DenseConfig("synthetic/stand-in", "rev0", 16, "mean", "l2", "query: ", "passage: ", 512)


def run(dataset: Dataset | None = None) -> dict:
    """Run the whole synthetic pipeline and return everything as JSON-able data."""
    ds = dataset or build_dataset()
    derived = DerivedRelevance(ds)
    index = dense.DenseIndex(StandIn(), dense_config(), corpus_texts(ds))
    result: dict = {"rankings": {}, "metrics": {}, "records": {}}
    for retriever in ("LEX-1", "DEN-1", "HYB-1"):
        rankings, _ = harness.rank_queries(ds, DATASET_HASH, retriever, index if retriever != "LEX-1" else None)
        outputs = [output_entry(qid, r) for qid, r in rankings.items()]
        result["rankings"][retriever] = {qid: list(r.order) for qid, r in rankings.items()}
        # the evaluator reads the STORED rankings only
        stored = {o["query_id"]: harness.ranking_from_output(retriever, o) for o in outputs}
        result["metrics"][retriever] = {
            qid: harness.evaluate_ranking(ds, derived, ranking, NEED, capture_attempts=[]) for qid, ranking in stored.items()
        }
        manifest = {"LEX-1": lex1_manifest, "HYB-1": hyb1_manifest}.get(retriever)
        manifest_dict = (manifest() if manifest else den1_manifest(dense_config(), "stand-in", {"synthetic.bin": "0" * 64}))
        second = [output_entry(qid, r) for qid, r in harness.rank_queries(ds, DATASET_HASH, retriever, index if retriever != "LEX-1" else None)[0].items()]
        uses_dense = retriever != "LEX-1"
        determinism = compare_runs(outputs, second, index.embedding_hash if uses_dense else None, index.embedding_hash if uses_dense else None)
        result["records"][retriever] = {
            "outputs": outputs, "determinism": determinism, "configuration_hash": configuration_hash(manifest_dict),
            "inputs": [input_entry(q.id, q.text, q.text) for q in ds.queries],
            "embedding_matrix_sha256": index.embedding_hash if uses_dense else None,
        }
    return result


def digest(dataset: Dataset | None = None) -> str:
    """SHA-256 of the canonical JSON of the whole pipeline result."""
    return hashlib.sha256(json.dumps(run(dataset), sort_keys=True, default=str).encode("utf-8")).hexdigest()


if __name__ == "__main__":  # pragma: no cover
    print(digest())
