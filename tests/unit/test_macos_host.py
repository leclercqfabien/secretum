# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS host checks, with ``fdesetup`` replaced by recorded outputs (SR-02, SR-03)."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from secretum.host import UnsupportedHost, current_host
from secretum.host.macos import FDESETUP, MacOSHost, filevault_status_is_on


@pytest.mark.req("SR-02")
@pytest.mark.parametrize(
    ("output", "on"),
    [
        ("FileVault is On.\n", True),
        ("FileVault is Off.\n", False),
        ("FileVault is On.\nEncryption in progress: Percent completed = 42\n", False),
        ("Decryption in progress: Percent completed = 10\n", False),
        ("FileVault is Off, but will be enabled after the next restart.\n", False),
        ("", False),
        ("garbage", False),
    ],
)
def test_fdesetup_output(output: str, on: bool) -> None:
    assert filevault_status_is_on(output) is on


@pytest.mark.req("SR-02")
def test_host_runs_fdesetup_status(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def runner(command: Sequence[str]) -> str:
        calls.append(list(command))
        return "FileVault is On.\n"

    assert MacOSHost(tmp_path, runner).disk_encryption_enabled()
    assert calls == [[FDESETUP, "status"]]


@pytest.mark.req("SR-02")
@pytest.mark.parametrize("error", [OSError("missing"), subprocess.TimeoutExpired("x", 15)])
def test_fdesetup_failure_means_off(error: Exception, tmp_path: Path) -> None:
    def runner(command: Sequence[str]) -> str:
        raise error

    assert not MacOSHost(tmp_path, runner).disk_encryption_enabled()


@pytest.mark.req("SR-02")
def test_unsupported_system_fails_safe(tmp_path: Path) -> None:
    assert not UnsupportedHost().disk_encryption_enabled()
    host = current_host(tmp_path)
    assert host.disk_encryption_enabled() in (True, False)


def _home(tmp_path: Path, desktop_documents: bool = False) -> Path:
    cloud_docs = tmp_path / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    cloud_docs.mkdir(parents=True)
    if desktop_documents:
        (cloud_docs / "Documents").mkdir()
        (cloud_docs / "Desktop").mkdir()
    return tmp_path


@pytest.mark.req("SR-03")
@pytest.mark.parametrize(
    ("relative", "desktop_documents", "synchronised"),
    [
        ("IA/Secretum", False, False),
        ("IA/Secretum", True, False),
        ("Library/Mobile Documents/com~apple~CloudDocs/Secretum", False, True),
        ("library/mobile documents/com~apple~CloudDocs/Secretum", False, True),
        ("Documents/Secretum", False, False),
        ("Documents/Secretum", True, True),
        ("Desktop/Secretum", True, True),
        ("Library/CloudStorage/iCloudDrive-x/Secretum", False, True),
        ("Library/CloudStorage/OneDrive-x/Secretum", False, False),
    ],
)
def test_icloud_drive_detection(
    relative: str, desktop_documents: bool, synchronised: bool, tmp_path: Path
) -> None:
    home = _home(tmp_path, desktop_documents)
    (home / "Library" / "CloudStorage" / "iCloudDrive-x").mkdir(parents=True)
    assert MacOSHost(home).is_cloud_synchronised(home / relative) is synchronised


@pytest.mark.req("SR-03")
def test_symlink_into_icloud_drive_is_detected(tmp_path: Path) -> None:
    home = _home(tmp_path)
    target = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Secretum"
    target.mkdir()
    (home / "IA").mkdir()
    (home / "IA" / "Secretum").symlink_to(target)
    assert MacOSHost(home).is_cloud_synchronised(home / "IA" / "Secretum")
