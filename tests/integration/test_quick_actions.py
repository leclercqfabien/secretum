# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``--dialog``: the commands as the Finder Quick Actions run them (SR-06, SR-07).

Decision of 17/12/2026: a Quick Action has no terminal; human-only operations are
shown in a macOS dialog, then confirmed by macOS authentication.
"""

import io
import json
import os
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
        self.revealed: list[Path] = []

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

    def reveal(self, path: Path) -> None:
        self.revealed.append(path)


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
    # Findings on the reference Mac (18/12/2026): the run ID is not repeated in the
    # name, and the Finder shows the restored file.
    (restored,) = (home / "IA/Confidentiel/restored").iterdir()
    assert restored.name.count(run_id) == 1
    assert dialogs.revealed == [restored]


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
    # Found on the reference Mac (18/12/2026): a short notification, without the
    # terminal steps, and a Finder window on the review file.
    ((text, success),) = dialogs.reports
    run_id = run_folder(home).name
    assert success and text.startswith(f"{run_id}: ") and "to review in review.xlsx" in text
    assert "terminal" not in text and len(text) <= 120
    assert dialogs.revealed == [run_folder(home) / "review.xlsx"]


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


def _prepared(home: Path) -> Path:  # noqa: F811
    status, summary = _finder(
        ["neutralise", str(home / NARRATIVE)], home, FakeDialogs(choice="STUDY-99")
    )
    assert status == ExitStatus.OK, summary
    return run_folder(home) / "review.xlsx"


@pytest.mark.req("SR-06")
@pytest.mark.req("FR-40")
def test_apply_review_from_the_finder_on_the_review_file(home: Path) -> None:  # noqa: F811
    review = _prepared(home)
    dialogs = FakeDialogs()
    host = FakeHost()
    status, summary = _finder(["neutralise", "--review-file", str(review)], home, dialogs, host)
    assert status == ExitStatus.OK, summary
    run_id = review.parent.name
    assert host.reasons == [f"Secretum: apply the review decisions for run {run_id}"]
    assert len(outputs(home)) == 1
    # Asked on the reference Mac (18/12/2026): the Finder shows the exported file.
    assert dialogs.revealed == outputs(home)


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-62")
def test_check_of_an_exported_file_checks_its_run(home: Path) -> None:  # noqa: F811
    # Found on the reference Mac (18/12/2026): Check on an exported file ran a cold
    # check, which failed on the values rejected in the review.
    review = _prepared(home)
    status, _ = _finder(["neutralise", "--review-file", str(review)], home, FakeDialogs())
    assert status == ExitStatus.OK
    (exported,) = outputs(home)
    no_study = FakeDialogs(choice=None)  # asking for a study would stop the check
    status, summary = _finder(["check", str(exported)], home, no_study)
    assert status == ExitStatus.OK, summary
    assert "denylist and run values only" in str(summary["message"])
    # A copy outside the outputs folder is checked cold: the study is asked for.
    copy = home / "Downloads" / exported.name
    copy.parent.mkdir()
    shutil.copy(exported, copy)
    status, _ = _finder(["check", str(copy)], home, FakeDialogs(choice=None))
    assert status == ExitStatus.NOT_CONFIRMED
    # So is a file of the outputs folder whose run ID is not a run.
    other = exported.with_name(exported.name.replace(review.parent.name, "2000-01-01_R9999"))
    shutil.copy(exported, other)
    status, _ = _finder(["check", str(other)], home, FakeDialogs(choice=None))
    assert status == ExitStatus.NOT_CONFIRMED


@pytest.mark.req("FR-40")
@pytest.mark.parametrize(
    "other",
    [
        "review2.xlsx",  # an export saved next to the review, under another name
        "review.numbers",
        "source",  # the source document of the run
        "elsewhere",  # a file named review.xlsx outside the run folder
    ],
)
def test_apply_review_refuses_any_other_file(home: Path, other: str) -> None:  # noqa: F811
    # Found on the reference Mac (18/12/2026): Apply review on an exported copy
    # applied the untouched review.xlsx of the run without a word.
    review = _prepared(home)
    if other == "source":
        target = home / NARRATIVE
    elif other == "elsewhere":
        target = home / "Downloads/review.xlsx"
        target.parent.mkdir()
        shutil.copy(review, target)
    else:
        target = review.with_name(other)
        shutil.copy(review, target)
    dialogs = FakeDialogs()
    host = FakeHost()
    status, summary = _finder(["neutralise", "--review-file", str(target)], home, dialogs, host)
    assert status == ExitStatus.USAGE
    assert "works only on the file review.xlsx of a run folder" in str(summary["message"])
    assert dialogs.shown == [] and host.reasons == [], "refused before any confirmation"
    assert outputs(home) == []
    ((text, success),) = dialogs.reports[-1:]
    assert not success and "review.xlsx" in text


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-05")
def test_a_newer_copy_of_the_review_stops_the_run(home: Path) -> None:  # noqa: F811
    review = _prepared(home)
    copy = review.with_name("review2.xlsx")
    shutil.copy(review, copy)
    later = review.stat().st_mtime + 60
    os.utime(copy, (later, later))
    status, summary = _finder(["neutralise", "--review-file", str(review)], home, FakeDialogs())
    assert status == ExitStatus.REFUSED
    assert "newer than review.xlsx" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("SR-05")
def test_an_older_copy_of_the_review_is_reported(home: Path) -> None:  # noqa: F811
    review = _prepared(home)
    copy = review.with_name("review copy.numbers")
    copy.mkdir()  # a Numbers document can be a folder
    earlier = review.stat().st_mtime - 60
    os.utime(copy, (earlier, earlier))
    status, summary = _finder(["neutralise", "--review-file", str(review)], home, FakeDialogs())
    assert status == ExitStatus.OK, summary
    report = (review.parent / "report.md").read_text()
    assert "1 other spreadsheet(s) in the run folder may hold original values" in report


@pytest.mark.req("FR-40")
def test_a_copy_without_the_review_file_stops_the_run(home: Path) -> None:  # noqa: F811
    review = _prepared(home)
    run_id = review.parent.name
    review.rename(review.with_name("review copy.xlsx"))
    (review.parent / "~$review.xlsx").write_bytes(b"lock file of an open document")
    status, summary = _finder(["neutralise", "--run", run_id], home, FakeDialogs())
    assert status == ExitStatus.REFUSED
    assert "newer than review.xlsx" in str(summary["message"])
