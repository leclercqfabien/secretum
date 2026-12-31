# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Runs: identifiers, folders and metadata (FR-22, FR-62, SR-01).

A run ID has the form ``YYYY-MM-DD_Rnnnn``. The number follows the highest number
used in any study of the data root, so that a run ID alone names one run. The run
folder ``<STUDY>/runs/<run ID>/`` is created with mode 0700.

``run.json`` records, without any original value, the run ID, the study, the
SHA-256 of the source file and of the mapping table, and the list versions.
``restore`` compares the mapping table with this hash (SR-01).
"""

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path, PurePath

from secretum import __version__
from secretum.config import DataRootLayout
from secretum.environment import EnvironmentRefused, ensure_private_dir, restrict_to_owner
from secretum.storage import atomic_write_bytes, lock_file, sync_dir

__all__ = [
    "RUN_ID",
    "RunInfo",
    "RunInfoError",
    "create_run",
    "output_name",
    "read_run_info",
    "write_run_info",
]

RUN_ID = re.compile(r"(\d{4}-\d{2}-\d{2})_R(\d{4})")
RUN_INFO = "run.json"
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)

COUNTER = ".last-run"
"""File of the data root with the highest run number ever given; hidden in the Finder."""
FORMER_MARKERS = "run-numbers"
"""Folder used until 0.1.0b2, with one small file per number. Its numbers are
taken over by the counter, then it is removed."""
_MARKER = re.compile(r"R(\d{4})")


def _numbers_in_use(layout: DataRootLayout) -> list[int]:
    """The numbers of the run folders and of the former markers."""
    names = [run.name for runs in layout.root.glob("*/runs") for run in runs.iterdir()]
    numbers = [int(match[2]) for name in names if (match := RUN_ID.fullmatch(name))]
    former = layout.root / FORMER_MARKERS
    if former.is_dir():
        numbers += [int(m[1]) for p in former.iterdir() if (m := _MARKER.fullmatch(p.name))]
    return numbers


def _remove_former_markers(layout: DataRootLayout) -> None:
    """Remove the former folder once its numbers are in the counter; anything else that
    it may hold is left alone, with the folder."""
    former = layout.root / FORMER_MARKERS
    if former.is_symlink() or not former.is_dir():
        return
    try:
        for marker in former.iterdir():
            if _MARKER.fullmatch(marker.name):
                marker.unlink()
        former.rmdir()
    except OSError:
        return  # harmless: the counter alone decides, and the next run tries again


def _next_number(layout: DataRootLayout) -> int:
    """Take the next run number of the data root, for good.

    The counter is read and written under a lock: two runs started at the same time in
    two studies get two numbers. It never goes down, so a purged run does not free its
    number, and a number still in use is never given even if the counter is lost.
    """
    try:
        fd = os.open(layout.root / COUNTER, os.O_RDWR | os.O_CREAT | _NOFOLLOW, 0o600)
    except OSError:
        raise EnvironmentRefused("the counter of the runs cannot be opened") from None
    with os.fdopen(fd, "r+b") as handle:
        lock_file(fd)  # released when the file is closed, even after a crash
        content = handle.read(64)
        if content and not re.fullmatch(rb"\d{4}\n", content):
            raise EnvironmentRefused(
                f"the counter of the runs, {COUNTER} in the data root, is damaged: write the"
                " highest run number in it, on four digits"
            )
        number = max([int(content or b"0"), *_numbers_in_use(layout)]) + 1
        if number > 9999:
            raise EnvironmentRefused(
                "no run number left in this data root; archive it and start a new data root"
            )
        handle.seek(0)
        handle.write(b"%04d\n" % number)  # always the same length: never cut short
        handle.flush()
        os.fsync(fd)
        sync_dir(layout.root)
        _remove_former_markers(layout)
    return number


def create_run(layout: DataRootLayout, study: str, today: date) -> tuple[str, Path]:
    """Create the folder of a new run and return its ID and path."""
    runs = layout.runs(study)
    restrict_to_owner(layout.study(study))
    ensure_private_dir(layout.study(study), "study folder")
    ensure_private_dir(runs, "runs folder")
    run_id = f"{today.isoformat()}_R{_next_number(layout):04d}"
    path = layout.run(study, run_id)
    path.mkdir(mode=0o700)
    os.chmod(path, 0o700)
    return run_id, path


def output_name(neutralised_name: str, run_id: str) -> str:
    """Name of the transformed file: neutralised source name, run ID, extension (FR-62).

    *neutralised_name* is the source file name after replacement by the same rules
    as the content.
    """
    name = PurePath(neutralised_name)
    if name.name != neutralised_name or not name.stem:
        raise ValueError("expected a bare file name")
    return f"{name.stem}.{run_id}{name.suffix}"


@dataclass(frozen=True)
class RunInfo:
    """Metadata of a run. Holds no original value."""

    run_id: str
    study: str
    source_sha256: str
    mapping_sha256: str
    list_versions: dict[str, str] = field(default_factory=dict)
    secretum_version: str = __version__


class RunInfoError(Exception):
    """``run.json`` is missing, unreadable or malformed. The message holds no content."""


def write_run_info(run_dir: Path, info: RunInfo) -> None:
    """Write ``run.json`` (mode 0600), whole or not at all."""
    data = json.dumps(asdict(info), indent=2, sort_keys=True) + "\n"
    atomic_write_bytes(run_dir / RUN_INFO, data.encode("utf-8"))


_TEXT_FIELDS = ("run_id", "study", "source_sha256", "mapping_sha256", "secretum_version")


def read_run_info(run_dir: Path) -> RunInfo:
    """Read ``run.json``, refusing a file that is not exactly a run record."""
    try:
        data = json.loads((run_dir / RUN_INFO).read_bytes().decode("utf-8"))
    except OSError:
        raise RunInfoError("the run information is missing or unreadable") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RunInfoError("the run information is malformed") from None
    versions = data.get("list_versions") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or set(data) != {*_TEXT_FIELDS, "list_versions"}
        or not all(isinstance(data[name], str) for name in _TEXT_FIELDS)
        or not isinstance(versions, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in versions.items())
        or not RUN_ID.fullmatch(data["run_id"])
    ):
        raise RunInfoError("the run information is malformed")
    return RunInfo(**data)
