# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Journal of operations, ``logs/secretum.log`` in the data root (FR-43).

One JSON object per line: UTC time, user name, operation, run ID (when there is
one), result and Secretum's own fixed message. The log never holds an original
value (SR-04): no file name, no study name, no detected text. Each line is
appended and flushed to disk at once; the file has mode 0600 in a 0700 folder.
"""

import getpass
import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from secretum.environment import ensure_private_dir
from secretum.storage import sync_dir

__all__ = ["LOG_NAME", "LogEntry", "append_entry", "read_entries"]

LOG_NAME = "secretum.log"


@dataclass(frozen=True)
class LogEntry:
    time: str
    user: str
    operation: str
    run_id: str | None
    result: str
    message: str


def _user() -> str:
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return "unknown"


def append_entry(
    logs: Path,
    operation: str,
    result: str,
    message: str,
    run_id: str | None = None,
    now: datetime | None = None,
) -> LogEntry:
    """Append one entry to the log in the folder *logs* and return it."""
    entry = LogEntry(
        time=(now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds"),
        user=_user(),
        operation=operation,
        run_id=run_id,
        result=result,
        message=message,
    )
    ensure_private_dir(logs, "logs folder")
    path = logs / LOG_NAME
    created = not path.exists()
    line = json.dumps(asdict(entry), ensure_ascii=False, sort_keys=True) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())
    if created:
        sync_dir(logs)
    return entry


def read_entries(logs: Path) -> list[LogEntry]:
    """Entries of the log, oldest first (empty if there is no log yet)."""
    path = logs / LOG_NAME
    if not path.exists():
        return []
    return [
        LogEntry(**json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
