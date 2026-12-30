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
from secretum.storage import atomic_write_bytes, sync_dir

__all__ = [
    "RUN_ID",
    "RunInfo",
    "RunInfoError",
    "create_run",
    "next_run_id",
    "output_name",
    "read_run_info",
    "write_run_info",
]

RUN_ID = re.compile(r"(\d{4}-\d{2}-\d{2})_R(\d{4})")
RUN_INFO = "run.json"


RESERVED = "run-numbers"
"""Folder of the data root where each run number is reserved once, for good."""


def _existing_numbers(layout: DataRootLayout) -> list[int]:
    numbers: list[int] = []
    if not layout.root.is_dir():
        return numbers
    for runs in layout.root.glob("*/runs"):
        for run in runs.iterdir():
            match = RUN_ID.fullmatch(run.name)
            if match:
                numbers.append(int(match[2]))
    reserved = layout.root / RESERVED
    if reserved.is_dir():
        numbers.extend(
            int(p.name[1:]) for p in reserved.iterdir() if re.fullmatch(r"R\d{4}", p.name)
        )
    return numbers


def next_run_id(layout: DataRootLayout, today: date) -> str:
    """The next run ID not used nor reserved so far (it may still be taken meanwhile)."""
    number = max(_existing_numbers(layout), default=0) + 1
    if number > 9999:
        raise EnvironmentRefused(
            "no run number left in this data root; archive it and start a new data root"
        )
    return f"{today.isoformat()}_R{number:04d}"


def _reserve(layout: DataRootLayout, run_id: str) -> bool:
    """Reserve the number of *run_id* for the whole data root; False if already taken.

    The marker is created with O_EXCL, so two runs started at the same time in two
    studies cannot get the same number, and it is never deleted, so a purged run
    does not free its number.
    """
    reserved = layout.root / RESERVED
    ensure_private_dir(reserved, "run numbers folder")
    marker = reserved / run_id.rsplit("_", 1)[1]
    try:
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(run_id + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    sync_dir(reserved)
    return True


def create_run(layout: DataRootLayout, study: str, today: date) -> tuple[str, Path]:
    """Create the folder of a new run and return its ID and path."""
    runs = layout.runs(study)
    restrict_to_owner(layout.study(study))
    ensure_private_dir(layout.study(study), "study folder")
    ensure_private_dir(runs, "runs folder")
    for _ in range(100):
        run_id = next_run_id(layout, today)
        if not _reserve(layout, run_id):
            continue
        path = layout.run(study, run_id)
        path.mkdir(mode=0o700)
        os.chmod(path, 0o700)
        return run_id, path
    raise EnvironmentRefused("a run folder cannot be created")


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
