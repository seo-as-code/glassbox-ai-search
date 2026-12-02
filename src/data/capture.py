"""CaptureAttempt support (Financial Services specification 15, 24.3, H-2; D-18).

A ``CaptureAttempt`` records what happened when a pre-registered slot was captured. This module
holds the *referential* checks on those records and the two questions the Controlled Retrieval
evaluator asks of them. It never converts the absence of information into a number:

* the absence of a ``CaptureAttempt`` is *not* "no capture failed" and is never read as 0;
* a failed capture (state S3, ``source_unretrieved``) means the (entity, need) pair is
  *unknown*, not a retrieval failure (specification 13, U6/U7);
* ``states_not_offered`` is **not** a failed capture: the page exists and states the product is
  not offered, so it is the S2 case (``absent_stated``), documented by an annotation (24.3).

Two inputs are supplied by the caller, because the specification does not fix how they are
encoded in a dataset manifest and this module must not invent it:

* ``slot_needs``: for each slot, the Information Needs it serves (the type <-> need matrix of
  specification 9 applied to the pre-registered slot matrix);
* ``required_slots``: the concrete ``(entity_id, slot)`` pairs a dataset must resolve (H-2).
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping

from data.loader import Dataset
from data.models import CAPTURE_OUTCOMES_WITH_DOCUMENT, CaptureAttempt

#: Default identifier convention of specification 24.3 (``CAP_###``). A manifest does not
#: declare it (``DatasetManifest.id_patterns`` has a fixed set of required keys).
CAPTURE_ATTEMPT_ID_PATTERN = re.compile(r"^CAP_\d{3,}$")


def is_failed_capture(attempt: CaptureAttempt) -> bool:
    """A failed capture (S3): any outcome other than ``ok`` and ``states_not_offered``."""
    return attempt.outcome not in CAPTURE_OUTCOMES_WITH_DOCUMENT


def capture_attempt_issues(dataset: Dataset) -> list[tuple[str, str]]:
    """``(capture_attempt_id, message)`` for every referential or convention problem.

    Checks: unique ids; ``CAP_###`` convention; the entity exists; a linked document exists and
    is owned by the attempt's entity (the slot's owner, slot matrix 7.2). The outcome/document
    consistency of one record is enforced by the model itself."""
    problems: list[tuple[str, str]] = []
    entity_ids = {e.id for e in dataset.entities}
    documents = {d.id: d for d in dataset.documents}
    for attempt_id, count in sorted(Counter(a.id for a in dataset.capture_attempts).items()):
        if count > 1:
            problems.append((attempt_id, f"duplicate CaptureAttempt id ({count} records)."))
    for attempt in dataset.capture_attempts:
        if not CAPTURE_ATTEMPT_ID_PATTERN.match(attempt.id):
            problems.append((attempt.id, f"id does not match {CAPTURE_ATTEMPT_ID_PATTERN.pattern}."))
        if attempt.entity_id not in entity_ids:
            problems.append((attempt.id, f"references unknown entity_id {attempt.entity_id!r}."))
        if attempt.document_id is not None:
            document = documents.get(attempt.document_id)
            if document is None:
                problems.append((attempt.id, f"references unknown document_id {attempt.document_id!r}."))
            elif document.entity_id != attempt.entity_id:
                problems.append(
                    (
                        attempt.id,
                        f"document {attempt.document_id} is owned by {document.entity_id!r}, not by the "
                        f"attempt's entity {attempt.entity_id!r}.",
                    )
                )
    return problems


def failed_capture_slots(
    entity_id: str,
    need_id: str,
    attempts: Iterable[CaptureAttempt],
    slot_needs: Mapping[str, Collection[str]] | None,
) -> list[str]:
    """Slots of ``entity_id`` that serve ``need_id`` and whose capture failed (S3), sorted.

    Raises ``ValueError`` if a failed capture exists for the entity and ``slot_needs`` is not
    supplied: the pair cannot be classified without the slot -> need mapping, and guessing it
    would be a decision the specification does not make here."""
    failed = [a for a in attempts if a.entity_id == entity_id and is_failed_capture(a)]
    if not failed:
        return []
    if slot_needs is None:
        raise ValueError(
            f"{len(failed)} failed CaptureAttempt(s) exist for {entity_id!r} but no slot -> need mapping "
            "(slot_needs) was supplied; refusing to guess which needs a slot serves."
        )
    unknown = sorted({a.slot for a in failed if a.slot not in slot_needs})
    if unknown:
        raise ValueError(
            f"failed CaptureAttempt(s) of {entity_id!r} name slot(s) {unknown} that are not in the supplied slot_needs "
            "mapping; refusing to treat an unmapped slot as serving no need."
        )
    return sorted({a.slot for a in failed if need_id in slot_needs[a.slot]})


def unresolved_slots(dataset: Dataset, required_slots: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """H-2: the ``(entity_id, slot)`` pairs that resolve to **neither** a document **nor** a
    ``CaptureAttempt`` (a construction error, slot matrix 8). A pair is resolved when at least
    one ``CaptureAttempt`` exists for it (an ``ok`` attempt links a document; any other outcome
    explains why not). The result is sorted; an empty list means H-2 holds for the given pairs."""
    resolved = {(a.entity_id, a.slot) for a in dataset.capture_attempts}
    return sorted({pair for pair in required_slots if pair not in resolved})
