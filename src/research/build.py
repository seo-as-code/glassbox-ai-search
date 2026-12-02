"""Static site generator for the Research Interface.

User-facing copy (nav, headings, ledes, callouts) is written in
Peninsular Spanish, at the requester's explicit instruction ("hazlo en
español de España"). Underlying DATA values are left untouched in
their original form: dimension names, evidence_type/evidence_scope/
evidence_polarity/evidence_strength/relevance literals, record IDs,
and every field pulled straight from data/*.jsonl — those are
controlled-vocabulary tokens the Python code and docs/methodology.md
also use, not prose, and translating the tokens themselves would
break the mapping between what this page shows and what the dataset
actually stores. Where a value needs a Spanish label for display
(e.g. a badge), the label is a separate, purely cosmetic string; the
underlying value/class/data-* attribute stays in English so
filtering (assets/filters.js) keeps matching the real data.

Architecture (see docs/architecture.md and README.md, "Research
Interface"):

    data/*.jsonl  --data.loader-->  Dataset (typed, in memory)
                  --data.validation-->  list[ValidationIssue]
                  --THIS MODULE-->  research/*.html  (static, generated)

This module reads the dataset through the exact same `data.loader` /
`data.validation` / `data.report` functions every other part of the
project uses — it does not re-implement any loading or validation
logic, and it does not hand-author record-level content: every
Entity/Document/Chunk/Query/RelevanceLabel/EvidenceAnnotation shown in
the generated pages comes from iterating the real `Dataset` object.
The only hand-written, non-generated files under research/ are
assets/style.css and assets/filters.js (there is nothing data-shaped
to generate for those).

Run with:  python -m research.build   (src/ must be importable — see
README.md "Getting started"; the editable install already arranges
this, matching how `python -m data.report` already works.)

The generated HTML is committed to Git (see docs/architecture.md,
"Publishing the Research Interface") so it renders on GitHub without
requiring a visitor to run Python. Re-run this script and commit the
result after any change to data/*.jsonl.
"""
from __future__ import annotations

import argparse
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape as _escape
from pathlib import Path
from typing import Iterable

from config.settings import DEFAULT_SETTINGS, Settings, discover_dataset_dirs, settings_for
from data.loader import Dataset, load_dataset
from data.models import Chunk, Document, EvidenceAnnotation, Query, RelevanceLabel
from data.report import generate_dataset_report, generate_document_quality_audit
from data.manifest import DatasetManifest, load_manifest
from data.validation import (
    ValidationIssue,
    classify_evidence_coverage,
    resolve_manifest,
    validate_dataset,
)
from research.dimension_criteria import DIMENSION_CRITERIA

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = REPO_ROOT / "research"
ASSETS_DIR = OUTPUT_DIR / "assets"

#: Identity of the dataset the site is being generated for. Set by
#: generate_site() before any page is rendered (the page helpers have no
#: `ds` argument); there is no global dataset version any more.
_CTX: dict[str, str] = {"ref": "?", "version": "?", "status": "?"}


def default_site_dir(manifest: DatasetManifest) -> Path:
    """research/<domain>-v<version>/ — one generated site per dataset version."""
    return OUTPUT_DIR / f"{manifest.domain}-v{manifest.version}"


def _dims(ds: Dataset) -> dict[str, set[str]]:
    """Observable dimensions per need, from the dataset's own manifest."""
    return resolve_manifest(ds).dimension_sets()


def _read_asset(name: str) -> str:
    """Read a hand-written asset (assets/style.css, assets/filters.js) so
    its content can be INLINED into every generated page — see page()
    below and README.md, "Por qué el CSS/JS van incrustados". Reading it
    fresh each generation (not caching at import time) means editing
    assets/style.css or assets/filters.js and re-running
    `python -m research.build` picks up the change immediately."""
    return (ASSETS_DIR / name).read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# Tiny HTML helpers — no templating engine dependency (see README.md,
# "Why no Jinja2/templating library").
# ---------------------------------------------------------------------------


def esc(value: object) -> str:
    return _escape("" if value is None else str(value), quote=True)


def a(href: str, text: object, cls: str = "") -> str:
    cls_attr = f' class="{esc(cls)}"' if cls else ""
    return f'<a href="{esc(href)}"{cls_attr}>{esc(text)}</a>'


def badge(prefix: str, value: str, label: str | None = None) -> str:
    shown = label if label is not None else value
    return f'<span class="badge {esc(prefix)}-{esc(value)}"><span class="dot"></span>{esc(shown)}</span>'


def tag(value: object) -> str:
    return f'<span class="tag">{esc(value)}</span>'


def joinsafe(values: Iterable[str], sep: str = "|") -> str:
    """For multi-valued data-* filter attributes (see assets/filters.js)."""
    return sep.join(esc(v) for v in values) if values else ""


# ---------------------------------------------------------------------------
# Spanish display labels for controlled-vocabulary DATA values.
# The dict KEYS below are the real stored values (must stay in English
# to match data.models/data.validation and the raw JSONL); the VALUES
# are cosmetic Spanish labels used only for what a human reads.
# ---------------------------------------------------------------------------

TYPE_ES = {"evidence": "evidencia", "claim": "afirmación", "inference": "inferencia", "noise": "ruido"}
SCOPE_ES = {"property": "propiedad", "brand": "marca", "format": "formato", "locality": "localidad"}
POLARITY_ES = {"exists": "existe", "absent": "ausente", "typical": "típico"}
STRENGTH_ES = {"high": "alta", "medium": "media", "low": "baja"}
RELEVANCE_ES = {"high": "alta", "medium": "media", "low": "baja", "none": "ninguna"}
SOURCE_ES = {
    "official_website": "sitio oficial",
    "official_hotel_page": "página oficial del hotel",
    "public_directory": "directorio público",
    "editorial": "editorial",
    "other_public_source": "otra fuente pública",
}
STATUS_ES = {
    "verified_official_site": "verificado en el sitio oficial",
    "partially_verified": "parcialmente verificado",
    "public_knowledge_conservative": "conocimiento público, conservador",
}
COVERAGE_ES = {
    "covered": "cubierta",
    "partially_covered": "parcialmente cubierta",
    "not_covered": "no cubierta",
}


def type_badge(value: str) -> str:
    return badge("type", value, TYPE_ES.get(value, value))


def scope_badge(value: str) -> str:
    return badge("scope", value, SCOPE_ES.get(value, value))


def polarity_badge(value: str) -> str:
    return badge("pol", value, POLARITY_ES.get(value, value))


def strength_badge(value: str) -> str:
    return badge("str", value, "fuerza: " + STRENGTH_ES.get(value, value))


def relevance_badge(value: str) -> str:
    return badge("rel", value, "relevancia: " + RELEVANCE_ES.get(value, value))


def status_badge(value: str) -> str:
    return badge("status", value, STATUS_ES.get(value, value))


def coverage_badge(value: str) -> str:
    return badge("cov", value, COVERAGE_ES.get(value, value))


# ---------------------------------------------------------------------------
# Site shell (nav, page wrapper)
# ---------------------------------------------------------------------------

NAV: list[tuple[str, str, str]] = [
    # (grupo, href, etiqueta) — un grupo repetido en filas consecutivas se
    # convierte en un único <div class="navgroup-label">.
    ("Visión general", "index.html", "Panel"),
    ("Visión general", "methodology.html", "Metodología"),
    ("Visión general", "audit.html", "Auditoría del dataset"),
    ("Corpus", "information-needs.html", "Necesidades de información"),
    ("Corpus", "queries.html", "Consultas"),
    ("Corpus", "entities.html", "Entidades"),
    ("Corpus", "documents.html", "Documentos"),
    ("Corpus", "chunks.html", "Chunks"),
    ("Ground truth", "evidence.html", "Anotaciones de evidencia"),
    ("Ground truth", "relevance.html", "Etiquetas de relevancia"),
    ("Más allá de la Fase 1", "experiments.html", "Experimentos"),
    ("Más allá de la Fase 1", "results.html", "Resultados"),
    ("Más allá de la Fase 1", "reproducibility.html", "Reproducibilidad"),
]


