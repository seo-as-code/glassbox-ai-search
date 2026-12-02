"""Text normalisation shared by the Lab: ``PRE-1`` (Controlled Retrieval Specification 8.2).

``PRE-1``: Unicode NFKD -> remove combining marks -> casefold -> tokens = maximal runs
matching ``[0-9a-z]+``. No stopword list, no stemming, no lemmatisation. Every character
outside ``[0-9a-z]`` after those steps is a separator (``€``, ``%``, apostrophes, hyphens
and decimal commas split or remove tokens).

This is the *same* normalisation the Lab already uses to detect entity mentions in queries
(``data.validation._entity_tokens``; Financial Services specification 24.9.1) and the one
Financial Services 12.2 prescribes for comparing ``product_label`` values ("exactly as in
24.9.1"). The two definitions are kept as separate functions on purpose and a test asserts
that they give identical tokens on a fixed fixture (specification 8.2, test requirement).
"""
from __future__ import annotations

import re
import unicodedata

_TOKEN_RE = re.compile(r"[0-9a-z]+")


def pre1_tokens(text: str) -> list[str]:
    """``PRE-1`` tokens of ``text``, in order of appearance."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _TOKEN_RE.findall(stripped.casefold())
