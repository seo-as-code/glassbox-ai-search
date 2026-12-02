"""Tests for the Research Interface generator (src/research/build.py).

Per the brief that introduced this phase: no tests of visual quality
("does it look good") — only that every record the generated pages
reference actually exists in the dataset, that cross-page navigation
anchors resolve, that the core relationships (Entity->Document,
Document->Chunk, Chunk->Evidence, InformationNeed->Query) are correctly
wired, and that dataset validation still passes.
"""
from __future__ import annotations

import re
from collections import defaultdict

import pytest

from data.loader import load_dataset
from data.validation import classify_evidence_coverage, validate_dataset
from tests.hospitality_baseline import DIMENSIONS_BY_NEED
from research.build import esc, generate_site

EXPECTED_PAGES = {
    "index.html", "information-needs.html", "queries.html", "entities.html",
    "documents.html", "chunks.html", "evidence.html", "relevance.html",
    "audit.html", "methodology.html", "experiments.html", "results.html",
    "reproducibility.html",
}

ID_ATTR_RE = re.compile(r'\sid="([^"]+)"')
HREF_RE = re.compile(r'href="([^"]+)"')


@pytest.fixture(scope="module")
def dataset():
    return load_dataset()


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("research_site")
    return generate_site(out_dir)


def test_generate_site_creates_all_expected_pages(pages) -> None:
    assert set(pages.keys()) == EXPECTED_PAGES


def test_generate_site_writes_files_to_disk(tmp_path) -> None:
    written = generate_site(tmp_path)
    for name in EXPECTED_PAGES:
        assert (tmp_path / name).exists(), f"{name} was not written to disk"
        assert (tmp_path / name).read_text(encoding="utf-8") == written[name]


def test_dataset_validation_still_passes(dataset) -> None:
    """The Research Interface must never be built on top of a dataset
    that fails its own integrity checks."""
    issues = validate_dataset(dataset)
    assert issues == [], "\n".join(str(i) for i in issues)


def test_chunks_page_contains_every_chunk_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["chunks.html"])
    chunk_ids_in_page = [i for i in ids_in_page if i.startswith("CHUNK_")]
    real_ids = {c.id for c in dataset.chunks}
    assert set(chunk_ids_in_page) == real_ids
    assert len(chunk_ids_in_page) == len(real_ids), "a chunk id appears more than once (duplicate card)"


def test_every_chunk_text_appears_verbatim_in_chunks_page(dataset, pages) -> None:
    """'Leer literalmente el contenido de cada Chunk' — not summarized,
    not truncated. Compared against esc(text) because that's what a
    browser renders back to the original text — HTML-escaping (' -> &#x27;
    etc.) is not the same thing as summarizing."""
    html = pages["chunks.html"]
    for c in dataset.chunks:
        assert esc(c.text) in html, f"{c.id} text not found verbatim (escaped) in chunks.html"


def test_documents_page_contains_every_document_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["documents.html"])
    doc_ids = [i for i in ids_in_page if i.startswith("DOC_")]
    real_ids = {d.id for d in dataset.documents}
    assert set(doc_ids) == real_ids
    assert len(doc_ids) == len(real_ids)


def test_evidence_page_contains_every_annotation_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["evidence.html"])
    ev_ids = [i for i in ids_in_page if i.startswith("EVID_")]
    real_ids = {e.id for e in dataset.evidence_annotations}
    assert set(ev_ids) == real_ids
    assert len(ev_ids) == len(real_ids)


def test_relevance_page_contains_every_label_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["relevance.html"])
    rel_ids = [i for i in ids_in_page if i.startswith("REL_")]
    real_ids = {r.id for r in dataset.relevance_labels}
    assert set(rel_ids) == real_ids


def test_queries_page_contains_every_query_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["queries.html"])
    q_ids = [i for i in ids_in_page if i.startswith("Q_")]
    real_ids = {q.id for q in dataset.queries}
    assert set(q_ids) == real_ids


def test_entities_page_contains_every_entity_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["entities.html"])
    e_ids = [i for i in ids_in_page if i.startswith("HOTEL_")]
    real_ids = {e.id for e in dataset.entities}
    assert set(e_ids) == real_ids


def test_information_needs_page_contains_every_need_exactly_once(dataset, pages) -> None:
    ids_in_page = ID_ATTR_RE.findall(pages["information-needs.html"])
    n_ids = [i for i in ids_in_page if i.startswith("IN_")]
    real_ids = {n.id for n in dataset.information_needs}
    assert set(n_ids) == real_ids


# ---------------------------------------------------------------------------
# Relationship wiring
# ---------------------------------------------------------------------------


def test_entity_to_document_relationship(dataset, pages) -> None:
    """entities.html's 'N documents ->' link count must match real
    Entity -> Document counts from the dataset."""
    real_counts: dict[str, int] = defaultdict(int)
    for d in dataset.documents:
        real_counts[d.entity_id] += 1

    html = pages["entities.html"]
    for e in dataset.entities:
        m = re.search(rf'documents\.html\?entity={re.escape(e.id)}">(\d+) documentos', html)
        assert m, f"no documents-link found for {e.id}"
        assert int(m.group(1)) == real_counts[e.id], f"{e.id}: displayed document count doesn't match dataset"


def test_document_to_chunk_relationship(dataset, pages) -> None:
    real_counts: dict[str, int] = defaultdict(int)
    for c in dataset.chunks:
        real_counts[c.document_id] += 1

    html = pages["documents.html"]
    for d in dataset.documents:
        m = re.search(rf'chunks\.html\?document={re.escape(d.id)}">(\d+) chunks', html)
        assert m, f"no chunks-link found for {d.id}"
        assert int(m.group(1)) == real_counts[d.id]


