# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``--dialog``: the commands as the Finder Quick Actions run them (SR-06, SR-07).

Decision of 17/12/2026: a Quick Action has no terminal; human-only operations are
shown in a macOS dialog, then confirmed by macOS authentication.
"""

import io
import json
import shutil
from collections.abc import Sequence
from pathlib import Path

import pytest

from secretum.cli import main
from secretum.exitcodes import ExitStatus
from tests.integration.test_neutralise_command import (  # noqa: F401
    Terminal,
    home,
    neutralise,
    outputs,
    run_folder,
)
from tests.integration.test_review_flow import _failed_run
from tests.unit.test_cli import FakeHost

NARRATIVE = "IA/Confidentiel/ae-narrative.txt"


class FakeDialogs:
    """What a person does with the dialogs: Continue or cancel, text, a choice."""

    def __init__(
        self, *, confirm: bool = True, answer: str | None = None, choice: str | None = None
    ) -> None:
        self.answer_confirm = confirm
        self.answer = answer
        self.choice = choice
        self.shown: list[str] = []
        self.choices: list[Sequence[str]] = []
        self.reports: list[tuple[str, bool]] = []

    def confirm(self, title: str, text: str) -> bool:
        self.shown.append(text)
        return self.answer_confirm

    def ask(self, title: str, question: str) -> str | None:
        self.shown.append(question)
        return self.answer

    def choose(self, title: str, prompt: str, items: Sequence[str]) -> str | None:
        self.choices.append(list(items))
        return self.choice

    def report(self, title: str, text: str, *, success: bool) -> None:
        self.reports.append((text, success))


def _finder(
    argv: list[str],
    home: Path,  # noqa: F811
    dialogs: FakeDialogs,
    host: FakeHost | None = None,
) -> tuple[int, dict[str, object]]:
    """Run as a Quick Action does: no terminal on the standard input."""
    out = io.StringIO()
    status = main(
        [*argv, "--dialog", "--json"],
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=FakeHost() if host is None else host,
        stdout=out,
        stderr=io.StringIO(),
        stdin=io.StringIO(),
        dialogs=dialogs,
    )
    return status, json.loads(out.getvalue())


def _returned(home: Path) -> tuple[str, Path]:  # noqa: F811
    status, _, err = neutralise(home / NARRATIVE, home)
    assert status == ExitStatus.OK, err
    (exported,) = outputs(home)
    returned = home / "Downloads" / exported.name
    returned.parent.mkdir()
    shutil.copy(exported, returned)
    return run_folder(home).name, returned


@pytest.mark.req("SR-06")
@pytest.mark.req("SR-07")
@pytest.mark.req("FR-23")
def test_restore_from_the_finder_shows_a_dialog_then_authenticates(home: Path) -> None:  # noqa: F811
    run_id, returned = _returned(home)
    dialogs, host = FakeDialogs(), FakeHost()
    status, summary = _finder(["restore", str(returned)], home, dialogs, host)
    assert status == ExitStatus.OK, summary
    (shown,) = dialogs.shown
    assert f"restore the original values for run {run_id}" in shown
    assert returned.name in shown
    assert host.reasons == [f"Secretum: restore the original values for run {run_id}"]
    assert (home / "IA/Confidentiel/restored").exists()
    ((text, success),) = dialogs.reports
    assert success and "code(s) restored" in text


@pytest.mark.req("SR-06")
@pytest.mark.parametrize(("confirm", "authenticated"), [(False, True), (True, False)])
def test_cancelled_dialog_or_authentication_refuses(
    home: Path,  # noqa: F811
    confirm: bool,
    authenticated: bool,
) -> None:
    _, returned = _returned(home)
    dialogs = FakeDialogs(confirm=confirm)
    host = FakeHost(authenticated=authenticated)
    status, _ = _finder(["restore", str(returned)], home, dialogs, host)
    assert status == ExitStatus.NOT_CONFIRMED
    assert not (home / "IA/Confidentiel/restored").exists()
    assert len(host.reasons) == (1 if confirm else 0), "no authentication after a cancel"
    ((_, success),) = dialogs.reports
    assert not success


@pytest.mark.req("SR-07")
def test_without_dialog_a_human_only_operation_still_needs_a_terminal(home: Path) -> None:  # noqa: F811
    run_id, returned = _returned(home)
    out = io.StringIO()
    status = main(
        ["restore", "--run", run_id, str(returned), "--json"],
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=FakeHost(),
        stdout=out,
        stderr=io.StringIO(),
        stdin=io.StringIO(),
    )
    assert status == ExitStatus.NOT_CONFIRMED


def test_restore_needs_the_run_id_in_the_file_name(home: Path) -> None:  # noqa: F811
    _, returned = _returned(home)
    renamed = returned.with_name("returned.txt")
    returned.rename(renamed)
    status, summary = _finder(["restore", str(renamed)], home, FakeDialogs())
    assert status == ExitStatus.USAGE and "run ID is not in the file name" in str(
        summary["message"]
    )


@pytest.mark.req("FR-62")
def test_restore_takes_the_last_run_id_in_the_file_name(home: Path) -> None:  # noqa: F811
    run_id, returned = _returned(home)
    renamed = returned.with_name(f"notes 2020-01-01_R0001 {returned.name}")
    returned.rename(renamed)
    dialogs = FakeDialogs()
    status, summary = _finder(["restore", str(renamed)], home, dialogs, FakeHost())
    assert status == ExitStatus.OK, summary
    (shown,) = dialogs.shown
    assert f"restore the original values for run {run_id}" in shown


@pytest.mark.req("SR-07")
def test_neutralise_from_the_finder_asks_for_the_study(home: Path) -> None:  # noqa: F811
    dialogs = FakeDialogs(choice="STUDY-99")
    status, summary = _finder(["neutralise", str(home / NARRATIVE)], home, dialogs)
    assert status == ExitStatus.OK, summary
    assert dialogs.choices == [["STUDY-99"]]
    assert (run_folder(home) / "review.xlsx").exists()
    assert dialogs.shown == [], "the first step is not human-only: no confirmation"


def test_no_study_chosen_does_nothing(home: Path) -> None:  # noqa: F811
    status, _ = _finder(["check", str(home / NARRATIVE)], home, FakeDialogs(choice=None))
    assert status == ExitStatus.NOT_CONFIRMED
    shutil.rmtree(home / "IA/Secretum/STUDY-99")
    status, summary = _finder(["check", str(home / NARRATIVE)], home, FakeDialogs())
    assert status == ExitStatus.REFUSED and "no study" in str(summary["message"])


@pytest.mark.req("SR-06")
@pytest.mark.req("FR-46")
def test_override_from_a_dialog(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    run_id = _failed_run(home, monkeypatch)
    status, _ = _finder(["check", "--override", run_id], home, FakeDialogs(answer=None))
    assert status == ExitStatus.NOT_CONFIRMED
    assert not (run_folder(home) / "override.txt").exists()
    dialogs = FakeDialogs(answer="Checked by hand against the notes.")
    status, summary = _finder(["check", "--override", run_id], home, dialogs)
    assert status == ExitStatus.OK, summary
    assert len(outputs(home)) == 1
    assert (run_folder(home) / "override.txt").exists()
