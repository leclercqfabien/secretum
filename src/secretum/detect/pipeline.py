# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection pipeline (FR-04, FR-05, FR-07, FR-08, FR-70).

1. Denylist (FR-03), regular expressions (FR-01, FR-02, FR-67 to FR-69) and named
   entity recognition (FR-01) run on the same text.
2. The allowlist excludes pattern and NER detections inside allowlisted terms;
   denylist detections are kept and conflicts reported (FR-05).
3. Overlaps are resolved (FR-70): the longest span wins; at equal length, the
   denylist wins; then the earliest start, then the method name, so that the result
   is the same at every execution (FR-08).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.matching import Detection, apply_allowlist, detect_denylist
from secretum.detect.patterns import detect_patterns, detect_possible_rpps, participant_regex

__all__ = ["DetectionResult", "Detector", "NerBackend", "resolve_overlaps"]


class NerBackend(Protocol):
    """Named entity recognition (Presidio in v1.0)."""

    def detect(self, text: str) -> list[Detection]: ...


@dataclass(frozen=True)
class DetectionResult:
    """Detections to replace, and what was set aside, for the review file and report."""

    detections: tuple[Detection, ...]
    excluded_by_allowlist: tuple[Detection, ...]
    allowlist_conflicts: tuple[Detection, ...]
    overlapped: tuple[Detection, ...]
    signals: tuple[Detection, ...] = ()
    """Values to check by hand, never replaced (possible RPPS numbers, FR-68)."""


def _priority(detection: Detection) -> tuple[int, int, int, str]:
    return (
        -(detection.end - detection.start),
        0 if detection.from_denylist else 1,
        detection.start,
        detection.method,
    )


def _remainders(detection: Detection, kept: Sequence[Detection], text: str) -> list[Detection]:
    """Parts of *detection* that no kept span covers, trimmed; each needs a letter or digit."""
    pieces = [(detection.start, detection.end)]
    for k in kept:
        cut: list[tuple[int, int]] = []
        for start, end in pieces:
            if start < k.end and k.start < end:
                cut += [(start, min(end, k.start)), (max(start, k.end), end)]
            else:
                cut.append((start, end))
        pieces = [(start, end) for start, end in cut if start < end]
    found: list[Detection] = []
    for start, end in pieces:
        while start < end and not text[start].isalnum():
            start += 1
        while end > start and not text[end - 1].isalnum():
            end -= 1
        if start < end:
            method = f"{detection.method}:remainder"
            found.append(Detection(start, end, detection.category, method))
    return found


def resolve_overlaps(
    detections: Sequence[Detection], text: str | None = None
) -> tuple[tuple[Detection, ...], tuple[Detection, ...]]:
    """Keep non-overlapping detections by FR-70 priority; return (kept, dropped).

    With *text*, the part of a partly overlapped detection that no kept span covers
    is kept as a detection of its own (method ``…:remainder``).
    """
    kept: list[Detection] = []
    dropped: list[Detection] = []
    for detection in sorted(set(detections), key=_priority):
        if any(detection.start < k.end and k.start < detection.end for k in kept):
            dropped.append(detection)
        else:
            kept.append(detection)
    # A partly overlapped detection is not lost: the part that no kept span covers
    # is replaced on its own, so no fragment of it stays in clear text.
    if text is not None:
        for detection in sorted(dropped, key=_priority):
            kept.extend(_remainders(detection, kept, text))
    return (
        tuple(sorted(kept, key=lambda d: (d.start, d.end))),
        tuple(sorted(dropped, key=lambda d: (d.start, d.end, d.method))),
    )


class Detector:
    """Everything needed to detect values in the texts of one run."""

    def __init__(
        self,
        denylist: Denylist,
        allowlist: Allowlist,
        *,
        participant_pattern: str | None = None,
        ner: NerBackend | None = None,
    ) -> None:
        self.denylist = denylist
        self.allowlist = allowlist
        self.participant: re.Pattern[str] | None = (
            participant_regex(participant_pattern) if participant_pattern else None
        )
        self.ner = ner

    @property
    def participant_pattern_defined(self) -> bool:
        """False when the study defines no participant pattern (reported, FR-67)."""
        return self.participant is not None

    def detect(self, text: str) -> DetectionResult:
        found = detect_denylist(text, self.denylist)
        found += detect_patterns(text, self.participant)
        if self.ner is not None:
            found += self.ner.detect(text)
        allowed = apply_allowlist(text, found, self.allowlist)
        kept, overlapped = resolve_overlaps(allowed.kept, text)
        signals = tuple(
            d
            for d in detect_possible_rpps(text)
            if not any(d.start < k.end and k.start < d.end for k in kept)
        )
        return DetectionResult(kept, allowed.excluded, allowed.conflicts, overlapped, signals)
