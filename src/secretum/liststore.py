# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Loading lists from the data root, with versions and history (FR-10, FR-11, FR-16).

Each list version is identified by the SHA-256 of its bytes. The first time
Secretum sees a version, it keeps a copy in the ``history/`` folder next to the
list and appends a line to ``history/changes.tsv``: date (UTC), macOS user name,
list file, previous version, new version. A list edited by hand is therefore
recorded at the first load after the edit, attributed to the user running Secretum;
``save_list`` records a change made through Secretum at the moment it is made.

History files hold list terms: they are confidential and created with mode 0600 in
folders with mode 0700.
"""

import getpass
import os
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from secretum.config import DataRootLayout
from secretum.detect.lists import (
    Allowlist,
    Denylist,
    ListError,
    ListIssue,
    combine,
    parse_allowlist,
    parse_denylist,
    sha256_hex,
)
from secretum.environment import ensure_private_dir

__all__ = ["LoadedLists", "load_lists", "record_version", "save_list"]

CHANGES_FILE = "changes.tsv"
_CHANGES_HEADER = "date_utc\tuser\tlist\tprevious_sha256\tnew_sha256\n"
ABSENT = "absent"

Clock = Callable[[], datetime]


def _now() -> datetime:
    return datetime.now(UTC)


def _write_private(path: Path, data: bytes) -> None:
    """Write *data* atomically to *path* with mode 0600."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _last_version(changes: Path, list_label: str) -> str:
    if not changes.exists():
        return ABSENT
    last = ABSENT
    for line in changes.read_text(encoding="utf-8").splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) == 5 and fields[2] == list_label:
            last = fields[4]
    return last


def record_version(list_path: Path, list_label: str, data: bytes, user: str, now: datetime) -> str:
    """Archive this version of a list if it is new, and return its SHA-256 (FR-11)."""
    version = sha256_hex(data)
    history = list_path.parent / "history"
    ensure_private_dir(history, "list history folder")
    changes = history / CHANGES_FILE
    previous = _last_version(changes, list_label)
    if previous == version:
        return version
    stamp = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    snapshot = history / f"{list_path.stem}_{stamp}_{version[:12]}{list_path.suffix}"
    if not snapshot.exists():
        _write_private(snapshot, data)
    existing = changes.read_bytes() if changes.exists() else _CHANGES_HEADER.encode()
    line = f"{now.astimezone(UTC).isoformat()}\t{user}\t{list_label}\t{previous}\t{version}\n"
    _write_private(changes, existing + line.encode("utf-8"))
    return version


@dataclass(frozen=True)
class LoadedLists:
    """Combined common and study lists, ready for detection."""

    denylist: Denylist
    allowlist: Allowlist
    warnings: tuple[ListIssue, ...]

    @property
    def versions(self) -> dict[str, str]:
        """List file -> SHA-256, for the run report (FR-11)."""
        return {**self.denylist.versions, **self.allowlist.versions}


def _read(path: Path, label: str, user: str, now: datetime, *, required: bool) -> bytes | None:
    if not path.exists():
        if required:
            raise ListError([ListIssue(label, 0, "list not found")])
        return None
    try:
        data = path.read_bytes()
    except OSError:
        raise ListError([ListIssue(label, 0, "list cannot be read")]) from None
    record_version(path, label, data, user, now)
    return data


def load_lists(
    layout: DataRootLayout,
    study_id: str,
    *,
    user: str | None = None,
    clock: Clock = _now,
) -> LoadedLists:
    """Load and validate the common and study lists (FR-10, FR-16).

    The study denylist is required. Missing common lists, or a missing study
    allowlist, count as empty and are recorded with the version ``absent``.
    """
    user = user or getpass.getuser()
    now = clock()
    denylists: list[Denylist] = []
    allowlists: list[Allowlist] = []
    sources = (
        (layout.denylist(), "common/denylist.txt", False, True),
        (layout.denylist(study_id), f"{study_id}/denylist.txt", True, True),
        (layout.allowlist(), "common/allowlist.txt", False, False),
        (layout.allowlist(study_id), f"{study_id}/allowlist.txt", False, False),
    )
    for path, label, required, is_denylist in sources:
        data = _read(path, label, user, now, required=required)
        if is_denylist:
            denylists.append(
                Denylist((), {label: ABSENT}) if data is None else parse_denylist(data, label)
            )
        else:
            allowlists.append(
                Allowlist((), {label: ABSENT}) if data is None else parse_allowlist(data, label)
            )
    denylist, allowlist, warnings = combine(denylists, allowlists)
    return LoadedLists(denylist, allowlist, tuple(warnings))


def save_list(
    path: Path,
    label: str,
    data: bytes,
    *,
    is_denylist: bool,
    user: str | None = None,
    clock: Clock = _now,
) -> str:
    """Validate and write a new version of a list, keeping the previous one (FR-11).

    The new content is validated first (FR-10, FR-16 for a single list); nothing is
    written if it is refused. Returns the new version.
    """
    if is_denylist:
        combine([parse_denylist(data, label)], [])
    else:
        parse_allowlist(data, label)
    user = user or getpass.getuser()
    now = clock()
    ensure_private_dir(path.parent, "list folder")
    if path.exists():
        record_version(path, label, path.read_bytes(), user, now)
    _write_private(path, data)
    return record_version(path, label, data, user, now)
