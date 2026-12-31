# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Durable file writes and folder identity, kept apart from the processing code (TR-04).

On POSIX systems a folder is checked through an open descriptor, walking its real
parent chain, so that case- or normalisation-insensitive names, firmlinks and
symbolic links cannot hide where it is, and a new file is written through that
same descriptor. Elsewhere a portable fallback compares folders by identity
(``os.path.samefile``) along the resolved path.

A folder can be flushed to disk only on POSIX systems: there ``fsync`` on the
folder makes a new or renamed entry survive a power loss. Elsewhere the flush of
the folder is skipped; the file itself is always flushed.
"""

import errno
import os
import sys
import tempfile
from pathlib import Path

__all__ = [
    "InsideForbiddenFolder",
    "atomic_write_bytes",
    "is_inside",
    "lock_file",
    "make_private_dirs",
    "sync_dir",
    "write_new_bytes",
]

_POSIX = os.name == "posix" and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")


class InsideForbiddenFolder(Exception):
    """The destination folder is, or lies inside, a folder that must not receive it."""


def sync_dir(path: Path) -> None:
    """Flush a folder's entries to disk (POSIX only; a no-op elsewhere)."""
    if os.name != "posix":
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def lock_file(fd: int) -> None:
    """Wait for, then hold, the exclusive lock of an open file until it is closed."""
    if sys.platform == "win32":  # pragma: no cover - port planned (TR-04)
        import msvcrt

        msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX)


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


def _identity(stat: os.stat_result) -> tuple[int, int]:
    return stat.st_dev, stat.st_ino


def _fd_inside(dir_fd: int, ancestor: tuple[int, int]) -> bool:
    current = os.dup(dir_fd)
    try:
        while True:
            here = _identity(os.fstat(current))
            if here == ancestor:
                return True
            parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=current)
            os.close(current)
            current = parent
            if _identity(os.fstat(current)) == here:  # reached the root
                return False
    finally:
        os.close(current)


def is_inside(directory: Path, ancestor: Path) -> bool:
    """Whether the existing *directory* is *ancestor* or lies below it, by identity."""
    if not ancestor.exists():
        return False
    if _POSIX:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            return _fd_inside(fd, _identity(os.stat(ancestor)))
        finally:
            os.close(fd)
    resolved = directory.resolve(strict=True)
    return any(os.path.samefile(p, ancestor) for p in (resolved, *resolved.parents))


def make_private_dirs(directory: Path) -> None:
    """Create *directory* and any missing parent, each with mode 0700."""
    missing: list[Path] = []
    for candidate in (directory, *directory.parents):
        if candidate.exists():
            break
        missing.append(candidate)
    for candidate in reversed(missing):
        candidate.mkdir(mode=0o700, exist_ok=True)


_NO_HARD_LINKS = {errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV, errno.EMLINK}


def _write_exclusive(dir_fd: int, name: str, data: bytes) -> None:
    """Fallback without hard links: create the final name exclusively and write it.

    Not atomic: if writing fails, the partial file is removed before the error goes on.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(name, flags, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        os.unlink(name, dir_fd=dir_fd)
        raise


def write_new_bytes(
    directory: Path, name: str, data: bytes, *, forbidden: Path | None = None
) -> None:
    """Write ``directory/name`` whole or not at all (mode 0600); never replace a file.

    Raises :class:`InsideForbiddenFolder` if *directory* is or lies inside
    *forbidden*, checked on the folder actually written to, and
    :class:`FileExistsError` if the file exists.
    """
    if not _POSIX:
        if forbidden is not None and is_inside(directory, forbidden):
            raise InsideForbiddenFolder()
        fd, temporary = tempfile.mkstemp(dir=directory, prefix=".tmp-", suffix=".part")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, directory / name)  # refuses an existing file
        finally:
            Path(temporary).unlink(missing_ok=True)
        return
    dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if forbidden is not None and forbidden.exists():
            if _fd_inside(dir_fd, _identity(os.stat(forbidden))):
                raise InsideForbiddenFolder()
        temporary = f".{name}.{os.getpid()}.partial"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(temporary, flags, 0o600, dir_fd=dir_fd)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(
                    temporary, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd, follow_symlinks=False
                )
            except OSError as error:
                if error.errno not in _NO_HARD_LINKS:
                    raise
                _write_exclusive(dir_fd, name, data)  # e.g. exFAT or a network share
        finally:
            os.unlink(temporary, dir_fd=dir_fd)
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