def _nav_html(active: str) -> str:
    parts = ['<nav class="sitenav"><div class="brand">AI Search Diagnostic Lab</div>'
             f'<div class="brand-sub">dataset {esc(_CTX["ref"])} · {esc(_CTX["status"])} · interfaz de investigación</div><ul>']
    last_group = None
    for group, href, label in NAV:
        if group != last_group:
            parts.append(f'<div class="navgroup-label">{esc(group)}</div>')
            last_group = group
        cls = "active" if href == active else ""
        parts.append(f'<li><a href="{esc(href)}" class="{cls}">{esc(label)}</a></li>')
    parts.append("</ul></nav>")
    return "".join(parts)


def page(title: str, lede: str, active: str, body: str, crumbs: str = "") -> str:
    crumbs_html = f'<div class="crumbs">{crumbs}</div>' if crumbs else ""
    # CSS and JS are INLINED (not linked) so each generated page is a
    # single, fully self-contained file that renders correctly no
    # matter how it's opened — double-click (file://), moved to another
    # folder, emailed as an attachment, previewed inside another tool,
    # etc. An external <link rel="stylesheet" href="assets/style.css">
    # depends on the browser/tool resolving a relative path against a
    # local file:// URL, which several common setups block or mishandle
    # — exactly the "se ve sin formato" report this was built to fix.
    # assets/style.css and assets/filters.js still exist on disk as the
    # hand-written SOURCE of this content (see README.md) — they are
    # just no longer fetched separately by the generated HTML itself.
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} — AI Search Diagnostic Lab</title>
<style>
{_read_asset("style.css")}
</style>
</head>
<body>
<div class="shell">
{_nav_html(active)}
<main class="content">
<header class="pagehead">
{crumbs_html}
<h1>{esc(title)}</h1>
<p class="lede">{lede}</p>
</header>
{body}
<footer class="sitefoot">Generado por src/research/build.py a partir de data/*.jsonl — dataset {esc(_CTX['ref'])}. No es una vista en vivo: vuelve a ejecutar <code>python -m research.build</code> tras cambiar el dataset.</footer>
</main>
</div>
<script>
{_read_asset("filters.js")}
</script>
</body>
</html>
"""


def filterbar(fields: list[tuple[str, str, list[tuple[str, str]] | None]]) -> str:
    """fields: lista de (clave_filtro, etiqueta, opciones|None). opciones=None -> campo de búsqueda."""
    parts = ['<div class="filterbar" data-filter-group>']
    for key, label, options in fields:
        parts.append('<div class="field">')
        parts.append(f'<label for="f-{esc(key)}">{esc(label)}</label>')
        if options is None:
            parts.append(f'<input type="search" id="f-{esc(key)}" data-filter="{esc(key)}" placeholder="Buscar…">')
        else:
            parts.append(f'<select id="f-{esc(key)}" data-filter="{esc(key)}"><option value="">Todos</option>')
            for value, opt_label in options:
                parts.append(f'<option value="{esc(value)}">{esc(opt_label)}</option>')
            parts.append("</select>")
        parts.append("</div>")
    parts.append('<button type="button" class="reset" data-filter-reset>Restablecer</button>')
    parts.append('<div class="count"><span data-filter-count></span> mostrados</div>')
    parts.append("</div>")
    return "".join(parts)


def pipeline_html(steps: list[tuple[str, bool]]) -> str:
    parts = ['<div class="pipeline">']
    for i, (label, done) in enumerate(steps):
        if i:
            parts.append('<span class="arrow">→</span>')
        cls = "done" if done else "future"
        parts.append(f'<span class="step {cls}">{esc(label)}</span>')
    parts.append("</div>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Índice / panel principal
# ---------------------------------------------------------------------------


def render_index(ds: Dataset, issues: list[ValidationIssue]) -> str:
    tiles = [
        ("Necesidades de información", len(ds.information_needs), "information-needs.html"),
        ("Consultas", len(ds.queries), "queries.html"),
        ("Entidades", len(ds.entities), "entities.html"),
        ("Documentos", len(ds.documents), "documents.html"),
        ("Chunks", len(ds.chunks), "chunks.html"),
        ("Anotaciones de evidencia", len(ds.evidence_annotations), "evidence.html"),
        ("Etiquetas de relevancia", len(ds.relevance_labels), "relevance.html"),
    ]
    tile_html = "".join(
        f'<div class="stat-tile"><a href="{esc(href)}"><div class="num">{n}</div><div class="label">{esc(label)}</div></a></div>'
        for label, n, href in tiles
    )

    status_cls = "ok" if not issues else "warn"
    status_text = "OK — 0 incidencias" if not issues else f"{len(issues)} incidencia(s) encontrada(s)"

    body = f"""
<div class="callout {status_cls}">Validación del dataset: <strong>{status_text}</strong> — ver <a href="audit.html">Auditoría del dataset</a> para el detalle completo. Calculado en vivo a partir de <code>data.validation.validate_dataset()</code> en el momento de generar esta página.</div>

<div class="stat-grid">{tile_html}</div>

<h2>¿Qué es esto?</h2>
<p>Un entorno experimental controlado para estudiar cómo una entidad real (por ahora: hoteles) se mueve —o deja de moverse— a través de un pipeline de AI Search / Answer Engine. Pregunta de investigación: <em>¿podemos identificar, mediante señales observables y experimentos controlados, en qué punto una entidad pierde su capacidad de participar en el pipeline de un Answer Engine?</em> Planteamiento completo: <a href="methodology.html">Metodología</a>.</p>

<h2>Estado de la investigación</h2>
<h3>Fase actual (implementada)</h3>
{pipeline_html([("Construcción del corpus", True), ("Anotación de evidencia", True), ("Validación del dataset", True), ("Interfaz de investigación", True)])}
<h3>Fase futura (no implementada — ver <a href="methodology.html#future-pipeline">Pipeline futuro</a>)</h3>
{pipeline_html([("Retrieval", False), ("Candidate Generation", False), ("Ranking", False), ("Evidence Selection", False), ("Context Construction", False), ("Generation", False), ("Evaluation", False)])}
<p class="callout not-implemented">No existe BM25, retrieval denso/híbrido, embeddings, reranking, RRF, llamadas a un LLM ni integración con ninguna API externa de AI Search en todo el repositorio. Ver <a href="experiments.html">Experimentos</a> y <a href="results.html">Resultados</a> para la estructura (por ahora vacía) reservada a ese trabajo.</p>

<h2>Por dónde empezar</h2>
<ul>
<li><a href="information-needs.html">Necesidades de información</a> — los 5 escenarios de investigación y su jerarquía de dimensiones observables</li>
<li><a href="chunks.html">Chunks</a> — lee cada fragmento de texto fuente del corpus, filtrable por hotel/documento/tipo de evidencia/dimensión/fuerza/alcance</li>
<li><a href="evidence.html">Anotaciones de evidencia</a> — el ground truth a nivel de chunk (evidencia/afirmación/inferencia/ruido)</li>
<li><a href="audit.html">Auditoría del dataset</a> — integridad estructural + el informe de calidad documental y huecos de cobertura</li>
</ul>
"""
    return page(
        "Interfaz de Investigación",
        "Vista humana y navegable del dataset de AI Search Diagnostic Lab — generada a partir de los mismos archivos data/*.jsonl y la misma lógica de data.validation que usa la batería de tests.",
        "index.html",
        body,
    )


# ---------------------------------------------------------------------------
# Necesidades de información
# ---------------------------------------------------------------------------


def render_information_needs(ds: Dataset, need_query_counts: dict[str, int]) -> str:
    coverage = classify_evidence_coverage(ds)
    cards = []
    for need in ds.information_needs:
        observable = sorted(_dims(ds).get(need.id, set()))
        abstract = sorted(set(need.dimensions) - set(observable))
        dims_html = []
        for dim in observable:
            crit = DIMENSION_CRITERIA.get((need.id, dim))
            crit_items = "".join(f"<li>{esc(c)}</li>" for c in crit.criteria) if crit else ""
            cov_status = coverage.get((need.id, dim), "not_covered")
            dims_html.append(
                f'<li><span class="dimname">{esc(dim)}</span> {coverage_badge(cov_status)}'
                f'<a href="evidence.html?need={esc(need.id)}&amp;dimension={esc(dim)}">evidencia →</a>'
                f'<ul class="crit">{crit_items}</ul></li>'
            )
        outcome_html = "".join(f'<span class="tag">{esc(o)}</span> ' for o in abstract)
        n_q = need_query_counts.get(need.id, 0)
        cards.append(f"""
<div class="card" id="{esc(need.id)}">
  <div class="card-head"><span class="id mono">{esc(need.id)}</span><span class="name">{esc(need.name)}</span>
    <span class="spacer"></span>
    <a href="queries.html?need={esc(need.id)}">{n_q} consulta{'s' if n_q != 1 else ''} →</a>
  </div>
  <div class="fieldrow"><span class="k">Descripción</span><span class="v">{esc(need.description)}</span></div>
  <div class="fieldrow"><span class="k">Intención</span><span class="v">{tag(need.intent)}</span></div>
  <div class="fieldrow"><span class="k">Contexto</span><span class="v">{esc(need.context)}</span></div>
  <div class="fieldrow"><span class="k">Restricciones</span><span class="v">{' '.join(tag(c) for c in need.constraints) or '—'}</span></div>

  <h3>Resultado deseado <span style="font-weight:400;color:var(--ink-faint)">(NO observable directamente — ver docs/methodology.md, "Evidence must be observable")</span></h3>
  <div class="outcome">{outcome_html or '—'}</div>

  <h3>Dimensiones observables <span style="font-weight:400;color:var(--ink-faint)">(objetivos válidos de EvidenceAnnotation.dimension, con sus criterios de evidencia)</span></h3>
  <div class="hierarchy"><ul class="dims">{''.join(dims_html)}</ul></div>
</div>
""")
    body = f"""
<p class="callout">Cada Necesidad de Información lista TODAS sus <code>dimensions</code> tal cual están en <code>information_needs.jsonl</code> — nada añadido ni quitado. Cada dimensión se clasifica luego como <strong>dimensión observable</strong> (un objetivo válido para una Anotación de Evidencia a nivel de chunk — ver <a href="evidence.html">Anotaciones de evidencia</a> y <code>dimensions_by_need</code> del <code>dataset.json</code> del dataset) o como el <strong>resultado deseado</strong> de la necesidad (un resultado abstracto que ningún chunk puede afirmar directamente, p. ej. "disconnection" — servido solo indirectamente, a través de sus dimensiones observables). Esta clasificación no es un campo nuevo del dataset; se calcula en vivo a partir de la lista de dimensiones ya existente y del vocabulario controlado ya existente.</p>
<p class="callout">Cada dimensión observable muestra además su <strong>cobertura de evidencia</strong> ({coverage_badge('covered')} {coverage_badge('partially_covered')} {coverage_badge('not_covered')}) — ver <a href="audit.html">Auditoría del dataset</a> para la tabla completa. <strong>"No cubierta" NO significa que el hotel carezca de esa característica</strong>: significa que el corpus experimental actual no tiene todavía anotaciones de evidencia suficientemente claras sobre ese punto. Ver <code>docs/methodology.md</code>, "La ausencia en el corpus no es ausencia en la realidad".</p>
{''.join(cards)}
"""
    return page(
        "Necesidades de información",
        "Los 5 escenarios de investigación sobre los que se construye este corpus, cada uno con sus restricciones y su jerarquía de dimensión-observable → criterios-de-evidencia.",
        "information-needs.html",
        body,
    )


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------


def render_queries(ds: Dataset) -> str:
    by_need: dict[str, list[Query]] = defaultdict(list)
    for q in ds.queries:
        by_need[q.information_need_id].append(q)

    need_options = [(n.id, f"{n.id} — {n.name}") for n in ds.information_needs]
    bar = filterbar([("q", "Buscar texto", None), ("need", "Necesidad de información", need_options)])

    groups = []
    for need in ds.information_needs:
        rows = []
        need_queries = sorted(by_need.get(need.id, []), key=lambda x: x.id)
        for i, q in enumerate(need_queries, start=1):
            rows.append(f"""
<div class="card" id="{esc(q.id)}" data-filterable data-need="{esc(need.id)}" data-search="{esc(q.text)}">
  <div class="card-head"><span class="id mono">{esc(q.id)}</span><span class="tag">variante {i} de {len(need_queries)}</span><span class="tag">{esc(q.language)}</span></div>
  <div class="body-text">{esc(q.text)}</div>
  <div class="fieldrow"><span class="k">Contexto</span><span class="v">{esc(q.context)}</span></div>
</div>
""")
        groups.append(f"""
<h2 id="group-{esc(need.id)}">{esc(need.id)} — {esc(need.name)} <a href="information-needs.html#{esc(need.id)}" style="font-size:13px;font-weight:400">(Necesidad de Información →)</a></h2>
{''.join(rows)}
""")
    body = f"""
<p class="callout">Estas queries representan diferentes formulaciones lingüísticas de una misma Information Need. La equivalencia semántica entre las 3 variantes de cada need se estableció mediante <strong>revisión manual</strong>, no de forma automática — ver la tabla de auditoría semántica en <code>docs/methodology.md</code>. "variante N de 3" abajo refleja únicamente el orden en <code>queries.jsonl</code>, no un campo del dataset.</p>
<div data-filter-group>
{bar}
{''.join(groups)}
</div>
"""
    return page(
        "Consultas",
        "15 consultas, exactamente 3 por Necesidad de Información, agrupadas por need — un conjunto controlado de variación en la redacción (ver docs/methodology.md).",
        "queries.html",
        body,
    )


# ---------------------------------------------------------------------------
# Entidades
# ---------------------------------------------------------------------------


def render_entities(ds: Dataset) -> str:
    docs_by_entity: dict[str, list[Document]] = defaultdict(list)
    for d in ds.documents:
        docs_by_entity[d.entity_id].append(d)
    chunks_by_entity: dict[str, list[Chunk]] = defaultdict(list)
    for c in ds.chunks:
        chunks_by_entity[c.entity_id].append(c)
    ev_by_entity_chunk: dict[str, list[EvidenceAnnotation]] = defaultdict(list)
    chunk_entity = {c.id: c.entity_id for c in ds.chunks}
    for e in ds.evidence_annotations:
        eid = chunk_entity.get(e.chunk_id)
        if eid:
            ev_by_entity_chunk[eid].append(e)
    rel_by_entity: dict[str, list[RelevanceLabel]] = defaultdict(list)
    for r in ds.relevance_labels:
        rel_by_entity[r.entity_id].append(r)

    bar = filterbar([("q", "Buscar nombre / ubicación", None)])
    cards = []
    for e in ds.entities:
        attrs = " ".join(tag(a) for a in e.attributes)
        n_doc, n_chunk, n_ev, n_rel = (
            len(docs_by_entity.get(e.id, [])),
            len(chunks_by_entity.get(e.id, [])),
            len(ev_by_entity_chunk.get(e.id, [])),
            len(rel_by_entity.get(e.id, [])),
        )
        cards.append(f"""
<div class="card" id="{esc(e.id)}" data-filterable data-search="{esc(e.name)} {esc(e.location)}">
  <div class="card-head"><span class="id mono">{esc(e.id)}</span><span class="name">{esc(e.name)}</span><span class="tag">{esc(e.category)}</span></div>
  <div class="fieldrow"><span class="k">Ubicación</span><span class="v">{esc(e.location)}</span></div>
  <div class="fieldrow"><span class="k">Atributos</span><span class="v">{attrs or '—'}</span></div>
  <div class="fieldrow"><span class="k">Relaciones</span><span class="v">
    <a href="documents.html?entity={esc(e.id)}">{n_doc} documentos →</a> ·
    <a href="chunks.html?entity={esc(e.id)}">{n_chunk} chunks →</a> ·
    <a href="evidence.html?entity={esc(e.id)}">{n_ev} anotaciones de evidencia →</a> ·
    <a href="relevance.html?entity={esc(e.id)}">{n_rel} etiquetas de relevancia →</a>
  </span></div>
</div>
""")
    body = f'<div data-filter-group>{bar}{"".join(cards)}</div>'
    return page(
        "Entidades",
        f"{len(ds.entities)} hoteles reales y públicamente conocidos — los sujetos cuya visibilidad estudia este laboratorio.",
        "entities.html",
        body,
    )


# ---------------------------------------------------------------------------
# Documentos
# ---------------------------------------------------------------------------


def render_documents(ds: Dataset) -> str:
    entity_by_id = {e.id: e for e in ds.entities}
    chunks_by_doc: dict[str, list[Chunk]] = defaultdict(list)
    for c in ds.chunks:
        chunks_by_doc[c.document_id].append(c)
    ev_by_chunk: dict[str, list[EvidenceAnnotation]] = defaultdict(list)
    for ev in ds.evidence_annotations:
        ev_by_chunk[ev.chunk_id].append(ev)

    sources = sorted({d.source for d in ds.documents})
    statuses = sorted({d.metadata.get("content_status", "unknown") for d in ds.documents})
    entity_options = [(e.id, f"{e.id} — {e.name}") for e in ds.entities]
    bar = filterbar(
        [
            ("q", "Buscar título / contenido", None),
            ("entity", "Entidad", entity_options),
            ("source", "Fuente", [(s, SOURCE_ES.get(s, s)) for s in sources]),
            ("status", "Estado de verificación", [(s, STATUS_ES.get(s, s)) for s in statuses]),
        ]
    )

    cards = []
    for d in sorted(ds.documents, key=lambda x: int(x.id.split("_")[1])):
        entity = entity_by_id.get(d.entity_id)
        doc_chunks = chunks_by_doc.get(d.id, [])
        scopes_in_doc = sorted({ev.evidence_scope for c in doc_chunks for ev in ev_by_chunk.get(c.id, [])})
        scope_note = (
            "".join(scope_badge(s) for s in scopes_in_doc)
            if scopes_in_doc
            else '<span class="tag">sin anotaciones de evidencia en los chunks de este documento</span>'
        )
        status = d.metadata.get("content_status", "unknown")
        theme = d.metadata.get("theme", "")
        url_html = a(d.url, d.url) if d.url else '<span class="tag">no registrada (el metadato url es nulo para este documento)</span>'
        cards.append(f"""
<div class="card" id="{esc(d.id)}" data-filterable data-entity="{esc(d.entity_id)}" data-source="{esc(d.source)}" data-status="{esc(status)}" data-search="{esc(d.title)} {esc(d.content)}">
  <div class="card-head"><span class="id mono">{esc(d.id)}</span><span class="name">{esc(d.title)}</span>
    <span class="spacer"></span>{status_badge(status)}
  </div>
  <div class="fieldrow"><span class="k">Entidad</span><span class="v">{a('entities.html#' + d.entity_id, entity.name if entity else d.entity_id)}</span></div>
  <div class="fieldrow"><span class="k">Fuente</span><span class="v">{tag(SOURCE_ES.get(d.source, d.source))} {tag('tema: ' + theme)}</span></div>
  <div class="fieldrow"><span class="k">URL</span><span class="v">{url_html}</span></div>
  <div class="fieldrow"><span class="k">Alcance(s) de evidencia</span><span class="v">{scope_note} <span style="color:var(--ink-faint);font-size:12px">(calculado a partir de las anotaciones de evidencia de los chunks de este documento — no es un campo propio del documento)</span></span></div>
  <div class="body-text">{esc(d.content)}</div>
  <div class="fieldrow"><span class="k">Chunks</span><span class="v">{a('chunks.html?document=' + d.id, f'{len(doc_chunks)} chunks →')}</span></div>
</div>
""")
    body = f'<div data-filter-group>{bar}{"".join(cards)}</div>'
    return page(
        "Documentos",
        f"{len(ds.documents)} documentos fuente (6 por hotel). Cada uno muestra su fuente declarada, su estado de verificación, y el texto completo que aporta al corpus — nada resumido.",
        "documents.html",
        body,
    )


# ---------------------------------------------------------------------------
# Chunks — la página más importante
# ---------------------------------------------------------------------------


def render_chunks(ds: Dataset) -> str:
    doc_by_id = {d.id: d for d in ds.documents}
    entity_by_id = {e.id: e for e in ds.entities}
    ev_by_chunk: dict[str, list[EvidenceAnnotation]] = defaultdict(list)
    for ev in ds.evidence_annotations:
        ev_by_chunk[ev.chunk_id].append(ev)
    rel_by_entity: dict[str, list[RelevanceLabel]] = defaultdict(list)
    for r in ds.relevance_labels:
        rel_by_entity[r.entity_id].append(r)

    all_dims = sorted({dim for dims in _dims(ds).values() for dim in dims})
    entity_options = [(e.id, f"{e.id} — {e.name}") for e in ds.entities]
    doc_options = [(d.id, f"{d.id} — {d.title}") for d in sorted(ds.documents, key=lambda x: int(x.id.split('_')[1]))]
    bar = filterbar(
        [
            ("q", "Buscar texto del chunk", None),
            ("entity", "Entidad", entity_options),
            ("document", "Documento", doc_options),
            ("evidence-type", "Tipo de evidencia", [(t, TYPE_ES[t]) for t in ("evidence", "claim", "inference", "noise")]),
            ("dimension", "Dimensión", [(d, d) for d in all_dims]),
            ("strength", "Fuerza", [(s, STRENGTH_ES[s]) for s in ("high", "medium", "low")]),
            ("scope", "Alcance", [(s, SCOPE_ES[s]) for s in ("property", "brand", "format", "locality")]),
        ]
    )

    cards = []
    for c in sorted(ds.chunks, key=lambda x: int(x.id.split("_")[1])):
        doc = doc_by_id.get(c.document_id)
        entity = entity_by_id.get(c.entity_id)
        annos = ev_by_chunk.get(c.id, [])
        types = joinsafe([a_.evidence_type for a_ in annos])
        dims = joinsafe([a_.dimension for a_ in annos])
        strengths = joinsafe([a_.evidence_strength for a_ in annos])
        scopes = joinsafe([a_.evidence_scope for a_ in annos])

        if annos:
            rows = []
            for a_ in annos:
                rows.append(f"""
<li>
  {type_badge(a_.evidence_type)} {scope_badge(a_.evidence_scope)} {polarity_badge(a_.evidence_polarity)} {strength_badge(a_.evidence_strength)} {relevance_badge(a_.relevance)}
  <span class="tag">{esc(a_.dimension)}</span> <span class="tag">{esc(a_.information_need_id)}</span>
  <div class="body-text">«{esc(a_.evidence_text)}»</div>
  <div class="rationale">{esc(a_.rationale)}</div>
  <div style="margin-top:4px"><a href="evidence.html#{esc(a_.id)}">{esc(a_.id)} →</a></div>
</li>
""")
            anno_html = f'<h3>Anotaciones de evidencia ({len(annos)})</h3><ul class="mini-list">{"".join(rows)}</ul>'
        else:
            anno_html = '<p class="callout not-implemented" style="margin:10px 0 0">Ninguna anotación de evidencia apunta a este chunk.</p>'

        rel_rows = rel_by_entity.get(c.entity_id, [])
        rel_html = (
            f'<div class="fieldrow"><span class="k">Relevancia de la entidad</span><span class="v">'
            + " · ".join(f'{a(r"relevance.html#" + r.id, r.information_need_id + ": " + str(r.score))}' for r in rel_rows)
            + "</span></div>"
            if rel_rows
            else ""
        )

        cards.append(f"""
<div class="card" id="{esc(c.id)}" data-filterable data-entity="{esc(c.entity_id)}" data-document="{esc(c.document_id)}"
     data-evidence-type="{types}" data-dimension="{dims}" data-strength="{strengths}" data-scope="{scopes}"
     data-search="{esc(c.text)}">
  <div class="card-head">
    <span class="id mono">{esc(c.id)}</span>
    <span class="tag">{a('entities.html#' + c.entity_id, entity.name if entity else c.entity_id)}</span>
    <span class="tag">{a('documents.html#' + c.document_id, doc.title if doc else c.document_id)}</span>
    {tag('tema: ' + str(c.metadata.get('theme', '')))}
  </div>
  <div class="body-text chunk-text">{esc(c.text)}</div>
  {rel_html}
  {anno_html}
</div>
""")

    body = f"""
<p class="callout">El <code>text</code> de cada chunk se muestra completo, tal cual — nada aquí está resumido ni truncado. Esta es la unidad de retrieval sobre la que operará la futura fase de Retrieval (todavía no implementada).</p>
<div data-filter-group>
{bar}
{''.join(cards)}
</div>
"""
    return page(
        "Chunks",
        f"Los {len(ds.chunks)} chunks del corpus, inspeccionables uno a uno, con búsqueda y filtrable por entidad/documento/tipo de evidencia/dimensión/fuerza/alcance.",
        "chunks.html",
        body,
    )


# ---------------------------------------------------------------------------
# Anotaciones de evidencia
# ---------------------------------------------------------------------------


def render_evidence(ds: Dataset) -> str:
    chunk_by_id = {c.id: c for c in ds.chunks}
    need_options = [(n.id, f"{n.id} — {n.name}") for n in ds.information_needs]
    all_dims = sorted({dim for dims in _dims(ds).values() for dim in dims})
    entity_by_chunk = {c.id: c.entity_id for c in ds.chunks}

    bar = filterbar(
        [
            ("q", "Buscar texto de evidencia / justificación", None),
            ("need", "Necesidad de información", need_options),
            ("evidence-type", "Tipo", [(t, TYPE_ES[t]) for t in ("evidence", "claim", "inference", "noise")]),
            ("dimension", "Dimensión", [(d, d) for d in all_dims]),
            ("scope", "Alcance", [(s, SCOPE_ES[s]) for s in ("property", "brand", "format", "locality")]),
            ("strength", "Fuerza", [(s, STRENGTH_ES[s]) for s in ("high", "medium", "low")]),
            ("polarity", "Polaridad", [(p, POLARITY_ES[p]) for p in ("exists", "absent", "typical")]),
        ]
    )

    rows = []
    for e in sorted(ds.evidence_annotations, key=lambda x: int(x.id.split("_")[1])):
        chunk = chunk_by_id.get(e.chunk_id)
        entity_id = entity_by_chunk.get(e.chunk_id, "")
        rows.append(f"""
<div class="card" id="{esc(e.id)}" data-filterable data-need="{esc(e.information_need_id)}"
     data-evidence-type="{esc(e.evidence_type)}" data-dimension="{esc(e.dimension)}" data-scope="{esc(e.evidence_scope)}"
     data-strength="{esc(e.evidence_strength)}" data-polarity="{esc(e.evidence_polarity)}" data-entity="{esc(entity_id)}"
     data-search="{esc(e.evidence_text)} {esc(e.rationale)}">
  <div class="card-head">
    <span class="id mono">{esc(e.id)}</span>
    {type_badge(e.evidence_type)} {scope_badge(e.evidence_scope)} {polarity_badge(e.evidence_polarity)}
    {strength_badge(e.evidence_strength)} {relevance_badge(e.relevance)}
  </div>
  <div class="fieldrow"><span class="k">Chunk</span><span class="v">{a('chunks.html#' + e.chunk_id, e.chunk_id)}{(' — ' + a('documents.html#' + chunk.document_id, 'documento') ) if chunk else ''}</span></div>
  <div class="fieldrow"><span class="k">Need / Dimensión</span><span class="v">{a('information-needs.html#' + e.information_need_id, e.information_need_id)} · {tag(e.dimension)}</span></div>
  <h3>Texto <span style="font-weight:400;color:var(--ink-faint)">(fragmento exacto, trazable al chunk)</span></h3>
  <div class="body-text">«{esc(e.evidence_text)}»</div>
  <h3>Interpretación</h3>
  <div class="rationale">{esc(e.rationale)}</div>
</div>
""")
    body = f"""
<div class="callout">
  <div class="chain"><span class="node">TEXTO</span><span class="arrow">→</span><span class="node">ANOTACIÓN</span><span class="arrow">→</span><span class="node">INTERPRETACIÓN</span></div>
  Cada tarjeta sigue este orden: el fragmento literal de la fuente, luego su clasificación (tipo/alcance/polaridad/fuerza/relevancia), y por último la justificación humana. El texto original nunca se oculta ni se sustituye por la anotación.
</div>
<div data-filter-group>
{bar}
{''.join(rows)}
</div>
"""
    return page(
        "Anotaciones de evidencia",
        f"{len(ds.evidence_annotations)} anotaciones de ground truth a nivel de chunk, cada una tipada como evidencia/afirmación/inferencia/ruido y con un alcance propiedad/marca/formato/localidad — ver docs/methodology.md para la tipología completa.",
        "evidence.html",
        body,
    )


# ---------------------------------------------------------------------------
# Etiquetas de relevancia
# ---------------------------------------------------------------------------


def render_relevance(ds: Dataset) -> str:
    entity_by_id = {e.id: e for e in ds.entities}
    need_options = [(n.id, f"{n.id} — {n.name}") for n in ds.information_needs]
    entity_options = [(e.id, f"{e.id} — {e.name}") for e in ds.entities]
    bar = filterbar(
        [
            ("q", "Buscar justificación", None),
            ("entity", "Entidad", entity_options),
            ("need", "Necesidad de información", need_options),
        ]
    )
    rows = []
    for r in sorted(ds.relevance_labels, key=lambda x: int(x.id.split("_")[1])):
        entity = entity_by_id.get(r.entity_id)
        rows.append(f"""
<div class="card" id="{esc(r.id)}" data-filterable data-entity="{esc(r.entity_id)}" data-need="{esc(r.information_need_id)}" data-search="{esc(r.rationale)}">
  <div class="card-head">
    <span class="id mono">{esc(r.id)}</span>
    <span class="name">{a('entities.html#' + r.entity_id, entity.name if entity else r.entity_id)}</span>
    <span class="tag">{a('information-needs.html#' + r.information_need_id, r.information_need_id)}</span>
    <span class="spacer"></span>
    <span class="badge str-{'high' if r.score >= 3 else 'medium' if r.score >= 2 else 'low'}">puntuación {r.score}/3</span>
    {tag('base: ' + r.basis)}
  </div>
  <div class="rationale">{esc(r.rationale)}</div>
</div>
""")
    body = f"""
<p class="callout">Estas etiquetas representan la adecuación de una entidad respecto a una Information Need. No constituyen por sí solas ground truth suficiente para evaluar Retrieval — para eso existe la capa de <a href="evidence.html">Anotaciones de evidencia</a>, a nivel de chunk. Ver <code>docs/methodology.md</code>, "Suitability vs. retrieval-relevance ground truth". Estas 50 etiquetas no se han modificado desde su creación en la v0.2.0.</p>
<div data-filter-group>
{bar}
{''.join(rows)}
</div>
"""
    return page(
        "Etiquetas de relevancia",
        f"{len(ds.relevance_labels)} puntuaciones de adecuación entidad × Necesidad de Información (0–3), cada una explícitamente un derived_label, no un hecho extraído.",
        "relevance.html",
        body,
    )


# ---------------------------------------------------------------------------
# Auditoría — reutiliza data.validation / data.report directamente, sin lógica nueva
# ---------------------------------------------------------------------------


def render_audit(ds: Dataset, issues: list[ValidationIssue]) -> str:
    by_rule: dict[str, list[ValidationIssue]] = defaultdict(list)
    for i in issues:
        by_rule[i.rule].append(i)

    counts_html = "".join(
        f'<div class="stat-tile"><div class="num">{n}</div><div class="label">{esc(label)}</div></div>'
        for label, n in [
            ("Entidades", len(ds.entities)),
            ("Documentos", len(ds.documents)),
            ("Chunks", len(ds.chunks)),
            ("Necesidades de información", len(ds.information_needs)),
            ("Consultas", len(ds.queries)),
            ("Etiquetas de relevancia", len(ds.relevance_labels)),
            ("Anotaciones de evidencia", len(ds.evidence_annotations)),
        ]
    )

    if issues:
        rule_blocks = []
        for rule, group in sorted(by_rule.items()):
            items = "".join(f"<li>{esc(str(i))}</li>" for i in group)
            rule_blocks.append(f"<h3>{esc(rule)} ({len(group)})</h3><ul>{items}</ul>")
        issues_html = f'<div class="callout warn"><strong>{len(issues)} incidencia(s) encontrada(s).</strong></div>' + "".join(rule_blocks)
    else:
        issues_html = '<div class="callout ok"><strong>OK — 0 incidencias.</strong> Todas las reglas estructurales, semánticas y de integridad experimental de data.validation.validate_dataset() se cumplen en el dataset actual.</div>'

    report_txt = generate_dataset_report(ds)
    quality_txt = generate_document_quality_audit(ds)

    coverage = classify_evidence_coverage(ds)
    ann_counts: dict[tuple[str, str], int] = defaultdict(int)
    for a in ds.evidence_annotations:
        ann_counts[(a.information_need_id, a.dimension)] += 1
    need_names = {n.id: n.name for n in ds.information_needs}
    cov_rows = []
    for need_id in sorted(_dims(ds)):
        for dim in sorted(_dims(ds)[need_id]):
            status = coverage[(need_id, dim)]
            cov_rows.append(
                "<tr data-filterable data-status=\"{status}\" data-need=\"{need}\">"
                "<td class=\"mono\">{need} — {need_name}</td><td>{dim}</td>"
                "<td>{badge}</td><td>{n}</td></tr>".format(
                    status=esc(status),
                    need=esc(need_id),
                    need_name=esc(need_names.get(need_id, "")),
                    dim=esc(dim),
                    badge=coverage_badge(status),
                    n=ann_counts.get((need_id, dim), 0),
                )
            )
    n_covered = sum(1 for v in coverage.values() if v == "covered")
    n_partial = sum(1 for v in coverage.values() if v == "partially_covered")
    n_not = sum(1 for v in coverage.values() if v == "not_covered")

    body = f"""
<p class="callout">Esta página ejecuta exactamente las mismas funciones <code>data.validation.validate_dataset()</code>, <code>data.report.generate_dataset_report()</code> y <code>data.report.generate_document_quality_audit()</code> que invoca la batería de tests (<code>tests/test_dataset_integrity.py</code>) — no existe una segunda implementación de validación solo para el HTML.</p>

<h2>Recuento de registros</h2>
<div class="stat-grid">{counts_html}</div>

<h2>Resultado de la validación</h2>
{issues_html}

<h2>Cobertura de evidencia por Necesidad de Información × dimensión</h2>
<p class="callout">Clasificación en tres estados ({coverage_badge('covered')} {coverage_badge('partially_covered')} {coverage_badge('not_covered')}) de cuánta evidencia-grado hay por cada combinación (Necesidad de Información, dimensión observable) — ver <code>data.validation.classify_evidence_coverage()</code>. Resumen: {n_covered} cubiertas, {n_partial} parcialmente cubiertas, {n_not} no cubiertas (de {len(cov_rows)} combinaciones totales). <strong>"No cubierta" no implica que el hotel carezca de esa característica en la realidad</strong> — implica que el corpus experimental actual no tiene evidencia-grado suficiente sobre ese punto. Estos huecos se dejan deliberadamente sin rellenar; ver <code>docs/methodology.md</code>, "La ausencia en el corpus no es ausencia en la realidad".</p>
<div class="tablewrap"><table><thead><tr><th>Necesidad de información</th><th>Dimensión</th><th>Cobertura</th><th>Anotaciones</th></tr></thead><tbody>{''.join(cov_rows)}</tbody></table></div>

<h2>Informe completo de estadísticas</h2>
<div class="tablewrap"><pre style="padding:14px 16px;margin:0;white-space:pre-wrap;font-size:13px">{esc(report_txt)}</pre></div>

<h2>Auditoría de calidad documental</h2>
<div class="tablewrap"><pre style="padding:14px 16px;margin:0;white-space:pre-wrap;font-size:13px">{esc(quality_txt)}</pre></div>
"""
    return page(
        "Auditoría del dataset",
        "Validación en vivo de integridad estructural/semántica/experimental, más el informe de calidad documental y de huecos de cobertura de evidencia — generado a partir del dataset cada vez que se construye esta página.",
        "audit.html",
        body,
    )


# ---------------------------------------------------------------------------
# Metodología (resumen + procedencia + taxonomía — remite a docs/methodology.md
# para el texto completo, ver README.md "Why no full duplication of methodology.md")
# ---------------------------------------------------------------------------


TAXONOMY = [
    ("FACT (hecho)", "Un estado del mundo verificable (p. ej. la dirección postal de un hotel)."),
    ("OBSERVATION (observación)", "Un hecho tal como queda registrado en los datos de este proyecto en un momento dado (p. ej. lo que afirma el texto de un chunk)."),
    ("EVIDENCE (evidencia)", "Información observable y respaldada por un documento que un lector podría comprobar — uno de los 4 valores de evidence_type."),
    ("CLAIM (afirmación)", "Una aseveración subjetiva o promocional que no es en sí misma verificable — otro valor de evidence_type."),
    ("INFERENCE (inferencia)", "Una conclusión obtenida combinando hechos, que requiere un razonamiento más allá del texto literal — otro valor de evidence_type."),
    ("NOISE (ruido)", "Contenido genuino y con fuente, pero no relacionado o insuficientemente útil para la Necesidad de Información en cuestión — el 4º valor de evidence_type."),
    ("HYPOTHESIS (hipótesis)", "Una creencia aún no contrastada sobre lo que mostrarán los experimentos de una fase futura (p. ej. la propia pregunta de investigación) — nunca se presenta como un resultado."),
    ("EXPERIMENTAL RESULT (resultado experimental)", "Salida de un experimento realmente ejecutado. Todavía no existe ninguno — ver Resultados."),
    ("INTERPRETATION (interpretación)", "Una lectura humana de un resultado o de un fragmento de evidencia (p. ej. la justificación de una EvidenceAnnotation) — mantenida visiblemente separada del texto fuente que interpreta."),
    ("LIMITATION (limitación)", "Un hueco o debilidad conocidos, documentados en vez de ocultados — ver el informe de huecos de cobertura de la Auditoría del dataset."),
]


def render_methodology(ds: Dataset) -> str:
    taxo_html = "".join(
        f'<div class="taxo-item"><div class="term">{esc(t)}</div><p>{esc(d)}</p></div>' for t, d in TAXONOMY
    )
    body = f"""
<h2>Objetivo de investigación</h2>
<p>Construir un entorno experimental controlado para estudiar cómo una entidad se mueve a través de un pipeline de AI Search / Answer Engine (Query → Information Need → Retrieval → Candidate Generation → Ranking → Evidence Selection → Context Construction → Generation → Answer → Mention → Citation → Recommendation), e identificar, mediante señales observables, en qué punto una entidad pierde su capacidad de participar en ese pipeline.</p>

<h2>Pregunta de investigación</h2>
<p><em>¿Podemos identificar, mediante señales observables y experimentos controlados, en qué punto una entidad pierde su capacidad de participar en el pipeline de un Answer Engine?</em> Todavía sin respuesta — no se ha ejecutado ningún experimento de retrieval/ranking/generación (ver <a href="results.html">Resultados</a>).</p>

<h2>Hipótesis</h2>
<p class="callout not-implemented">Todavía no se ha registrado ninguna hipótesis formal y contrastable — eso está reservado para la fase de Experimentos (ver <a href="experiments.html">Experimentos</a>). La pregunta de investigación de arriba es una pregunta, no una hipótesis, y no debe leerse como tal.</p>

<h2>Dataset actual ({esc(_CTX['ref'])})</h2>
<ul>
<li>{len(ds.entities)} entidades, {len(ds.documents)} documentos, {len(ds.chunks)} chunks</li>
<li>{len(ds.information_needs)} Necesidades de Información, {len(ds.queries)} consultas</li>
<li>{len(ds.evidence_annotations)} anotaciones de evidencia, {len(ds.relevance_labels)} etiquetas de relevancia</li>
</ul>
<p>Detalle completo registro a registro: <a href="entities.html">Entidades</a>, <a href="documents.html">Documentos</a>, <a href="chunks.html">Chunks</a>, <a href="evidence.html">Evidencia</a>, <a href="relevance.html">Relevancia</a>.</p>

<h2>¿De dónde viene esta información?</h2>
<div class="chain"><span class="node">FUENTE PÚBLICA</span><span class="arrow">→</span><span class="node">DOCUMENTO</span><span class="arrow">→</span><span class="node">CHUNK</span><span class="arrow">→</span><span class="node">ANOTACIÓN HUMANA</span><span class="arrow">→</span><span class="node">DATASET EXPERIMENTAL</span></div>
<p>El contenido de los documentos se recopiló mediante investigación manual puntual por parte del ingeniero implementador (consultando el sitio web público de cada hotel cuando fue accesible) — <strong>no</strong> mediante un scraper automático que ejecute el sistema, y no procede de ningún buscador de IA, asistente conversacional ni API externa de AI Search. <code>Document.metadata.content_status</code> registra cómo se obtuvo cada documento (<code>verified_official_site</code> / <code>partially_verified</code> / <code>public_knowledge_conservative</code> — ver <a href="documents.html">Documentos</a>). Las anotaciones de evidencia y las etiquetas de relevancia son clasificaciones humanas frente a una rúbrica documentada, no salida de un modelo — ver "Ground truth vs. derived label" y la tipología de evidencia más abajo.</p>
<p class="callout warn">Claude Code (la herramienta usada para construir este repositorio) no obtiene datos de Google, ChatGPT, Gemini, Perplexity ni de ningún otro sistema de IA como parte de este pipeline. Lee y escribe archivos en este repositorio y, durante el paso puntual de construcción del corpus descrito arriba, consultó directamente webs públicas de hoteles.</p>

<h2>Tipología de evidencia</h2>
<div class="taxo-grid">{taxo_html}</div>

<h2>Limitaciones metodológicas actuales</h2>
<ul>
<li><strong>Evidencia / afirmación / inferencia / ruido</strong> es una clasificación humana frente a una rúbrica documentada (ver <a href="evidence.html">Anotaciones de evidencia</a>), no un proceso con acuerdo entre anotadores formalmente validado — una sola persona clasificó las {len(ds.evidence_annotations)} filas.</li>
<li><strong>La relevancia a nivel de entidad</strong> (<a href="relevance.html">Etiquetas de relevancia</a>) es un <code>derived_label</code> holístico, no una media de la evidencia a nivel de chunk — ambas capas pueden discrepar, y de hecho discrepan en algunos casos (ver docs/methodology.md).</li>
<li><strong>La evidencia propiedad vs. marca vs. formato vs. localidad</strong> ya se distingue (<code>evidence_scope</code>), pero aproximadamente 2 de cada 3 documentos son solo <code>partially_verified</code> o <code>public_knowledge_conservative</code> — ver la <a href="audit.html">Auditoría del dataset</a> para el informe exacto de huecos de cobertura por need/dimensión.</li>
<li>El dataset es intencionadamente pequeño (10 entidades) y no es representativo estadísticamente de ningún mercado real.</li>
</ul>

<h2 id="future-pipeline">Pipeline futuro</h2>
{pipeline_html([("Query", True), ("Information Need", True)])}
{pipeline_html([("Retrieval", False), ("Candidate Generation", False), ("Ranking", False), ("Evidence Selection", False), ("Context Construction", False), ("Generation", False), ("Answer", False)])}
<p>Arquitectura completa y qué no está implementado explícitamente: ver <code>docs/architecture.md</code>. Texto completo de la metodología (tabla de criterios de evidencia, mapeo de la jerarquía de dimensiones, estrategia de chunking, política de reproducibilidad, changelog completo): ver <code>docs/methodology.md</code> — esta página lo resume con datos en vivo, no lo sustituye.</p>
"""
    return page(
        "Metodología",
        "Objetivo de investigación, procedencia, la tipología de evidencia y las limitaciones actuales — resumido aquí con recuentos en vivo; el texto completo vive en docs/methodology.md.",
        "methodology.html",
        body,
    )


# ---------------------------------------------------------------------------
# Experimentos / Resultados / Reproducibilidad — solo estructura, sin resultados
# ---------------------------------------------------------------------------

EXPERIMENT_SCHEMA_FIELDS = [
    "Experiment ID", "Research Question", "Hypothesis", "Variables", "Control Group", "Experimental Group",
    "Dataset Version", "Configuration", "Methodology", "Metrics", "Biases", "Reproducibility information",
    "Results", "Interpretation", "Limitations",
]


def render_experiments() -> str:
    fields_html = "".join(f"<li>{esc(f)}</li>" for f in EXPERIMENT_SCHEMA_FIELDS)
    body = f"""
<p class="callout not-implemented">Todavía no se ha ejecutado ningún experimento. La Fase 1 de este proyecto es solo cimientos de datos (corpus, anotaciones de evidencia, validación, esta Interfaz de Investigación) — ver <a href="index.html">Panel</a> para la fase actual frente a la futura.</p>
<h2>Qué documentará un registro de experimento, cuando exista alguno</h2>
<p>Esta estructura queda reservada para que los futuros experimentos puedan añadirse sin rediseñar esta página:</p>
<ul>{fields_html}</ul>
<p>No existe código de Retrieval, Embeddings, Vector Search, Hybrid Retrieval, RRF, Ranking, Reranking ni LLM/RAG en este repositorio a fecha de la dataset {esc(_CTX['ref'])}.</p>
"""
    return page(
        "Experimentos",
        "Estructura reservada — el esquema que seguirá cada futuro registro de experimento. Todavía no existe ningún experimento.",
        "experiments.html",
        body,
    )


def render_results() -> str:
    body = """
<p class="callout not-implemented"><strong>Todavía no hay resultados experimentales disponibles.</strong> Esta página es el punto de entrada público reservado para futuros resultados — mientras tanto no mostrará cifras inventadas.</p>
<h2>Qué mostrará esta página, cuando existan resultados</h2>
<ul>
<li>Resultados de Retrieval</li>
<li>Resultados de Ranking</li>
<li>Resultados de Evidence</li>
<li>Resultados de Context</li>
<li>Resultados de Answer</li>
<li>Métricas de evaluación</li>
</ul>
<p>Ver <a href="experiments.html">Experimentos</a> para la estructura de registro a la que se adjuntará cada conjunto de resultados, y <a href="index.html">Panel</a> para qué fase está implementada actualmente.</p>
"""
    return page("Resultados", "Todavía no hay resultados experimentales disponibles.", "results.html", body)


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=5
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return None


def render_reproducibility() -> str:
    commit = _git_commit()
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows_available = [
        ("Dataset (dataset_id@versión)", esc(_CTX["ref"])),
        ("Estado del dataset", esc(_CTX["status"])),
        ("Generado el", generated_at),
        ("Generado desde el commit de git", commit or "desconocido (git no disponible al generar)"),
        ("Requisito de Python", "&gt;=3.10 (ver pyproject.toml)"),
        ("Dependencia en tiempo de ejecución", "pydantic&gt;=2.6,&lt;3"),
        ("Dependencia de desarrollo/tests", "pytest&gt;=8.0"),
        ("Punto de entrada de la validación del dataset", "data.validation.validate_dataset()"),
        ("Regenerar este sitio", "python -m research.build"),
        ("Ejecutar los tests", "pytest -v"),
    ]
    rows_na = [
        "Modelo de retrieval / modelo de embeddings", "Parámetros de retrieval (top_k, etc.)", "Parámetros de ranking",
        "Prompt de generación / LLM", "Tamaño de la ventana de contexto", "Versión del experimento", "Semilla aleatoria (seed)",
    ]
    avail_html = "".join(f"<tr><td>{esc(k)}</td><td>{v}</td></tr>" for k, v in rows_available)
    na_html = "".join(f'<tr><td>{esc(k)}</td><td><span class="tag">no aplicable todavía — no implementado</span></td></tr>' for k in rows_na)
    body = f"""
<p class="callout">Solo se listan con un valor real los parámetros que existen hoy. Todo lo que pertenece a una fase todavía no implementada (Retrieval/Ranking/Generation) se marca explícitamente como "no aplicable todavía", en vez de rellenarse con un número de relleno.</p>
<div class="tablewrap"><table><thead><tr><th>Parámetro</th><th>Valor</th></tr></thead><tbody>{avail_html}{na_html}</tbody></table></div>
<h2>Cómo reproducir la fase actual (cimientos de datos)</h2>
<pre style="background:var(--code-bg);padding:14px 16px;border-radius:8px;overflow-x:auto">python -m venv .venv
.venv/Scripts/activate        # Windows; source .venv/bin/activate en macOS/Linux
pip install -e ".[dev]"
pytest -v
python -m research.build      # regenera research/*.html a partir de los data/*.jsonl actuales</pre>
"""
    return page(
        "Reproducibilidad",
        "Solo los parámetros disponibles hoy — los parámetros de Retrieval/Ranking/Generation se marcan explícitamente como no aplicables todavía.",
        "reproducibility.html",
        body,
    )


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------


def generate_site(output_dir: Path | None = None, settings: Settings = DEFAULT_SETTINGS) -> dict[str, str]:
    """Construye cada página del dataset indicado por ``settings`` y las
    escribe en output_dir (por defecto research/<dominio>-v<versión>/).
    Devuelve {nombre_archivo: html} para que los tests puedan inspeccionar el
    contenido sin volver a leer del disco."""
    ds = load_dataset(settings)
    manifest = resolve_manifest(ds)
    _CTX.update(ref=manifest.ref, version=manifest.version, status="CONGELADO" if manifest.status == "frozen" else "borrador")
    issues = validate_dataset(ds)
    need_query_counts = Counter(q.information_need_id for q in ds.queries)

    pages = {
        "index.html": render_index(ds, issues),
        "information-needs.html": render_information_needs(ds, need_query_counts),
        "queries.html": render_queries(ds),
        "entities.html": render_entities(ds),
        "documents.html": render_documents(ds),
        "chunks.html": render_chunks(ds),
        "evidence.html": render_evidence(ds),
        "relevance.html": render_relevance(ds),
        "audit.html": render_audit(ds, issues),
        "methodology.html": render_methodology(ds),
        "experiments.html": render_experiments(),
        "results.html": render_results(),
        "reproducibility.html": render_reproducibility(),
    }

    output_dir = output_dir or default_site_dir(manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, html in pages.items():
        (output_dir / name).write_text(html, encoding="utf-8", newline="\n")

    return pages


def render_chooser() -> str:
    """research/index.html: lists every registered dataset and links to its
    generated site, if one exists. Generated, like every other page."""
    items = []
    for ref, directory in discover_dataset_dirs().items():
        manifest = load_manifest(directory / "dataset.json")
        site = default_site_dir(manifest)
        state = "CONGELADO (baseline histórico)" if manifest.status == "frozen" else "borrador"
        if (site / "index.html").exists():
            link = f'<a href="{esc(site.name)}/index.html">Abrir la interfaz de investigación →</a>'
        else:
            link = "Sin sitio generado: estructura preparada, todavía sin dataset."
        items.append(
            f'<div class="card"><div class="card-head"><span class="id mono">{esc(ref)}</span>'
            f'<span class="tag">{esc(state)}</span></div>'
            f"<p>{esc(manifest.description)}</p><p>{link}</p></div>"
        )
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Search Diagnostic Lab — datasets</title>
<style>
{_read_asset("style.css")}
body {{ padding: 24px; max-width: 880px; margin: 0 auto; }}
</style></head><body>
<h1>AI Search Diagnostic Lab</h1>
<p class="lede">Datasets versionados del laboratorio. Cada uno se identifica de forma inequívoca como <code>dataset_id@versión</code> y tiene su propia interfaz de investigación generada.</p>
{"".join(items)}
<p class="sitefoot">Generado por src/research/build.py (<code>python -m research.build --chooser</code>).</p>
</body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Genera la interfaz de investigación estática de un dataset.")
    parser.add_argument("--dataset", default=None, help="dataset_id@versión (por defecto: el baseline histórico)")
    parser.add_argument("--chooser", action="store_true", help="solo regenera research/index.html (selector de datasets)")
    parser.add_argument("--allow-frozen", action="store_true", help="permite sobrescribir el sitio de un dataset congelado")
    args = parser.parse_args(argv)

    if args.chooser:
        (OUTPUT_DIR / "index.html").write_text(render_chooser(), encoding="utf-8", newline="\n")
        print(f"Generado {OUTPUT_DIR / 'index.html'}")
        return 0

    settings = settings_for(args.dataset) if args.dataset else DEFAULT_SETTINGS
    manifest = load_manifest(settings.manifest_path)
    target = default_site_dir(manifest)
    if manifest.status == "frozen" and target.exists() and not args.allow_frozen:
        print(
            f"{manifest.ref} está CONGELADO y {target} ya existe: no se sobrescribe un snapshot histórico. "
            "Usa --allow-frozen solo si es deliberado."
        )
        return 1
    written = generate_site(target, settings)
    print(f"Generadas {len(written)} páginas en {target}")
    for name in written:
        print(f"  - {target.name}/{name}")
    return 0


if __name__ == "__main__":  # pragma: no cover - manual invocation helper
    raise SystemExit(main())
