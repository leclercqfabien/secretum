# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Text normalisation for list matching (FR-06), with a map back to the original.

The normalised text folds: letter case; accents; non-breaking, narrow non-breaking
and other spaces, tabs and line breaks (any run becomes one space); soft hyphens
and zero-width characters (removed); typographic apostrophes (to ``'``) and
hyphens (to ``-``). A line break right after a hyphen is removed, so that a term
split at a hyphen over two lines still matches.

Every character of the normalised text keeps the index of the original character
it comes from, so that a match can be located in the original text.
"""

import unicodedata
from dataclasses import dataclass

__all__ = ["LINE_BREAKS", "REMOVED", "NormalisedText", "normalise", "normalise_term"]

REMOVED = frozenset("­​‌‍⁠﻿")
_APOSTROPHES = frozenset("’‘ʼ′´`")
_HYPHENS = frozenset("‐‑‒–−﹣－")
LINE_BREAKS = frozenset("\n\r  \u000b\u000c\u0085")


def _fold(char: str) -> str:
    if char in _APOSTROPHES:
        return "'"
    if char in _HYPHENS:
        return "-"
    decomposed = unicodedata.normalize("NFKD", char.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@dataclass(frozen=True)
class NormalisedText:
    """Normalised text and, for each of its characters, the original index."""

    text: str
    origin: tuple[int, ...]

    def span(self, start: int, end: int) -> tuple[int, int]:
        """Original span of the normalised span ``[start, end)``."""
        return self.origin[start], self.origin[end - 1] + 1


def normalise(text: str) -> NormalisedText:
    """Normalise *text* for matching."""
    out: list[str] = []
    origin: list[int] = []
    pending_space: int | None = None  # index of the first space of a run
    pending_break = False
    for index, char in enumerate(text):
        if char in REMOVED:
            continue
        if char.isspace():
            if pending_space is None:
                pending_space = index
            pending_break = pending_break or char in LINE_BREAKS
            continue
        if pending_space is not None:
            after_hyphen = bool(out) and out[-1] == "-" and pending_break
            if out and not after_hyphen:
                out.append(" ")
                origin.append(pending_space)
            pending_space = None
            pending_break = False
        for folded in _fold(char):
            out.append(folded)
            origin.append(index)
    return NormalisedText("".join(out), tuple(origin))


def normalise_term(term: str) -> str:
    """Normalise a list term (leading and trailing spaces dropped)."""
    return normalise(term).text.strip()
