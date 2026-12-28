# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``scripts/install.sh`` with stand-ins for the macOS and uv commands (TR-02, SR-09).

The stand-ins record how they are called; the real build by uv from ``uv.lock`` is
qualified on the reference workstation (IQ).
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

BASH = shutil.which("bash") or "/bin/bash"
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "install.sh"

FAKE_UV = """#!/bin/sh
echo "$@" >> "$FAKE_LOG/uv"
[ -n "$UV_FAIL" ] && exit 1
site="$UV_PROJECT_ENVIRONMENT/lib/python3.13/site-packages"
mkdir -p "$UV_PROJECT_ENVIRONMENT/bin" "$site"
touch "$site/_secretum.pth"
printf '#!/bin/sh\\necho "secretum 0.0.1"\\n' > "$UV_PROJECT_ENVIRONMENT/bin/secretum"
python="$UV_PROJECT_ENVIRONMENT/bin/python"
printf '#!/bin/sh\\necho "$@" >> "$FAKE_LOG/python"\\n[ -z "$SETUP_FAIL" ]\\n' > "$python"
chmod +x "$UV_PROJECT_ENVIRONMENT/bin/secretum" "$UV_PROJECT_ENVIRONMENT/bin/python"
"""


def _tool(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(body)
    path.chmod(0o755)


@pytest.fixture
def host(tmp_path: Path) -> dict[str, str]:
    """A macOS 15 user account, uv installed."""
    tools, log, home = tmp_path / "tools", tmp_path / "log", tmp_path / "home"
    for folder in (tools, log, home):
        folder.mkdir()
    _tool(tools, "uname", "#!/bin/sh\necho Darwin\n")
    _tool(tools, "sw_vers", '#!/bin/sh\necho "${FAKE_MACOS:-15.2}"\n')
    _tool(tools, "id", '#!/bin/sh\necho "${FAKE_UID:-501}"\n')
    _tool(tools, "chflags", '#!/bin/sh\necho "$@" >> "$FAKE_LOG/chflags"\n')
    _tool(tools, "uv", FAKE_UV)
    return {
        "HOME": str(home),
        "PATH": f"{tools}:/usr/bin:/bin",
        "FAKE_LOG": str(log),
    }


def _install(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [BASH, str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.req("TR-02")
@pytest.mark.req("SR-09")
def test_installs_from_the_lock_file_into_the_user_account(host: dict[str, str]) -> None:
    result = _install(host)
    assert result.returncode == 0, result.stderr
    home, log = Path(host["HOME"]), Path(host["FAKE_LOG"])
    link = home / ".local/bin/secretum"
    venv = home / ".local/share/secretum/venv"
    assert link.is_symlink() and Path(os.readlink(link)) == venv / "bin/secretum"
    assert "--frozen --no-dev --no-editable" in (log / "uv").read_text()
    assert (home / ".local/share/secretum").stat().st_mode & 0o777 == 0o700
    assert "nohidden" in (log / "chflags").read_text()
    assert "_secretum.pth" in (log / "chflags").read_text()
    assert "installed: secretum 0.0.1" in result.stdout
    services = home / "Library/Services"
    assert (log / "python").read_text().splitlines() == [
        "-m secretum.setup_folders",
        f"-m secretum.host.quickactions install {services} {link}",
    ]
    assert "add " in result.stdout, "~/.local/bin is not on PATH here"
    assert not (home / "IA").exists(), "the data folder is never created by the installer"


@pytest.mark.req("TR-02")
def test_a_second_run_updates_in_place(host: dict[str, str]) -> None:
    assert _install(host).returncode == 0
    assert _install(host).returncode == 0
    assert (Path(host["HOME"]) / ".local/bin/secretum").is_symlink()
    # The same version number must not bring back a cached wheel of older code.
    calls = (Path(host["FAKE_LOG"]) / "uv").read_text().splitlines()
    assert len(calls) == 2 and all("--reinstall-package secretum" in c for c in calls)


@pytest.mark.req("TR-02")
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"FAKE_UID": "0"}, "not with sudo or as root"),
        ({"FAKE_MACOS": "14.7"}, "macOS 15 or later is required"),
        ({"FAKE_MACOS": "unknown"}, "cannot read the macOS version"),
        ({"UV_FAIL": "1"}, "uv could not build the environment"),
    ],
)
def test_refusals_leave_no_command(
    host: dict[str, str], change: dict[str, str], message: str
) -> None:
    result = _install({**host, **change})
    assert result.returncode == 1
    assert message in result.stderr
    assert not (Path(host["HOME"]) / ".local/bin/secretum").exists()


@pytest.mark.req("TR-02")
def test_refused_without_uv_or_outside_macos(host: dict[str, str], tmp_path: Path) -> None:
    tools = Path(host["PATH"].split(":")[0])
    (tools / "uv").unlink()
    result = _install(host)
    assert result.returncode == 1 and "uv is not installed" in result.stderr
    _tool(tools, "uname", "#!/bin/sh\necho Linux\n")
    result = _install(host)
    assert result.returncode == 1 and "macOS only" in result.stderr


@pytest.mark.req("TR-02")
def test_uninstall_keeps_the_data_folder(host: dict[str, str]) -> None:
    home = Path(host["HOME"])
    data = home / "IA/Secretum/STUDY-99"
    data.mkdir(parents=True)
    (data / "denylist.txt").write_text("fictitious\n")
    assert _install(host).returncode == 0
    result = _install(host, "--uninstall")
    assert result.returncode == 0, result.stderr
    calls = (Path(host["FAKE_LOG"]) / "python").read_text().splitlines()
    assert calls[-1] == f"-m secretum.host.quickactions remove {home / 'Library/Services'}"
    assert not (home / ".local/bin/secretum").exists()
    assert not (home / ".local/share/secretum").exists()
    assert (data / "denylist.txt").read_text() == "fictitious\n"


@pytest.mark.req("TR-02")
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--force"], "unknown option"),
        (["--outputs"], "needs a folder"),
        (["--uninstall", "--outputs"], "takes no other option"),
    ],
)
def test_wrong_options_are_refused_before_anything_is_installed(
    host: dict[str, str], args: list[str], message: str
) -> None:
    result = _install(host, *args)
    assert result.returncode == 1 and message in result.stderr
    assert not (Path(host["HOME"]) / ".local").exists()


@pytest.mark.req("TR-02")
@pytest.mark.req("TR-08")
def test_folders_given_as_options_reach_the_configuration_step(host: dict[str, str]) -> None:
    result = _install(host, "--data-root", "/w/My data", "--outputs", "/w/out")
    assert result.returncode == 0, result.stderr
    calls = (Path(host["FAKE_LOG"]) / "python").read_text().splitlines()
    assert calls[0] == "-m secretum.setup_folders --data-root=/w/My data --outputs=/w/out"


@pytest.mark.req("TR-02")
def test_refused_folders_stop_the_installation(host: dict[str, str]) -> None:
    result = _install({**host, "SETUP_FAIL": "1"})
    assert result.returncode == 1 and "folders were not recorded" in result.stderr
