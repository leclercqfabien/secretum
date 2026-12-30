# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS dialogs for the Finder Quick Actions (SR-06, SR-07)."""

import plistlib
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from secretum.host import dialog
from secretum.host.dialog import DialogError, MacOSDialogs
from tests.conftest import REPO_ROOT


class _Osascript:
    """Records the arguments of each call and answers with *outputs* in turn."""

    def __init__(self, *outputs: str | None) -> None:
        self.outputs = list(outputs)
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str | None:
        self.calls.append(list(arguments))
        return self.outputs.pop(0) if self.outputs else None


def _values(call: list[str]) -> list[str]:
    """What follows ``--``: the values, passed as arguments, never in the script."""
    return call[call.index("--") + 1 :]


@pytest.mark.req("SR-06")
@pytest.mark.parametrize(
    ("output", "confirmed"), [("Continue", True), ("", False), ("Cancel", False)]
)
def test_confirm_is_true_only_on_continue(output: str | None, confirmed: bool) -> None:
    runner = _Osascript(output)
    assert MacOSDialogs(runner).confirm("Secretum", 'about to "restore"\nrun') is confirmed
    (call,) = runner.calls
    assert _values(call) == ['about to "restore"\nrun', "Secretum"]
    script = " ".join(call[: call.index("--")])
    assert "restore" not in script, "text never becomes part of the script"
    assert "giving up after" in script


@pytest.mark.req("SR-06")
@pytest.mark.parametrize(
    ("output", "answer"),
    [("=a reason typed", "a reason typed"), ("=", ""), ("\u0000", None), ("", None)],
)
def test_ask_returns_the_text_or_none(output: str | None, answer: str | None) -> None:
    assert MacOSDialogs(_Osascript(output)).ask("Secretum", "Why?") == answer


@pytest.mark.req("SR-07")
def test_choose_returns_only_a_listed_item() -> None:
    runner = _Osascript("=STUDY-99", "=OTHER", "", "")
    dialogs = MacOSDialogs(runner)
    assert dialogs.choose("Secretum", "Study:", ["STUDY-99", "OSA"]) == "STUDY-99"
    assert _values(runner.calls[0]) == ["Secretum", "Study:", "STUDY-99", "OSA"]
    with pytest.raises(DialogError):
        dialogs.choose("Secretum", "Study:", ["STUDY-99"])
    assert dialogs.choose("Secretum", "Study:", ["STUDY-99"]) is None
    assert dialogs.choose("Secretum", "Study:", ["STUDY-99"]) is None
    assert dialogs.choose("Secretum", "Study:", []) is None


@pytest.mark.req("FR-81")
def test_a_dialog_that_cannot_be_shown_is_not_a_cancel() -> None:
    dialogs = MacOSDialogs(_Osascript(None, None, None, None))
    with pytest.raises(DialogError):
        dialogs.confirm("Secretum", "x")
    with pytest.raises(DialogError):
        dialogs.ask("Secretum", "x")
    with pytest.raises(DialogError):
        dialogs.choose("Secretum", "x", ["A"])
    assert dialogs.report("Secretum", "x", success=False) is False


@pytest.mark.req("FR-81")
def test_osascript_says_that_the_person_cancelled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    program = tmp_path / "osascript"
    program.write_text('#!/bin/sh\necho "execution error: User cancelled. (-128)" >&2\nexit 1\n')
    program.chmod(0o755)
    monkeypatch.setattr(dialog, "OSASCRIPT", str(program))
    assert dialog.run_osascript([]) == ""


@pytest.mark.req("FR-81")
def test_a_dialog_left_open_is_a_cancel_but_not_a_result_shown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    program = tmp_path / "osascript"
    program.write_text("#!/bin/sh\nexec sleep 5\n")
    program.chmod(0o755)
    monkeypatch.setattr(dialog, "OSASCRIPT", str(program))
    monkeypatch.setattr(dialog, "DIALOG_SECONDS", -29.9)
    dialogs = MacOSDialogs()
    assert dialogs.choose("Secretum", "Study:", ["STUDY-99"]) is None
    assert dialogs.ask("Secretum", "x") is None
    assert dialogs.confirm("Secretum", "x") is False
    assert dialogs.report("Secretum", "x", success=False) is False


def test_report_uses_a_notification_or_an_alert() -> None:
    runner = _Osascript("", "")
    dialogs = MacOSDialogs(runner)
    assert dialogs.report("Secretum restore", "done", success=True) is True
    dialogs.report("Secretum restore", "refused", success=False)
    assert "display notification" in " ".join(runner.calls[0])
    assert "display alert" in " ".join(runner.calls[1])
    assert _values(runner.calls[1]) == ["refused", "Secretum restore"]


def test_osascript_failures_are_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dialog, "OSASCRIPT", "/nonexistent/osascript")
    assert dialog.run_osascript(["-e", "return 1"]) is None
    monkeypatch.setattr(dialog, "OSASCRIPT", "/bin/false")
    assert dialog.run_osascript([]) is None
    monkeypatch.setattr(dialog, "OSASCRIPT", "/bin/echo")
    assert dialog.run_osascript(["hello"]) == "hello"


def test_reveal_shows_the_file_in_the_finder(monkeypatch: pytest.MonkeyPatch) -> None:
    shown: list[Path] = []
    MacOSDialogs(_Osascript(), shown.append).reveal(Path("/runs/R/review.xlsx"))
    assert shown == [Path("/runs/R/review.xlsx")]
    calls: list[list[str]] = []
    monkeypatch.setattr(dialog.subprocess, "run", lambda args, **_: calls.append(list(args)))
    dialog.reveal_in_finder(Path("/runs/R/review.xlsx"))
    assert calls == [["/usr/bin/open", "-R", "/runs/R/review.xlsx"]]

    def fail(*_: object, **__: object) -> None:
        raise OSError

    monkeypatch.setattr(dialog.subprocess, "run", fail)
    dialog.reveal_in_finder(Path("/x"))  # a failure is ignored: the run is done


@pytest.mark.req("FR-79")
@pytest.mark.parametrize(("status", "there"), [(0, True), (1, False), (None, False)])
def test_a_document_opens_in_the_application(
    monkeypatch: pytest.MonkeyPatch, status: int | None, there: bool
) -> None:
    commands: list[list[str]] = []

    def fake(command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        commands.append(command)
        if status is None:
            raise OSError
        return subprocess.CompletedProcess(command, status)

    monkeypatch.setattr(dialog.subprocess, "run", fake)
    assert MacOSDialogs().open_window(Path("/docs/a.docx")) is there
    assert commands == [["/usr/bin/open", "-b", dialog.APPLICATION, "/docs/a.docx"]]
    info = plistlib.loads((REPO_ROOT / "integrations/macos/app/Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == dialog.APPLICATION
    (kind,) = info["CFBundleDocumentTypes"]
    assert set(kind["CFBundleTypeExtensions"]) >= {"docx", "xlsx", "csv", "txt", "md"}
