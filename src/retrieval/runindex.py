"""Run index: every executed run is kept, favourable or not (Controlled Retrieval Specification 19, owner decision C-13).

Multiplicity is a process rule -- "all registered configurations are reported; none is omitted after seeing results" -- and code
cannot enforce a report. What code can do is make hiding a run **impossible by omission**: ``run_evaluation`` appends an event to an
append-only ``RUN_INDEX.jsonl`` *before* it computes any ranking, and another event when it ends (``completed`` or ``invalid``). A run
that fails, or whose result is unwelcome, therefore leaves a trace; a ``run_id`` can never be reused; nothing here deletes or
rewrites an entry.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

INDEX_NAME = "RUN_INDEX.jsonl"
EVENTS = ("started", "completed", "invalid")


class RunIdReused(ValueError):
    """A run id that is already in the index: a correction or a repetition is a new run id."""


def read_index(output_root: Path) -> list[dict]:
    path = output_root / INDEX_NAME
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_event(output_root: Path, event: str, entry: Mapping) -> None:
    """Append one event (append-only: the file is opened for appending and never rewritten)."""
    if event not in EVENTS:
        raise ValueError(f"unknown event {event!r}")
    output_root.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"event": event, **entry}, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    with (output_root / INDEX_NAME).open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def register_start(output_root: Path, run_id: str, entry: Mapping) -> None:
    if any(e.get("run_id") == run_id for e in read_index(output_root)):
        raise RunIdReused(f"run id {run_id!r} is already in the run index")
    append_event(output_root, "started", {"run_id": run_id, **entry})
