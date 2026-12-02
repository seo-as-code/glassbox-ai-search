"""Tie-breaking ``TIE-1`` (Controlled Retrieval Specification 18).

At every stage that forms an order (LEX-1, DEN-1, HYB-1):

1. **score**, descending, compared as exact IEEE-754 binary64 values (no rounding, no tolerance);
2. **tie-break key**, ascending: the SHA-256 hexadecimal digest of the UTF-8 string
   ``dataset_hash + ":" + chunk_id``, compared as lowercase strings.

Never the numeric id, the file order, the dataset position or the entity: chunk ids are
assigned sequentially in dataset order, so an id-based tie-break would systematically favour
earlier entities, and exact duplicate chunks across entities are allowed (FS 18.5).
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def check_dataset_hash(dataset_hash: str) -> str:
    """``dataset_hash`` is the lowercase hexadecimal SHA-256 of C-4 (specification 6.1)."""
    if not _HASH_RE.match(dataset_hash):
        raise ValueError("dataset_hash must be 64 lowercase hexadecimal characters")
    return dataset_hash


def tie_key(dataset_hash: str, item_id: str) -> str:
    """The ``TIE-1`` tie-break key of one chunk (or document) id."""
    check_dataset_hash(dataset_hash)
    return hashlib.sha256(f"{dataset_hash}:{item_id}".encode("utf-8")).hexdigest()


def order_ids(scores: Mapping[str, float], dataset_hash: str) -> list[str]:
    """Total order of every id in ``scores``: score descending, then ``tie_key`` ascending.

    The result does not depend on the iteration order of ``scores``."""
    check_dataset_hash(dataset_hash)
    return sorted(scores, key=lambda cid: (-scores[cid], tie_key(dataset_hash, cid)))
