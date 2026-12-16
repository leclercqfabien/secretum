# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Durable file writes, kept apart from the processing code (TR-04).

A folder can be flushed to disk only on POSIX systems: there ``fsync`` on the
folder makes a new or renamed entry survive a power loss. Elsewhere the flush of
the folder is skipped; the file itself is always flushed.
"""

import os
import tempfile
from pathlib import Path

__all__ = ["atomic_write_bytes", "sync_dir"]


def sync_dir(path: Path) -> None:
    """Flush a folder's entries to disk (POSIX only; a no-op elsewhere)."""
    if os.name != "posix":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write_bytes(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Write *path* whole or not at all, with *mode*, and flush it and its folder.

    The data go to a temporary file in the same folder, which is flushed and then
    renamed over *path*. On any failure the temporary file is removed and *path*
    is left as it was.
    """
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    sync_dir(path.parent)
