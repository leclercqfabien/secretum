# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS checks: FileVault (SR-02), iCloud Drive (SR-03) and authentication (SR-06)."""

import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

__all__ = ["MacOSHost", "filevault_status_is_on", "run_fdesetup_status"]

FDESETUP = "/usr/bin/fdesetup"

Runner = Callable[[Sequence[str]], str]


def run_fdesetup_status(command: Sequence[str]) -> str:
    """Run ``fdesetup status`` (no administrator rights needed) and return its output."""
    completed = subprocess.run(  # noqa: S603 - fixed command, absolute path, no shell
        list(command),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
    )
    if completed.returncode != 0:
        return ""
    return completed.stdout


def filevault_status_is_on(output: str) -> bool:
    """Interpret ``fdesetup status``.

    Only the exact statement that FileVault is on counts. "Off", encryption or
    decryption in progress, or any unexpected output, is treated as off (fail safe).
    """
    lines = [line.strip() for line in output.strip().splitlines() if line.strip()]
    return (
        bool(lines)
        and lines[0] == "FileVault is On."
        and not any("in progress" in line.lower() for line in lines)
    )


def _is_within(path: Path, folder: Path) -> bool:
    path_parts = [part.casefold() for part in path.parts]
    folder_parts = [part.casefold() for part in folder.parts]
    return path_parts[: len(folder_parts)] == folder_parts


class MacOSHost:
    """Host checks on macOS 15 and macOS 26."""

    def __init__(self, home: Path, runner: Runner = run_fdesetup_status) -> None:
        self._home = home
        self._runner = runner

    def disk_encryption_enabled(self) -> bool:
        try:
            output = self._runner([FDESETUP, "status"])
        except (OSError, subprocess.SubprocessError):
            return False
        return filevault_status_is_on(output)

    def _icloud_folders(self) -> list[Path]:
        library = self._home / "Library"
        folders = [library / "Mobile Documents"]
        cloud_storage = library / "CloudStorage"
        if cloud_storage.is_dir():
            folders += [
                p for p in cloud_storage.iterdir() if p.name.casefold().startswith("icloud")
            ]
        # With "Desktop & Documents Folders" on, both folders are synchronised and
        # appear inside iCloud Drive.
        cloud_docs = library / "Mobile Documents" / "com~apple~CloudDocs"
        for name in ("Desktop", "Documents"):
            if (cloud_docs / name).exists():
                folders.append(self._home / name)
        return folders

    def authenticate_user(self, reason: str) -> bool:
        from secretum.host.localauth import authenticate_device_owner

        return authenticate_device_owner(reason)

    def is_cloud_synchronised(self, path: Path) -> bool:
        resolved = path.resolve(strict=False)
        candidates = {path, resolved}
        return any(
            _is_within(candidate, folder.resolve(strict=False)) or _is_within(candidate, folder)
            for candidate in candidates
            for folder in self._icloud_folders()
        )
