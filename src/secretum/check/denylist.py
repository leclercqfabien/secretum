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
    if text.isascii():  # no accent to fold: the same result, much faster
        return re.sub(r"\s+", " ", text.replace("`", "'")).casefold()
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


def _runs(folded: str) -> list[str]:
    """The runs of letters and digits of a folded text (what ``str.isalnum`` accepts)."""
    return re.findall(r"[^\W_]+", folded)


class _Terms:
    """Terms by their first runs of letters and digits (TR-03).

    An occurrence lies between characters that are neither letters nor digits, so the
    runs of the term are whole runs of the text, in the same order. Only the terms whose
    first runs are in a text need to be searched there. Nothing is decided here:
    :func:`_occurs` still says whether the term is found.
    """

    _DEPTH = 3

    def __init__(self, terms: Iterable[tuple[str, str]]) -> None:
        self._always: list[tuple[str, str]] = []  # no letter and no digit
        self._by_runs: dict[tuple[str, ...], list[tuple[str, str]]] = {}
        for term, category in dict.fromkeys((fold(term).strip(), cat) for term, cat in terms):
            key = tuple(_runs(term)[: self._DEPTH])
            (self._by_runs.setdefault(key, []) if key else self._always).append((term, category))

    def possible(self, folded: str) -> list[tuple[str, str]]:
        """The terms to search in *folded*."""
        runs = _runs(folded)
        keys = {
            tuple(runs[start : start + size])
            for size in range(1, self._DEPTH + 1)
            for start in range(len(runs) - size + 1)
        }
        return self._always + [
            term for key in keys if key in self._by_runs for term in self._by_runs[key]
        ]


def find_terms(
    places: Iterable[tuple[str, str]], terms: Iterable[tuple[str, str]]
) -> set[tuple[str, str]]:
    """(place, category) of every term found; *places* are (place, text), *terms* are
    (term, category). Nothing returned holds a term or a text."""
    return find_terms_outside(places, terms, ())


def find_terms_outside(
    places: Iterable[tuple[str, str]],
    terms: Iterable[tuple[str, str]],
    allowlist: Iterable[str],
) -> set[tuple[str, str]]:
    """Like :func:`find_terms`, but an occurrence wholly inside an allowlisted term does
    not count (FR-05). One that only overlaps an allowlisted term does."""
    searched = _Terms(terms)
    listed = sorted({fold(term).strip() for term in allowlist} - {""}, key=len, reverse=True)
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, listed))})(?!\w)")
    seen: dict[str, frozenset[str]] = {}  # a table repeats the same texts
    found: set[tuple[str, str]] = set()
    for place, text in places:
        categories = seen.get(text)
        if categories is None:
            folded = fold(text)
            possible = searched.possible(folded)
            allowed = (
                [match.span() for match in pattern.finditer(folded)] if listed and possible else []
            )
            categories = seen[text] = frozenset(
                category for term, category in possible if _occurs(term, folded, allowed)
            )
        found |= {(place, category) for category in categories}
    return found
