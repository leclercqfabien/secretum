# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Two-step neutralisation, human gate and check override (FR-40, FR-46, SR-06, SR-07)."""

import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from secretum import runner
from secretum.check import CheckResult, Finding
from secretum.environment import EnvironmentRefused
from secretum.exitcodes import ExitStatus
from secretum.runlog import read_entries
from tests.integration.test_neutralise_command import (  # noqa: F401
    Terminal,
    apply,
    home,
    outputs,
    prepare,
    run,
    run_folder,
)
from tests.unit.test_cli import FakeHost

NARRATIVE = "IA/Confidentiel/ae-narrative.txt"


def _decide(folder: Path, rejected: dict[str, str], additions: list[tuple[str, str]]) -> None:
    """Reject the rows whose code is a key of *rejected*; add *additions*."""
    path = folder / "review.xlsx"
    workbook = load_workbook(path)
    for row in workbook["Review"].iter_rows(min_row=2):
        if row[3].value in rejected:
            row[7].value = rejected[row[3].value]
    for term, category in additions:
        workbook["Add"].append([term, category])
    workbook.save(path)


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-47")
def test_review_decisions_are_applied(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    folder = run_folder(home)
    _decide(
        folder,
        {"{DATE_0001}": "reject"},
        [("Rémi Castaing", "PERSON"), ("toulouse", "LOCATION")],
    )
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    (exported,) = outputs(home)
    text = exported.read_text(encoding="utf-8")
    # Rejected: left in clear text, and the check passes anyway.
    assert "née le 15 octobre 1946" in text
    # Added: replaced wherever they appear, with the next free numbers.
    assert "Rémi Castaing" not in text and "{PERSON_0001}" in text
    assert "Toulouse" not in text and text.count("{LOCATION_0001}") == 2
    # Accepted: the code shown in the review file.
    assert "incluse le {DATE_0002}" in text and "{DATE_0001}" not in text
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert "- Rejected: 1" in report and "- Added: 2" in report
    assert "No review file" not in report
    mapping = json.loads((folder / "mapping.json").read_text(encoding="utf-8"))
    assert "{DATE_0001}" not in mapping["codes"]
    assert not (folder / "source").exists()


@pytest.mark.req("SR-07")
def test_applying_decisions_needs_an_interactive_terminal(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    host = FakeHost()
    status, summary, _ = run(["neutralise", "--run", run_id], home, io.StringIO(run_id), host)
    assert status == ExitStatus.NOT_CONFIRMED
    assert "interactive terminal" in str(summary["message"])
    assert host.reasons == []  # stopped before authentication
    assert not (run_folder(home) / "mapping.json").exists()
    assert outputs(home) == []


@pytest.mark.req("SR-06")
@pytest.mark.parametrize(("typed", "authenticated"), [("2027-01-01_R9999", True), (None, False)])
def test_applying_decisions_needs_confirmation_and_authentication(
    home: Path,  # noqa: F811
    typed: str | None,
    authenticated: bool,
) -> None:
    run_id = prepare(home / NARRATIVE, home)
    host = FakeHost(authenticated=authenticated)
    status, _, _ = run(
        ["neutralise", "--run", run_id], home, Terminal(f"{typed or run_id}\n"), host
    )
    assert status == ExitStatus.NOT_CONFIRMED
    assert host.reasons == (
        [] if typed else [f"Secretum: apply the review decisions for run {run_id}"]
    )
    assert not (run_folder(home) / "mapping.json").exists()
    entries = read_entries(home / "IA/Secretum/logs")
    assert (entries[-1].operation, entries[-1].result) == ("neutralise", "not_confirmed")


@pytest.mark.req("FR-40")
def test_decisions_are_refused_when_the_lists_changed(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    denylist = home / "IA/Secretum/STUDY-99/denylist.txt"
    denylist.write_text(denylist.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "the lists" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("FR-40")
def test_decisions_are_refused_when_the_source_copy_changed(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    (copy,) = (run_folder(home) / "source").iterdir()
    copy.chmod(0o600)
    copy.write_bytes(copy.read_bytes() + b"\n")
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "was changed" in str(summary["message"])


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_decisions_are_applied_once_and_bad_files_stop_the_run(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    _decide(run_folder(home), {"{SPONSOR}": "reject"}, [])  # a denylist match
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "denylist" in str(summary["message"])
    assert "Velmorance" not in str(summary)
    _decide(run_folder(home), {"{SPONSOR}": ""}, [])
    assert apply(run_id, home)[0] == ExitStatus.OK
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "already applied" in str(summary["message"])


@pytest.mark.req("FR-48")
def test_run_and_study_cannot_be_mixed(home: Path) -> None:  # noqa: F811
    status, _, _ = run(
        ["neutralise", "--run", "2027-01-12_R0001", "--study", "STUDY-99"], home, Terminal()
    )
    assert status == ExitStatus.USAGE
    assert run(["neutralise", "--run", "../../etc"], home, Terminal("../../etc\n"))[0] in (
        ExitStatus.REFUSED,
        ExitStatus.NOT_CONFIRMED,
    )


def _unwritable(*args: object) -> None:
    raise EnvironmentRefused("the outputs folder cannot be written")


def _failed_run(home: Path, monkeypatch: pytest.MonkeyPatch) -> str:  # noqa: F811
    failing = CheckResult((), (Finding("detection", "PERSON", "text", "presidio:PER"),), 0, {})
    monkeypatch.setattr(runner, "check_file", lambda *args, **kwargs: failing)
    run_id = prepare(home / NARRATIVE, home)
    assert apply(run_id, home)[0] == ExitStatus.FINDINGS
    assert outputs(home) == []
    return run_id


def _override(
    run_id: str,
    justification: str,
    home: Path,  # noqa: F811
    stdin: io.StringIO | None = None,
) -> tuple[int, dict[str, object], str]:
    return run(
        ["check", "--override", run_id, "--justification", justification],
        home,
        Terminal(run_id + "\n") if stdin is None else stdin,
    )


@pytest.mark.req("FR-46")
@pytest.mark.req("FR-47")
@pytest.mark.req("FR-43")
def test_failed_check_is_overridden_with_a_justification(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    reason = "Common word taken for a name by the model; read by hand."
    status, _, err = _override(run_id, reason, home)
    assert status == ExitStatus.OK, err
    (exported,) = outputs(home)
    assert exported.name.endswith(f".{run_id}.txt")
    folder = run_folder(home)
    assert not any(p.name.endswith(".txt") for p in folder.iterdir())
    assert not (folder / "source").exists()
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert f"justification: {reason}" in report and "- Override: by " in report
    entry = read_entries(home / "IA/Secretum/logs")[-1]
    assert (entry.operation, entry.result, entry.run_id) == ("check", "ok", run_id)
    assert entry.message.endswith(f"check overridden; justification: {reason}")
    # Once at most.
    status, _, _ = _override(run_id, reason, home)
    assert status == ExitStatus.REFUSED


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    "justification",
    ["too short", "Checked with Velmorance Pharma, nothing left.", "Call 06 39 98 12 34 first."],
)
def test_justification_holding_a_value_is_refused(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    justification: str,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    status, summary, _ = _override(run_id, justification, home)
    assert status == ExitStatus.REFUSED
    assert "Velmorance" not in str(summary) and "06 12" not in str(summary)
    assert outputs(home) == []
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    assert "Velmorance" not in log and "06 12" not in log


@pytest.mark.req("SR-07")
def test_override_needs_a_person(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    run_id = _failed_run(home, monkeypatch)
    status, _, _ = _override(run_id, "A justification long enough.", home, io.StringIO(run_id))
    assert status == ExitStatus.NOT_CONFIRMED
    assert outputs(home) == []
    status, _, _ = run(["check", "--override", run_id], home, Terminal(run_id + "\n"))
    assert status == ExitStatus.USAGE


@pytest.mark.req("FR-46")
def test_a_passed_check_cannot_be_overridden(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    assert apply(run_id, home)[0] == ExitStatus.OK
    status, _, _ = _override(run_id, "Nothing to override here.", home)
    assert status == ExitStatus.REFUSED


@pytest.mark.req("FR-49")
def test_decisions_are_refused_when_the_participant_pattern_changed(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    (home / "IA/Secretum/STUDY-99/study.toml").write_text('participant_pattern = "202-NNN"\n')
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "participant pattern" in str(summary["message"])


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_an_interrupted_second_step_can_be_run_again(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = prepare(home / NARRATIVE, home)

    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(runner, "render_run_report", broken)
        assert apply(run_id, home)[0] == ExitStatus.INTERNAL_ERROR
    assert outputs(home) == []
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    assert len(outputs(home)) == 1
    assert not (run_folder(home) / "source").exists()


@pytest.mark.req("FR-47")
def test_a_failed_export_is_retried_with_the_checked_file(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = prepare(home / NARRATIVE, home)
    with monkeypatch.context() as patched:
        patched.setattr(runner, "_export", _unwritable)
        status, summary, _ = apply(run_id, home)
        assert status == ExitStatus.REFUSED and "cannot be written" in str(summary["message"])
    assert outputs(home) == []
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    assert len(outputs(home)) == 1


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-11")
def test_a_changed_transformed_file_is_never_exported(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    (transformed,) = [p for p in run_folder(home).iterdir() if p.suffix == ".txt"]
    transformed.write_text("edited after the check\n", encoding="utf-8")
    status, summary, _ = _override(run_id, "A justification long enough.", home)
    assert status == ExitStatus.REFUSED and "changed after the check" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("FR-46")
def test_a_failed_override_export_can_be_tried_again(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    with monkeypatch.context() as patched:
        patched.setattr(runner, "_export", _unwritable)
        assert _override(run_id, "A justification long enough.", home)[0] == ExitStatus.REFUSED
    assert outputs(home) == []
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    assert "- Override: none" in report
    assert _override(run_id, "A justification long enough.", home)[0] == ExitStatus.OK


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-04")
def test_justification_holding_an_added_term_is_refused(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failing = CheckResult((), (Finding("detection", "PERSON", "text", "presidio:PER"),), 0, {})
    monkeypatch.setattr(runner, "check_file", lambda *args, **kwargs: failing)
    run_id = prepare(home / NARRATIVE, home)
    _decide(run_folder(home), {}, [("Rémi Castaing", "PERSON")])
    assert apply(run_id, home)[0] == ExitStatus.FINDINGS
    status, _, _ = _override(run_id, "Checked by hand with remi castaing.", home)
    assert status == ExitStatus.REFUSED
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    assert "castaing" not in log.casefold()


@pytest.mark.req("SR-05")
def test_no_source_copy_is_left_when_step_one_fails(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(runner, "write_review", broken)
    status, _, _ = run(["neutralise", "--study", "STUDY-99", str(home / NARRATIVE)], home)
    assert status == ExitStatus.INTERNAL_ERROR
    assert not (run_folder(home) / "source").exists()
