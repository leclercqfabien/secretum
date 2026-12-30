# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The text of a document as the window shows it during the review (FR-87).

One text for the whole file: the body first, then the headers, footers, comments and
properties, each under its own section, and one line per paragraph or cell. Positions
are counted in UTF-16 units, as macOS counts them in a text.

Reading only: the text is made for the person who reviews, never written to a file and
never read back; the replacements are made on the document itself.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from secretum.detect.matching import TermMatcher
from secretum.detect.normalise import normalise
from secretum.replace.mapping import UnitStart
from secretum.review import Occurrence

__all__ = ["Mark", "ReviewText", "Section", "find_term", "review_text"]

BODY = "body"
_IN_BODY = frozenset(
    ("body", "text", "cells", "formulas", "sheet-name", "field", "textbox", "tracked-deletion")
)


@dataclass(frozen=True)
class Section:
    """Where the texts of one part of the file start."""

    start: int
    part: str


@dataclass(frozen=True)
class Mark:
    """A place that a decision concerns: position, length, and code of the value."""

    start: int
    length: int
    code: str


@dataclass(frozen=True)
class ReviewText:
    text: str = field(repr=False)
    sections: tuple[Section, ...]
    marks: tuple[Mark, ...]


def _units(text: str) -> int:
    """The length of *text* in UTF-16 units."""
    return len(text) + sum(1 for char in text if ord(char) > 0xFFFF)


def review_text(units: Sequence[UnitStart], occurrences: Sequence[Occurrence]) -> ReviewText:
    """The text to show, with a mark on each of the *occurrences* found in the *units*."""
    limits = [*(unit.first for unit in units), len(occurrences)]
    parts: dict[str, list[tuple[UnitStart, Sequence[Occurrence]]]] = {BODY: []}
    for unit, (first, end) in zip(units, pairwise(limits), strict=True):
        found = occurrences[first:end]
        # The names of the styles, for example, are read but interest nobody.
        if found or (unit.names and unit.text.strip()):
            part = BODY if unit.part in _IN_BODY else unit.part
            parts.setdefault(part, []).append((unit, found))
    pieces: list[str] = []
    sections: list[Section] = []
    marks: list[Mark] = []
    position = 0
    for part, texts in parts.items():
        if texts:
            sections.append(Section(position, part))
        for unit, found in texts:
            for item in found:
                start = position + _units(unit.text[: item.start])
                length = _units(unit.text[item.start : item.end])
                marks.append(Mark(start, length, item.code))
            pieces.append(unit.text + "\n")
            position += _units(pieces[-1])
    return ReviewText("".join(pieces), tuple(sections), tuple(marks))


def find_term(term: str, text: str) -> list[tuple[int, int]]:
    """Where *term* stands in the text shown, by the rule that replaces an added term:
    whole words, whatever the case and the accents (FR-06). Positions and lengths.

    Each line is read alone: a term never goes from one paragraph to the next.
    """
    matcher = TermMatcher([(term, 0)])
    places: list[tuple[int, int]] = []
    position = 0
    for line in text.split("\n"):
        for start, end, _ in matcher.find(normalise(line)):
            places.append((position + _units(line[:start]), _units(line[start:end])))
        position += _units(line) + 1
    return places
