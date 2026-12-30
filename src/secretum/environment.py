# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Checks run before every command that processes data (SR-02, SR-03, TR-08).

The checks run in this order and stop at the first refusal:

1. the three folders are separate, and the data root is not synchronised by iCloud
   Drive (SR-03);
2. FileVault is on (SR-02, decision Q5: refuse to run);
3. the data root exists, or is created, with mode 0700 and owned by the user, and
   so are its ``common/`` and ``logs/`` folders (SR-02, Appendix B).

Nothing is created before checks 1 and 2 pass. Messages name the setting, never the
path.
"""

import os
import stat
from itertools import permutations
from pathlib import Path

from secretum.config import SETTING_NAMES, Config, DataRootLayout
from secretum.host import Host

__all__ = [
    "EnvironmentRefused",
    "check_folder_layout",
    "ensure_private_dir",
    "prepare",
    "restrict_to_owner",
]

PRIVATE_MODE = 0o700


class EnvironmentRefused(Exception):
    """The configuration or the environment is unsafe. The message quotes no path."""


def _parts(path: Path) -> list[str]:
    # APFS is case-insensitive by default: compare without case, which can only
    # refuse more configurations, never fewer.
    return [part.casefold() for part in path.parts]


def _inside_or_same(inner: Path, outer: Path) -> bool:
    inner_parts, outer_parts = _parts(inner), _parts(outer)
    return inner_parts[: len(outer_parts)] == outer_parts


def check_folder_layout(config: Config, host: Host) -> None:
    """Refuse folders that overlap, or a data root synchronised by iCloud Drive (SR-03)."""
    folders = {key: path.resolve(strict=False) for key, path in config.folders().items()}
    for (key_a, path_a), (key_b, path_b) in permutations(folders.items(), 2):
        if _inside_or_same(path_a, path_b):
            raise EnvironmentRefused(
                f"the {SETTING_NAMES[key_a]} is the same as, or inside, the "
                f"{SETTING_NAMES[key_b]}; the three folders must be separate (SR-03)"
            )
    if host.is_cloud_synchronised(config.data_root):
        raise EnvironmentRefused(
            "the data root is inside a folder synchronised by iCloud Drive (SR-03)"
        )


def ensure_private_dir(path: Path, what: str) -> None:
    """Create *path* with mode 0700, or check that it already has it (SR-02)."""
    if not os.path.lexists(path):
        try:
            path.mkdir(mode=PRIVATE_MODE, parents=True)
            os.chmod(path, PRIVATE_MODE)  # mkdir mode is filtered by the umask
        except OSError:
            raise EnvironmentRefused(f"the {what} cannot be created") from None
    try:
        info = os.lstat(path)
    except OSError:
        raise EnvironmentRefused(f"the {what} cannot be read") from None
    if stat.S_ISLNK(info.st_mode):
        raise EnvironmentRefused(f"the {what} is a symbolic link; use the real folder")
    if not stat.S_ISDIR(info.st_mode):
        raise EnvironmentRefused(f"the {what} is not a folder")
    if info.st_uid != os.getuid():
        raise EnvironmentRefused(f"the {what} does not belong to the current user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise EnvironmentRefused(
            f"the {what} is readable or writable by other users; "
            "restrict it with 'chmod 700' (SR-02)"
        )


def restrict_to_owner(path: Path) -> None:
    """Take the access of other users off a folder of the user (SR-02).

    For a study folder created in the Finder, which gives it mode 0755. Anything
    else (link, file, folder of another user) is left as it is, for
    :func:`ensure_private_dir` to refuse.
    """
    try:
        info = os.lstat(path)
        if (
            stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) & 0o077
        ):
            os.chmod(path, PRIVATE_MODE)
    except OSError:
        return


def prepare(config: Config, host: Host) -> DataRootLayout:
    """Run every environment check and return the data root layout."""
    check_folder_layout(config, host)
    if not host.disk_encryption_enabled():
        raise EnvironmentRefused(
            "FileVault is not enabled, or its state cannot be confirmed; "
            "Secretum refuses to run without disk encryption (SR-02)"
        )
    layout = DataRootLayout(config.data_root)
    ensure_private_dir(layout.root, "data root")
    ensure_private_dir(layout.common, "common lists folder")
    ensure_private_dir(layout.logs, "logs folder")
    return layout
