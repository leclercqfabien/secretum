# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Journal of operations, ``logs/secretum.log`` in the data root (FR-43).

One JSON object per line: UTC time, user name, operation, run ID (when there is
one), result and Secretum's own fixed message. The log never holds an original
value (SR-04): no file name, no study name, no detected text. Each line is
appended and flushed to disk at once; the file has mode 0600 in a 0700 folder.
A log that is a link, not a regular file or not owned by the user is refused;
a log with broader permissions is set back to 0600.
"""

import getpass
import json
import os
import stat
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from secretum.environment import EnvironmentRefused, ensure_private_dir
from secretum.storage import sync_dir

__all__ = ["LOG_NAME", "LogEntry", "append_entry", "read_entries", "system_user"]

LOG_NAME = "secretum.log"


@dataclass(frozen=True)
class LogEntry:
    time: str
    user: str
    operation: str
    run_id: str | None
    result: str
    message: str


# POSIX-only calls are looked up at run time, so that the module still imports on
# other systems (TR-04); macOS and Linux always have them.
_NOFOLLOW: int = getattr(os, "O_NOFOLLOW", 0)


def system_user() -> str:
    """The account that runs Secretum, from the system, not from USER or LOGNAME."""
    getuid = getattr(os, "getuid", None)
    if getuid is None:  # not POSIX: the system's own account name
        try:
            return getpass.getuser()
        except (KeyError, OSError):
            return "unknown"
    try:
        import pwd

        return pwd.getpwuid(getuid()).pw_name
    except (ImportError, KeyError, OSError):
        return f"uid {getuid()}"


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
        user=system_user(),
        operation=operation,
        run_id=run_id,
        result=result,
        message=message,
    )
    ensure_private_dir(logs, "logs folder")
    path = logs / LOG_NAME
    created = not path.exists()
    line = json.dumps(asdict(entry), ensure_ascii=False, sort_keys=True) + "\n"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | _NOFOLLOW, 0o600)
    except OSError:
        raise EnvironmentRefused("the log cannot be opened (a link or not writable)") from None
    try:
        info = os.fstat(fd)
        getuid = getattr(os, "getuid", None)
        owned = getuid is None or info.st_uid == getuid()
        if not stat.S_ISREG(info.st_mode) or not owned:
            raise EnvironmentRefused("the log is not a regular file owned by the user")
        fchmod = getattr(os, "fchmod", None)
        if fchmod is not None and stat.S_IMODE(info.st_mode) != 0o600:
            fchmod(fd, 0o600)
    except BaseException:
        os.close(fd)
        raise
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
    try:
        return [
            LogEntry(**json.loads(line))
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    except (OSError, UnicodeDecodeError, ValueError, TypeError):
        # The message quotes nothing from the file (SR-04).
        raise EnvironmentRefused("the log file cannot be read or is malformed") from None
