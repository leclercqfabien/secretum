# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The installed ``secretum`` command, run as a separate process."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from secretum.exitcodes import ExitStatus
from secretum.notice import NOTICE


def _run(args: list[str], home: Path) -> subprocess.CompletedProcess[str]:
    environ = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(home),
        "LANG": "en_GB.UTF-8",
        # Folders inside the temporary home, never the user's real data root.
        "SECRETUM_CONFIG": str(home / "none.toml"),
        "SECRETUM_DATA_ROOT": str(home / "IA" / "Secretum"),
        "SECRETUM_SOURCES": str(home / "IA" / "Confidentiel"),
        "SECRETUM_OUTPUTS": str(home / "IA" / "Sorties-IA"),
    }
    return subprocess.run(
        [sys.executable, "-m", "secretum", *args],
        capture_output=True,
        text=True,
        env=environ,
        timeout=60,
        check=False,
    )


@pytest.mark.req("FR-63")
@pytest.mark.req("FR-65")
def test_help_in_a_separate_process(tmp_path: Path) -> None:
    completed = _run(["--help"], tmp_path)
    assert completed.returncode == ExitStatus.OK
    assert NOTICE["en"] in completed.stderr
    assert "neutralise" in completed.stdout


@pytest.mark.req("FR-48")
@pytest.mark.req("SR-02")
def test_command_in_a_separate_process(tmp_path: Path) -> None:
    completed = _run(["check", "--json", "file.docx"], tmp_path)
    summary = json.loads(completed.stdout)
    assert summary["exit_status"] == completed.returncode
    if sys.platform == "darwin":
        # Depends on the machine: FileVault on gives "not implemented", off gives "refused".
        assert completed.returncode in (ExitStatus.NOT_IMPLEMENTED, ExitStatus.REFUSED)
    else:
        # FileVault cannot be confirmed outside macOS: fail safe.
        assert completed.returncode == ExitStatus.REFUSED
        assert not (tmp_path / "IA").exists()
