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

from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.normalise import NormalisedText, normalise, normalise_term

__all__ = [
    "ACCEPTED_METHOD",
    "ADDED_METHOD",
    "MIN_EVERYWHERE",
    "AllowlistResult",
    "Detection",
    "TermMatcher",
    "allowlist_matcher",
    "apply_allowlist",
    "denylist_matcher",
    "detect_denylist",
    "searched_everywhere",
]

DENYLIST_METHOD = "denylist"
ADDED_METHOD = "review:added"
"""Method of a term added in the review file (FR-40)."""
ACCEPTED_METHOD = "review:accepted"
"""Method of an occurrence of a value accepted in the review file (FR-40)."""
ALLOWLIST_CUT = "allowlist-cut"
"""Suffix of the method of a named-entity span cut by the allowlist (FR-05)."""
MIN_EVERYWHERE = 4
"""An accepted value with fewer letters or digits is replaced only where it was
detected, not at every occurrence (FR-40, anomaly #37)."""


def searched_everywhere(value: str) -> bool:
    """True when an accepted *value* is replaced at every occurrence (FR-40)."""
    return sum(c.isalnum() for c in value) >= MIN_EVERYWHERE


_WORD = re.compile(r"[^\W\d_]{2,}")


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


def denylist_matcher(denylist: Denylist) -> TermMatcher:
    """The matcher of every form of *denylist*, to build once for many texts."""
    return TermMatcher(
        (form, index) for index, entry in enumerate(denylist.entries) for form in entry.forms
    )


def allowlist_matcher(allowlist: Allowlist) -> TermMatcher:
    """The matcher of every term of *allowlist*, to build once for many texts."""
    return TermMatcher((term, 0) for term in allowlist.terms)


def detect_denylist(
    text: str, denylist: Denylist, matcher: TermMatcher | None = None
) -> list[Detection]:
    """Every occurrence of every denylist form in *text* (FR-03, FR-06)."""
    entries = denylist.entries
    matches = (matcher or denylist_matcher(denylist)).find(normalise(text))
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


def _allowlist_cut(
    text: str, detection: Detection, allowed: Sequence[tuple[int, int]]
) -> list[Detection]:
    """Parts of a named-entity *detection* outside the allowlisted spans (FR-05).

    Each part is trimmed to letters and digits, and kept only if it still holds a
    word of at least two letters (decision of 16/12/2026, anomaly #20).
    """
    pieces = [(detection.start, detection.end)]
    for a_start, a_end in allowed:
        cut: list[tuple[int, int]] = []
        for start, end in pieces:
            if start < a_end and a_start < end:
                cut += [(start, min(end, a_start)), (max(start, a_end), end)]
            else:
                cut.append((start, end))
        pieces = [(start, end) for start, end in cut if start < end]
    parts: list[Detection] = []
    for start, end in pieces:
        while start < end and not text[start].isalnum():
            start += 1
        while end > start and not text[end - 1].isalnum():
            end -= 1
        if _WORD.search(text, start, end):
            method = f"{detection.method}:{ALLOWLIST_CUT}"
            parts.append(Detection(start, end, detection.category, method))
    return parts


def apply_allowlist(
    text: str,
    detections: Sequence[Detection],
    allowlist: Allowlist,
    matcher: TermMatcher | None = None,
) -> AllowlistResult:
    """Apply the allowlist after detection (FR-05).

    A detection by a pattern or by Presidio that lies inside an occurrence of an
    allowlisted term is excluded. A Presidio detection that overlaps an
    allowlisted term without lying inside it is cut: the allowlisted part stays in
    clear text, and each remaining part that still holds a word of two letters or
    more is kept (decision of 16/12/2026). A pattern detection that only overlaps
    is kept whole. A denylist detection is always kept; if it lies inside an
    allowlisted term, it is also reported as a conflict.
    """
    matcher = matcher or allowlist_matcher(allowlist)
    allowed = [(start, end) for start, end, _ in matcher.find(normalise(text))]

    def inside(detection: Detection) -> bool:
        return any(start <= detection.start and detection.end <= end for start, end in allowed)

    def overlapping(detection: Detection) -> list[tuple[int, int]]:
        return [(s, e) for s, e in allowed if s < detection.end and detection.start < e]

    kept: list[Detection] = []
    excluded: list[Detection] = []
    conflicts: list[Detection] = []
    for detection in detections:
        if detection.from_denylist:
            kept.append(detection)
            if inside(detection):
                conflicts.append(detection)
        elif inside(detection):
            excluded.append(detection)
        elif detection.method.startswith(("presidio:", "rule:")) and (
            spans := overlapping(detection)
        ):
            excluded.append(detection)
            kept.extend(_allowlist_cut(text, detection, spans))
        else:
            kept.append(detection)
    return AllowlistResult(tuple(kept), tuple(excluded), tuple(conflicts))
