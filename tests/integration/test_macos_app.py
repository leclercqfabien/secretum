# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The engine of Secretum.app, with a stand-in for ``scripts/install.sh`` (TR-02).

The application itself is built and tried on macOS only.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from secretum.setup_folders import under

BASH = shutil.which("bash") or "/bin/bash"
ENGINE = Path(__file__).resolve().parents[2] / "integrations/macos/app/engine.sh"
FAKE_INSTALLER = """#!/bin/bash
printf '%s\\n' "$@" > "$HOME/arguments"
env > "$HOME/environment"
mkdir -p "$UV_CACHE_DIR"
exit "$(cat "$HOME/status" 2>/dev/null || echo 0)"
"""


@pytest.fixture
def engine(tmp_path: Path) -> Path:
    resources = tmp_path / "Secretum.app" / "Resources"
    (resources / "secretum/scripts").mkdir(parents=True)
    (resources / "secretum/scripts/install.sh").write_text(FAKE_INSTALLER)
    shutil.copy(ENGINE, resources / "engine.sh")
    (tmp_path / "home").mkdir()
    return resources / "engine.sh"


def _run(engine: Path, *args: str, **env: str) -> tuple[int, Path]:
    home = engine.parents[2] / "home"
    result = subprocess.run(
        [BASH, str(engine), *args],
        env={"HOME": str(home), "PATH": os.defpath, **env},
        capture_output=True,
        check=False,
    )
    return result.returncode, home


@pytest.mark.req("TR-02")
def test_the_working_folder_gives_the_same_folders_as_the_script(engine: Path) -> None:
    status, home = _run(engine, "install", "/Users/a tester/My work/")
    folders = under("/Users/a tester/My work")
    assert status == 0
    assert (home / "arguments").read_text().splitlines() == [
        *("--data-root", folders["data_root"]),
        *("--sources", folders["sources"]),
        *("--outputs", folders["outputs"]),
    ]


@pytest.mark.req("TR-02")
def test_without_a_folder_the_recorded_ones_are_kept(engine: Path) -> None:
    status, home = _run(engine, "install")
    assert status == 0
    assert (home / "arguments").read_text().strip() == ""


@pytest.mark.req("SR-09")
def test_the_uv_settings_of_the_user_are_ignored(engine: Path) -> None:
    status, home = _run(engine, "install", UV_INDEX_URL="https://example.org", UV_CACHE_DIR="/x")
    environment = dict(
        line.split("=", 1) for line in (home / "environment").read_text().splitlines()
    )
    assert status == 0
    assert "UV_INDEX_URL" not in environment
    assert environment["PATH"].split(":")[0] == str(engine.parent / "bin")
    assert environment["UV_PYTHON_PREFERENCE"] == "only-managed"
    assert environment["UV_PYTHON_INSTALL_DIR"] == str(home / ".local/share/secretum/python")
    assert not (home / ".local/share/secretum/cache").exists()


@pytest.mark.req("TR-02")
def test_a_failure_of_the_script_is_reported(engine: Path) -> None:
    home = engine.parents[2] / "home"
    (home / "status").write_text("1")
    assert _run(engine, "install")[0] == 1
    assert not (home / ".local/share/secretum/cache").exists()


@pytest.mark.req("TR-02")
def test_uninstall_calls_the_script(engine: Path) -> None:
    status, home = _run(engine, "uninstall")
    assert status == 0
    assert (home / "arguments").read_text().strip() == "--uninstall"


@pytest.mark.req("TR-02")
@pytest.mark.parametrize("args", [(), ("other",)])
def test_an_unknown_action_is_refused(engine: Path, args: tuple[str, ...]) -> None:
    status, home = _run(engine, *args)
    assert status == 2
    assert not (home / "arguments").exists()


@pytest.mark.req("TR-02")
def test_the_window_recognises_the_steps_of_the_script() -> None:
    script = (ENGINE.parents[3] / "scripts/install.sh").read_text()
    window = (ENGINE.parent / "Secretum.swift").read_text()
    assert 'hasPrefix(tr("Step ", "Étape "))' in window
    assert len(re.findall(r'say "Step \d of 3: ', script)) == 3
    assert len(re.findall(r'"Étape \d sur 3 : ', script)) == 3


@pytest.mark.req("TR-02")
def test_the_build_fills_every_placeholder_of_the_application() -> None:
    names = set(re.findall(r"@[A-Z]+@", (ENGINE.parent / "Info.plist").read_text()))
    assert "@COMMIT@" in names
    assert all(f"s/{name}/" in (ENGINE.parent / "build.sh").read_text() for name in names)
