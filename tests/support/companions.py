# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection measurement on the companion documents of the four studies (TR-10, TR-11).

Each document is read with the lists of its study, as in the daily use of Secretum.
These documents revealed DEV-2026-012: once it is corrected, their result shows that the
correction works on them, and is no longer an unbiased measurement of the detection.

Run ``uv run python -m tests.support.companions`` to print the Markdown report. All
values are fictitious.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

from secretum.detect.pipeline import NerBackend
from tests.support.measure import Tally, versions
from tests.support.new_study import FIXTURES, Case, Result, measure_new_study, render
from tests.support.study99 import GroundTruth, load_ground_truth, source_files

PATTERNS = {
    "study99": "202-NN-NNN",
    "ortolan": "301-NN-NNN",
    "calanque": "304-NN-NNN",
    "marjolaine": "305-NN-NNN",
}


@dataclass(frozen=True)
class CompanionCase(Case):
    @property
    def source(self) -> Path:
        return FIXTURES / self.study / "companion" / "source" / self.file

    @property
    def truth(self) -> GroundTruth:
        folder = FIXTURES / self.study / "companion" / "expected"
        return load_ground_truth(folder / f"{self.file}.json")


def companion_cases(study: str) -> list[CompanionCase]:
    names = source_files(FIXTURES / study / "companion")
    return [CompanionCase(study, name, PATTERNS[study]) for name in names]


def measure_companions(study: str, ner: NerBackend | None) -> dict[str, Result]:
    return {
        f"{study}/{case.file}": measure_new_study(case, ner, lists=case.lists())
        for case in companion_cases(study)
    }


def totals(results: dict[str, Result]) -> dict[str, Tally]:
    found: dict[str, Tally] = {}
    for result in results.values():
        for category, tally in result.categories.items():
            total = found.setdefault(category, Tally())
            total.expected += tally.expected
            total.missed += tally.missed
    return found


if __name__ == "__main__":
    from secretum.detect.presidio import PresidioNer

    model = PresidioNer()
    measured = {k: v for study in PATTERNS for k, v in measure_companions(study, model).items()}
    lines = ["| Category | Expected | Found | Rate |", "| --- | --- | --- | --- |"]
    for name, t in sorted(totals(measured).items()):
        lines.append(f"| {name} | {t.expected} | {t.found} | {100 * t.rate:.1f} % |")
    sys.stdout.write("\n".join(lines) + "\n\n" + render(measured, versions()))
