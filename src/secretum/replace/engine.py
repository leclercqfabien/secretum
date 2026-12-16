# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Replacement of detected spans by codes (FR-20, FR-25).

These are pure functions on text. Format readers and writers (Word, Excel, CSV)
give each piece of text to :func:`replace_text` with the run's :class:`CodeBook`,
so that a value keeps its code in every part of the file.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from secretum.detect.matching import Detection
from secretum.replace.mapping import CodeBook

__all__ = [
    "CODE_LIKE",
    "Replacement",
    "SourceHasCodes",
    "apply_replacements",
    "contains_code_like",
    "plan_replacements",
    "replace_text",
]

CODE_LIKE = re.compile(r"\{[A-Z]+(?:_[0-9]+)?\}")
"""Any string with the shape of FR-21, whatever its category or number of digits."""


class SourceHasCodes(Exception):
    """The source already holds code-like strings; restore would be ambiguous (FR-25)."""

    def __init__(self) -> None:
        super().__init__(
            "the source file already contains strings shaped like Secretum codes; "
            "the run is stopped because restore would be ambiguous (FR-25)"
        )


def contains_code_like(text: str) -> bool:
    """True if *text* holds a string that follows the code syntax (FR-25)."""
    return CODE_LIKE.search(text) is not None


@dataclass(frozen=True)
class Replacement:
    """The span ``[start, end)`` of a text is to be replaced by *code*."""

    start: int
    end: int
    code: str


def plan_replacements(
    text: str, detections: Sequence[Detection], book: CodeBook
) -> list[Replacement]:
    """The code of every detection of *text*, in order of position.

    Codes are assigned in order of position, so the result depends only on the
    text and the detections (FR-49). Overlapping detections are an error: they are
    resolved before replacement (FR-70). Format writers that cannot rebuild a text
    as one string (Word runs, FR-51) apply the replacements themselves.
    """
    ordered = sorted(detections, key=lambda d: (d.start, d.end))
    replacements: list[Replacement] = []
    position = 0
    for detection in ordered:
        if not 0 <= detection.start < detection.end <= len(text):
            raise ValueError("detection outside the text")
        if detection.start < position:
            raise ValueError("overlapping detections must be resolved before replacement")
        code = book.code_for(text[detection.start : detection.end], detection.category)
        if detection.code is not None and code != detection.code:
            # A denylist detection always gets its denylist code (FR-17).
            raise ValueError("denylist detection does not match the code book")
        book.note(text, detection.start, detection.end, detection.category, detection.method, code)
        replacements.append(Replacement(detection.start, detection.end, code))
        position = detection.end
    return replacements


def apply_replacements(text: str, replacements: Sequence[Replacement]) -> str:
    """*text* with each replacement made; replacements are ordered and disjoint."""
    pieces: list[str] = []
    position = 0
    for replacement in replacements:
        if replacement.start < position or replacement.end > len(text):
            raise ValueError("replacements must be ordered, disjoint and inside the text")
        pieces.append(text[position : replacement.start])
        pieces.append(replacement.code)
        position = replacement.end
    pieces.append(text[position:])
    return "".join(pieces)


def replace_text(text: str, detections: Sequence[Detection], book: CodeBook) -> str:
    """Replace every detection of *text* by its code (see :func:`plan_replacements`)."""
    return apply_replacements(text, plan_replacements(text, detections, book))
