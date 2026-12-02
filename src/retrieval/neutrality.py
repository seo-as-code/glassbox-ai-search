"""Run-time query neutrality gate (Controlled Retrieval Specification 7, 15).

Before any run the harness applies the Lab's whole-token mention detector ``find_entity_mentions`` to **the exact string
passed to each retriever** -- including any model prefix -- using the ``name``, ``public_name`` and ``aliases`` of
**every** entity of the dataset. **One hit aborts the run.** The dataset-level rule ``query_no_entity_bias`` of
``validate_dataset`` is the first gate; this is the second. The detector is not reimplemented here.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from data.loader import Dataset
from data.validation import find_entity_mentions


class QueryNotNeutral(ValueError):
    """A retriever input contains an entity name or alias: the run is aborted."""


def entity_names(dataset: Dataset) -> dict[str, list[str]]:
    """``entity id -> [name, public_name, *aliases]`` for every entity (subjects and sources)."""
    return {
        e.id: [e.name, *([e.public_name] if e.public_name else []), *e.aliases] for e in dataset.entities
    }


def check_query_strings(dataset: Dataset, strings: Mapping[str, Iterable[str]]) -> None:
    """``strings`` maps a label (for example ``"Q_101/DEN-1"``) to the exact string(s) passed to a retriever.

    Raises ``QueryNotNeutral`` listing every hit; returns ``None`` when every string is clean."""
    names = entity_names(dataset)
    hits: list[str] = []
    for label, items in strings.items():
        for text in items:
            for entity_id, entity_name_list in names.items():
                found = find_entity_mentions(text, entity_name_list)
                if found:
                    hits.append(f"{label}: {found} (entity {entity_id}) in {text!r}")
    if hits:
        raise QueryNotNeutral("retriever input is not entity-neutral; run aborted:\n" + "\n".join(hits))
