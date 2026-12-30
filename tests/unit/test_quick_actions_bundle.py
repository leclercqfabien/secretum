# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Finder Quick Action bundles written by the installer (TR-02, SRS section 5)."""

import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

from secretum.exitcodes import RESULT_SHOWN
from secretum.host import quickactions
from secretum.host.quickactions import QUICK_ACTIONS, install, remove, shell_script

ZSH = shutil.which("zsh") or shutil.which("bash") or "/bin/sh"


@pytest.mark.req("TR-02")
def test_every_quick_action_is_a_finder_service(tmp_path: Path) -> None:
    secretum = tmp_path / "bin/secretum"
    bundles = install(tmp_path / "Services", secretum)
    assert [b.name for b in bundles] == [
        "Secretum – Neutralise.workflow",
        "Secretum – Apply review.workflow",
        "Secretum – Check.workflow",
        "Secretum – Restore.workflow",
    ]
    for bundle, action in zip(bundles, QUICK_ACTIONS, strict=True):
        info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
        (service,) = info["NSServices"]
        assert service["NSMenuItem"]["default"] == action.name
        assert service["NSRequiredContext"]["NSApplicationIdentifier"] == "com.apple.finder"
        document = plistlib.loads((bundle / "Contents/document.wflow").read_bytes())
        (step,) = document["actions"]
        parameters = step["action"]["ActionParameters"]
        assert parameters["inputMethod"] == 1  # files as arguments
        assert "--dialog" in parameters["COMMAND_STRING"]
        assert str(secretum) in parameters["COMMAND_STRING"]
        meta = document["workflowMetaData"]
        assert meta["workflowTypeIdentifier"] == "com.apple.Automator.servicesMenu"
        assert meta["serviceInputTypeIdentifier"] == "com.apple.Automator.fileSystemObject"


def _run_script(action_name: str, files: list[str], tmp_path: Path) -> list[str]:
    """Run the Quick Action's script with a stand-in secretum that records its arguments."""
    secretum = tmp_path / "bin dir" / "secretum"
    secretum.parent.mkdir(exist_ok=True)
    log = tmp_path / "calls"
    secretum.write_text(f'#!/bin/sh\nprintf "%s|" "$@" >> "{log}"\necho >> "{log}"\n')
    secretum.chmod(0o755)
    action = next(a for a in QUICK_ACTIONS if a.name == action_name)
    script = shell_script(action, secretum)
    subprocess.run([ZSH, "-c", script, "quick-action", *files], check=True)
    return log.read_text().splitlines()


@pytest.mark.req("TR-02")
def test_scripts_pass_each_file_unchanged(tmp_path: Path) -> None:
    files = [str(tmp_path / "a file; with $(odd) name.txt"), str(tmp_path / "b.docx")]
    calls = _run_script("Secretum – Restore", files, tmp_path)
    assert calls == [f"restore|--dialog|{files[0]}|", f"restore|--dialog|{files[1]}|"]


@pytest.mark.req("TR-02")
def test_apply_review_passes_the_selected_file(tmp_path: Path) -> None:
    # Secretum checks the file itself (found on the reference Mac, 18/12/2026).
    review = tmp_path / "STUDY-99/runs/2026-12-17_R0003/review.xlsx"
    calls = _run_script("Secretum – Apply review", [str(review)], tmp_path)
    assert calls == [f"neutralise|--dialog|--review-file|{review}|"]


@pytest.mark.req("FR-81")
@pytest.mark.parametrize(
    ("body", "failed"),
    [
        ("exit 0", False),
        (f'echo "notice" >&2; echo "{RESULT_SHOWN}" >&2; exit 7', False),
        ('echo "a long notice" >&2; exit 1', True),
        ('echo "Traceback" >&2; exit 1', True),
    ],
)
def test_macos_shows_an_error_only_if_secretum_showed_nothing(
    tmp_path: Path, body: str, failed: bool
) -> None:
    """Trial of 30/12/2026: macOS showed the whole error output, notice included."""
    secretum = tmp_path / "secretum"
    secretum.write_text(f"#!/bin/sh\n{body}\n")
    secretum.chmod(0o755)
    for action in QUICK_ACTIONS:
        done = subprocess.run(
            [ZSH, "-c", shell_script(action, secretum), "quick-action", "/a", "/b"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert (done.returncode != 0) is failed and done.stdout == ""
        assert done.stderr == (quickactions.NOT_SHOWN + "\n" if failed else "")


def test_install_replaces_and_remove_keeps_other_services(tmp_path: Path) -> None:
    services = tmp_path / "Services"
    other = services / "Other.workflow"
    other.mkdir(parents=True)
    assert quickactions.main(["install", str(services), "/x/secretum"]) == 0
    assert quickactions.main(["install", str(services), "/y/secretum"]) == 0
    text = (services / "Secretum – Check.workflow/Contents/document.wflow").read_bytes()
    assert b"/y/secretum" in text and b"/x/secretum" not in text
    assert quickactions.main(["remove", str(services)]) == 0
    assert sorted(p.name for p in services.iterdir()) == ["Other.workflow"]
    remove(services)  # nothing left to remove
    assert quickactions.main(["unknown"]) == 2
