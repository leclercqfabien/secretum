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
from secretum.detect.patterns import detect_patterns, participant_regex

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


def _priority(detection: Detection) -> tuple[int, int, int, str]:
    return (
        -(detection.end - detection.start),
        0 if detection.from_denylist else 1,
        detection.start,
        detection.method,
    )


def resolve_overlaps(
    detections: Sequence[Detection],
) -> tuple[tuple[Detection, ...], tuple[Detection, ...]]:
    """Keep non-overlapping detections by FR-70 priority; return (kept, dropped)."""
    kept: list[Detection] = []
    dropped: list[Detection] = []
    for detection in sorted(set(detections), key=_priority):
        if any(detection.start < k.end and k.start < detection.end for k in kept):
            dropped.append(detection)
        else:
            kept.append(detection)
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
        kept, overlapped = resolve_overlaps(allowed.kept)
        return DetectionResult(kept, allowed.excluded, allowed.conflicts, overlapped)
