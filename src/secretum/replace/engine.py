# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Replacement of detected spans by codes (FR-20, FR-25).

These are pure functions on text. Format readers and writers (Word, Excel, CSV)
give each piece of text to :func:`replace_text` with the run's :class:`CodeBook`,
so that a value keeps its code in every part of the file.
"""

import re
from collections.abc import Sequence

from secretum.detect.matching import Detection
from secretum.replace.mapping import CodeBook

__all__ = ["CODE_LIKE", "SourceHasCodes", "contains_code_like", "replace_text"]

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


def replace_text(text: str, detections: Sequence[Detection], book: CodeBook) -> str:
    """Replace every detection of *text* by its code.

    Codes are assigned in order of position, so the result depends only on the
    text and the detections (FR-49). Overlapping detections are an error: they are
    resolved before replacement (FR-70).
    """
    ordered = sorted(detections, key=lambda d: (d.start, d.end))
    pieces: list[str] = []
    position = 0
    for detection in ordered:
        if not 0 <= detection.start < detection.end <= len(text):
            raise ValueError("detection outside the text")
        if detection.start < position:
            raise ValueError("overlapping detections must be resolved before replacement")
        value = text[detection.start : detection.end]
        code = book.code_for(value, detection.category)
        if detection.code is not None and code != detection.code:
            # A denylist detection always gets its denylist code (FR-17).
            raise ValueError("denylist detection does not match the code book")
        pieces.append(text[position : detection.start])
        pieces.append(code)
        position = detection.end
    pieces.append(text[position:])
    return "".join(pieces)
