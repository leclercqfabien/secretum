# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Replay for anomaly #57: the run ID in an exported file name and the check.

For every STUDY-99 source, the exported name (stem neutralised like the content,
FR-62) gets a run ID for each day of a year. The new detection of the check
(FR-41 a) reads each name as before the fix (run ID included) and as after it.
Prints counts only: no name, no value.

Run with ``uv run python -m tests.support.name_run_id_replay``.
"""

import datetime
import sys

from secretum.check import _name_for_detection
from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.pipeline import Detector
from secretum.neutralise import neutralise_name
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT

DAYS = 366
FIRST_DAY = datetime.date(2026, 12, 1)


def _before(name: str) -> str:
    """The name as the check read it before the fix: run ID included."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    return stem.replace("_", " ")


def main() -> None:
    from secretum.detect.presidio import PresidioNer

    lists = FIXTURE_ROOT / "lists"
    denylist, allowlist, _ = combine(
        [parse_denylist((lists / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
        [parse_allowlist((lists / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
    )
    detector = Detector(denylist, allowlist, participant_pattern="202-NN-NNN", ner=PresidioNer())
    sources = sorted(p.name for p in (FIXTURE_ROOT / "source").iterdir() if p.is_file())
    names = sorted({neutralise_name(s, detector, CodeBook(denylist)) for s in sources})
    days = [FIRST_DAY + datetime.timedelta(days=d) for d in range(DAYS)]
    plain = sum(1 for n in names if detector.detect(_before(n)).detections)
    before = after = 0
    failing_days: set[datetime.date] = set()
    for name in names:
        stem, suffix = name.rsplit(".", 1)
        for day in days:
            exported = f"{stem}.{day.isoformat()}_R0001.{suffix}"
            if detector.detect(_before(exported)).detections:
                before += 1
                failing_days.add(day)
            if detector.detect(_name_for_detection(exported)).detections:
                after += 1
    sys.stdout.write(
        f"Exported names: {len(names)}; days: {len(days)}; checks: {len(names) * len(days)}\n"
        f"Names with a detection without a run ID: {plain}\n"
        f"Before the fix: {before} names with a detection, on {len(failing_days)} days\n"
        f"After the fix: {after} names with a detection\n"
    )


if __name__ == "__main__":
    main()
