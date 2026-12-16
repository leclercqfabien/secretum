# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Denylist detection and allowlist exclusion (FR-03, FR-05, FR-06, FR-17).

Matching runs on the normalised text (:mod:`secretum.detect.normalise`) and
respects word boundaries: a term is not found inside a longer word. Where several
forms match at the same place, the longest wins. A denylist match always carries
the code fixed by the denylist, so the same term gets the same code in every run
of the study (FR-17).
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from secretum.detect.lists import Allowlist, Denylist, DenylistEntry
from secretum.detect.normalise import NormalisedText, normalise, normalise_term

__all__ = [
    "ADDED_METHOD",
    "AllowlistResult",
    "Detection",
    "TermMatcher",
    "apply_allowlist",
    "detect_denylist",
]

DENYLIST_METHOD = "denylist"
ADDED_METHOD = "review:added"
"""Method of a term added in the review file (FR-40)."""


@dataclass(frozen=True)
class Detection:
    """A span of the original text to replace.

    ``method`` is ``denylist``, ``pattern:<name>`` or ``presidio:<entity>`` (FR-07).
    ``code`` is set for denylist detections only.
    """

    start: int
    end: int
    category: str
    method: str
    code: str | None = None

    @property
    def from_denylist(self) -> bool:
        return self.method == DENYLIST_METHOD


class TermMatcher:
    """Find whole-word occurrences of normalised terms in a text."""

    def __init__(self, forms: Iterable[tuple[str, int]]) -> None:
        """*forms* are (term, key) pairs; a match reports the key of its term."""
        by_form: dict[str, int] = {}
        for term, key in forms:
            by_form.setdefault(normalise_term(term), key)
        self._keys = by_form
        ordered = sorted(by_form, key=lambda form: (-len(form), form))
        if ordered:
            alternation = "|".join(re.escape(form) for form in ordered)
            self._pattern: re.Pattern[str] | None = re.compile(rf"(?<!\w)(?:{alternation})(?!\w)")
        else:
            self._pattern = None

    def find(self, text: NormalisedText) -> list[tuple[int, int, int]]:
        """Return (start, end, key) of each match, in original text positions."""
        if self._pattern is None:
            return []
        found: list[tuple[int, int, int]] = []
        for match in self._pattern.finditer(text.text):
            start, end = text.span(match.start(), match.end())
            found.append((start, end, self._keys[match.group(0)]))
        return found


def _denylist_matcher(entries: Sequence[DenylistEntry]) -> TermMatcher:
    return TermMatcher((form, index) for index, entry in enumerate(entries) for form in entry.forms)


def detect_denylist(text: str, denylist: Denylist) -> list[Detection]:
    """Every occurrence of every denylist form in *text* (FR-03, FR-06)."""
    entries = denylist.entries
    matches = _denylist_matcher(entries).find(normalise(text))
    return [
        Detection(start, end, entries[key].category, DENYLIST_METHOD, entries[key].code)
        for start, end, key in matches
    ]


@dataclass(frozen=True)
class AllowlistResult:
    """Detections kept, detections excluded by the allowlist, and conflicts."""

    kept: tuple[Detection, ...]
    excluded: tuple[Detection, ...]
    conflicts: tuple[Detection, ...]
    """Denylist detections inside an allowlisted span: kept, and reported (FR-05)."""


def apply_allowlist(
    text: str, detections: Sequence[Detection], allowlist: Allowlist
) -> AllowlistResult:
    """Apply the allowlist after detection (FR-05).

    A detection by a pattern or by Presidio that lies inside an occurrence of an
    allowlisted term is excluded. A denylist detection is always kept; if it lies
    inside an allowlisted term, it is also reported as a conflict.
    """
    matcher = TermMatcher((term, 0) for term in allowlist.terms)
    allowed = [(start, end) for start, end, _ in matcher.find(normalise(text))]

    def inside(detection: Detection) -> bool:
        return any(start <= detection.start and detection.end <= end for start, end in allowed)

    kept: list[Detection] = []
    excluded: list[Detection] = []
    conflicts: list[Detection] = []
    for detection in detections:
        if not inside(detection):
            kept.append(detection)
        elif detection.from_denylist:
            kept.append(detection)
            conflicts.append(detection)
        else:
            excluded.append(detection)
    return AllowlistResult(tuple(kept), tuple(excluded), tuple(conflicts))
