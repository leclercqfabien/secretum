# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Search for denylist terms, independent of detection and replacement (FR-41 b, Q11).

This module imports neither ``secretum.replace`` nor the denylist matcher nor its
normalisation: it has its own folding of case, accents, spacing, hyphenation and
apostrophes (FR-06), and it receives the terms as plain strings.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence

__all__ = ["find_terms", "find_terms_outside", "fold"]

_DASHES = {"\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2212", "\ufe63", "\uff0d"}
_APOSTROPHES = {"\u2018", "\u2019", "\u02bc", "\u00b4", "`", "\u2032"}


def fold(text: str) -> str:
    """Fold case, accents, dashes, apostrophes and spacing."""
    text = re.sub(r"[-\u00ad\u2010\u2011]\s*[\r\n]+\s*", "", text)  # hyphenation at line end
    pieces: list[str] = []
    for char in unicodedata.normalize("NFKD", text):
        category = unicodedata.category(char)
        if category in ("Mn", "Cf") or char == "\u00ad":
            continue
        if char in _DASHES:
            pieces.append("-")
        elif char in _APOSTROPHES:
            pieces.append("'")
        elif char.isspace():
            pieces.append(" ")
        else:
            pieces.append(char)
    return re.sub(r" +", " ", "".join(pieces).casefold())


def _occurs(term: str, text: str, allowed: Sequence[tuple[int, int]] = ()) -> bool:
    """True if *term* occurs in *text* (both folded) between non-alphanumerics, at a
    place that does not lie wholly inside one of the *allowed* spans."""
    if not term:
        return False
    start = text.find(term)
    while start != -1:
        end = start + len(term)
        before = text[start - 1] if start > 0 else " "
        after = text[end] if end < len(text) else " "
        inside = any(first <= start and end <= last for first, last in allowed)
        if not before.isalnum() and not after.isalnum() and not inside:
            return True
        start = text.find(term, start + 1)
    return False


def find_terms(
    places: Iterable[tuple[str, str]], terms: Iterable[tuple[str, str]]
) -> set[tuple[str, str]]:
    """(place, category) of every term found; *places* are (place, text), *terms* are
    (term, category). Nothing returned holds a term or a text."""
    folded_terms = [(fold(term).strip(), category) for term, category in terms]
    found: set[tuple[str, str]] = set()
    for place, text in places:
        folded = fold(text)
        for term, category in folded_terms:
            if _occurs(term, folded):
                found.add((place, category))
    return found


def find_terms_outside(
    places: Iterable[tuple[str, str]],
    terms: Iterable[tuple[str, str]],
    allowlist: Iterable[str],
) -> set[tuple[str, str]]:
    """Like :func:`find_terms`, but an occurrence wholly inside an allowlisted term does
    not count (FR-05). One that only overlaps an allowlisted term does."""
    folded_terms = [(fold(term).strip(), category) for term, category in terms]
    listed = sorted({fold(term).strip() for term in allowlist} - {""}, key=len, reverse=True)
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, listed))})(?!\w)")
    found: set[tuple[str, str]] = set()
    for place, text in places:
        folded = fold(text)
        allowed = [match.span() for match in pattern.finditer(folded)] if listed else []
        found |= {(place, cat) for term, cat in folded_terms if _occurs(term, folded, allowed)}
    return found
