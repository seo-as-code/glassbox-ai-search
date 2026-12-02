"""Condition-complete lint for chunks (Financial Services specification 11.4, H-13).

"A chunk is flagged for review if it begins with a conjunction/anaphor ("En otro caso", "Esta",
"Dicho"), ends with ":" or an unfinished enumeration, contains an asterisk/dagger whose legend is
absent, contains "sin comisión(es)"/"gratis"/"0 %" with no condition and no explicit "sin
condiciones", or exceeds the size bound." Lint output is a list of **warnings to be reported and
reviewed by a person, never auto-fixed** (11.4): a flag is not a defect and the absence of a flag
is not a proof of completeness. The lists below are the concrete, fixed vocabulary of this
heuristic; they are deterministic and contain no entity name.

Gate H-13 asks that the lint was **reviewed for 100 % of chunks** and that no chunk exceeds 350
words. Reviewing is recorded as ``ReviewLogEntry(kind="lint_review")`` (see ``data.fs_rules``).
"""
from __future__ import annotations

import re
import unicodedata

from data.models import Chunk

#: Flag codes (stable identifiers, reported in the quality report).
LINT_FLAGS = (
    "begins_with_conjunction_or_anaphor",
    "ends_unfinished",
    "marker_without_legend",
    "unconditioned_fee_claim",
    "over_size_bound",
)

#: Openers that make a chunk depend on its predecessor (11.4: "En otro caso", "Esta", "Dicho"). Matched
#: after accent/case folding on whole leading words.
_OPENERS = (
    "en otro caso",
    "en caso contrario",
    "por el contrario",
    "no obstante",
    "sin embargo",
    "por lo tanto",
    "por tanto",
    "asimismo",
    "ademas",
    "tambien",
    "dicho",
    "dicha",
    "dichos",
    "dichas",
    "esta",
    "este",
    "estos",
    "estas",
    "ello",
    "y",
    "o",
    "pero",
    "ni",
    "e",
    "u",
)

_FEE_CLAIM = re.compile(r"sin\s+comisi(?:o|ó)n(?:es)?|gratis|gratuit[oa]s?|\b0\s?(?:%|€|eur)", re.IGNORECASE)
_CONDITION_MARKERS = re.compile(
    r"\b(?:si|siempre\s+que|cuando|a\s+partir\s+de|minimo|mínimo|salvo|excepto|con\s+la\s+condicion|con\s+la\s+condición|"
    r"unicamente|únicamente|solo|sólo|hasta|domicili\w+|n[oó]mina|saldo|ingresos?\s+(?:minimos?|mínimos?)|"
    r"durante|primer\w*\s+(?:año|ano|meses))\b",
    re.IGNORECASE,
)
_EXPLICIT_NO_CONDITIONS = re.compile(r"sin\s+condiciones", re.IGNORECASE)
_MARKERS = ("*", "†", "‡")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def word_count(text: str) -> int:
    """Whitespace-delimited words: the unit of the size bounds (11.3 rule 6, H-11, H-13)."""
    return len(text.split())


def lint_chunk(chunk: Chunk, *, max_words: int) -> list[str]:
    """The lint flags of one chunk (a sorted-by-definition subset of ``LINT_FLAGS``)."""
    text = chunk.text.strip()
    flags: list[str] = []
    folded = _fold(text)
    first_words = re.findall(r"[a-z0-9]+", folded)[:4]
    leading = " ".join(first_words)
    if any(leading == op or leading.startswith(op + " ") for op in _OPENERS):
        flags.append("begins_with_conjunction_or_anaphor")
    if text.endswith((":", ";", ",")):
        flags.append("ends_unfinished")
    for marker in _MARKERS:
        if text.count(marker) == 1:  # a marker that occurs once has no legend that repeats it
            flags.append("marker_without_legend")
            break
    if _FEE_CLAIM.search(text) and not _CONDITION_MARKERS.search(text) and not _EXPLICIT_NO_CONDITIONS.search(text):
        flags.append("unconditioned_fee_claim")
    if word_count(text) > max_words:
        flags.append("over_size_bound")
    return flags