def test_chunk_to_evidence_relationship(dataset, pages) -> None:
    """Every EvidenceAnnotation.chunk_id referenced on evidence.html
    must correspond to a card that actually exists on chunks.html, and
    every chunk that has evidence annotations must display exactly
    that many "Evidence annotations (N)" on chunks.html."""
    real_counts: dict[str, int] = defaultdict(int)
    for ev in dataset.evidence_annotations:
        real_counts[ev.chunk_id] += 1

    chunk_ids_on_chunks_page = set(i for i in ID_ATTR_RE.findall(pages["chunks.html"]) if i.startswith("CHUNK_"))
    for ev in dataset.evidence_annotations:
        assert ev.chunk_id in chunk_ids_on_chunks_page, f"{ev.id} references {ev.chunk_id}, which has no card on chunks.html"

    # Split chunks.html into one HTML segment per chunk card (bounded by
    # consecutive `id="CHUNK_..."` markers) so a regex search can never
    # cross into a *different* chunk's card and grab the wrong count.
    html = pages["chunks.html"]
    card_starts = [(m.start(), m.group(1)) for m in re.finditer(r'id="(CHUNK_\d+)"', html)]
    card_starts.append((len(html), None))
    segment_by_chunk = {
        chunk_id: html[start:card_starts[i + 1][0]]
        for i, (start, chunk_id) in enumerate(card_starts[:-1])
    }

    for chunk_id, count in real_counts.items():
        segment = segment_by_chunk[chunk_id]
        m = re.search(r"Anotaciones de evidencia \((\d+)\)", segment)
        assert m, f"{chunk_id} should show an evidence annotation count in its own card"
        assert int(m.group(1)) == count


def test_information_need_to_query_relationship(dataset, pages) -> None:
    real_counts: dict[str, int] = defaultdict(int)
    for q in dataset.queries:
        real_counts[q.information_need_id] += 1

    html = pages["information-needs.html"]
    for n in dataset.information_needs:
        m = re.search(rf'queries\.html\?need={re.escape(n.id)}">(\d+) consulta', html)
        assert m, f"no queries-link found for {n.id}"
        assert int(m.group(1)) == real_counts[n.id]


def test_information_needs_page_shows_coverage_badge_for_every_observable_dimension(dataset, pages) -> None:
    """Ground Truth Freeze Review §6/§8: each observable dimension must
    display its Evidence Coverage state (COVERED / PARTIALLY COVERED /
    NOT COVERED), computed from the real dataset — not hand-authored."""
    coverage = classify_evidence_coverage(dataset)
    html = pages["information-needs.html"]
    status_es = {"covered": "cubierta", "partially_covered": "parcialmente cubierta", "not_covered": "no cubierta"}
    for need in dataset.information_needs:
        for dim in sorted(DIMENSIONS_BY_NEED.get(need.id, set())):
            status = coverage[(need.id, dim)]
            m = re.search(rf'<span class="dimname">{re.escape(dim)}</span>\s*<span class="badge cov-{status}">', html)
            assert m, f"{need.id}/{dim}: expected a cov-{status} badge immediately after its dimension name"
            assert status_es[status] in html


def test_audit_page_has_a_coverage_row_for_every_need_dimension_pair(dataset, pages) -> None:
    """The audit page's Evidence Coverage table must contain exactly the
    (need, dimension) pairs from DIMENSIONS_BY_NEED, each tagged with
    its real classify_evidence_coverage() status via data-status."""
    coverage = classify_evidence_coverage(dataset)
    html = pages["audit.html"]
    for (need_id, dim), status in coverage.items():
        m = re.search(rf'data-status="{status}" data-need="{re.escape(need_id)}"[^>]*>.*?<td>{re.escape(dim)}</td>', html)
        assert m, f"audit.html is missing a coverage row for {need_id}/{dim} with status {status}"
    n_not_covered = sum(1 for v in coverage.values() if v == "not_covered")
    n_partial = sum(1 for v in coverage.values() if v == "partially_covered")
    assert f"{n_not_covered} no cubiertas" in html
    assert f"{n_partial} parcialmente cubiertas" in html


# ---------------------------------------------------------------------------
# No broken internal links / no fabricated IDs
# ---------------------------------------------------------------------------


def test_no_broken_same_site_anchor_links(pages) -> None:
    """Every href="<page>#<ID>" (or "#<ID>" on the same page) must
    resolve to a real id="<ID>" somewhere in the target page's HTML —
    i.e. the interface never links to a record that doesn't exist."""
    ids_by_page = {name: set(ID_ATTR_RE.findall(html)) for name, html in pages.items()}
    broken: list[str] = []

    for page_name, html in pages.items():
        for href in HREF_RE.findall(html):
            if href.startswith(("http://", "https://", "assets/")):
                continue
            if "#" not in href:
                continue
            target_page, _, fragment = href.partition("#")
            if not fragment:
                continue
            # strip any query string that preceded the fragment on the same href
            lookup_page = target_page or page_name
            lookup_page = lookup_page.split("?")[0] or page_name
            if lookup_page not in ids_by_page:
                broken.append(f"{page_name} -> {href} (unknown page {lookup_page!r})")
                continue
            if fragment not in ids_by_page[lookup_page]:
                broken.append(f"{page_name} -> {href} (no id={fragment!r} on {lookup_page})")

    assert broken == [], "Broken internal anchor links:\n" + "\n".join(broken)


def test_no_page_links_to_a_nonexistent_page(pages) -> None:
    for page_name, html in pages.items():
        for href in HREF_RE.findall(html):
            if href.startswith(("http://", "https://", "assets/", "#", "../")):
                continue
            target = href.split("#")[0].split("?")[0]
            if not target:
                continue
            assert target in EXPECTED_PAGES, f"{page_name} links to unknown page {target!r}"
