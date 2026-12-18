# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Two-step neutralisation, human gate and check override (FR-40, FR-46, SR-06, SR-07)."""

import hashlib
import io
import json
import stat
from pathlib import Path

import pytest
from openpyxl import load_workbook

from secretum import cli, runner
from secretum.check import CheckResult, Finding
from secretum.cli import main
from secretum.detect.matching import Detection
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
def test_applying_decisions_needs_authentication(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    host = FakeHost(authenticated=False)
    status, _, err = run(["neutralise", "--run", run_id], home, Terminal(), host)
    assert status == ExitStatus.NOT_CONFIRMED
    assert host.reasons == [f"Secretum: apply the review decisions for run {run_id}"]
    assert "rejected values stay in clear text" in err  # shown before Touch ID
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
        ["check", "--override", run_id],
        home,
        Terminal(justification + "\n") if stdin is None else stdin,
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
    assert not any(p.name.endswith(f".{run_id}.txt") for p in folder.iterdir())
    assert not (folder / "source").exists()
    record = (folder / "override.txt").read_bytes()
    assert reason in record.decode("utf-8")
    assert stat.S_IMODE((folder / "override.txt").stat().st_mode) == 0o600
    digest = hashlib.sha256(record).hexdigest()
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert "- Override: by " in report and f"override.txt, SHA-256 `{digest}`" in report
    assert reason not in report
    entry = read_entries(home / "IA/Secretum/logs")[-1]
    assert (entry.operation, entry.result, entry.run_id) == ("check", "ok", run_id)
    assert entry.message.endswith(f"check overridden; justification SHA-256 {digest}")
    # Once at most.
    status, _, _ = _override(run_id, reason, home)
    assert status == ExitStatus.REFUSED


@pytest.mark.req("FR-46")
def test_justification_length_is_checked(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    host = FakeHost()
    for justification in ("too short", "x" * 501, ""):
        status, _, _ = run(["check", "--override", run_id], home, Terminal(justification), host)
        assert status == ExitStatus.REFUSED
    assert host.reasons == []  # no Touch ID asked for a justification refused anyway
    assert outputs(home) == []
    assert not (run_folder(home) / "override.txt").exists()


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    "justification",
    ["Checked with Velmorance Pharma, nothing left.", "Call 06 39 98 12 34 first."],
)
def test_justification_holding_a_value_stays_in_the_run_folder(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    justification: str,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    status, summary, err = _override(run_id, justification, home)
    assert status == ExitStatus.OK, err
    assert justification in (run_folder(home) / "override.txt").read_text(encoding="utf-8")
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    for written in (str(summary), report, log):
        assert "Velmorance" not in written and "06 12" not in written


@pytest.mark.req("SR-07")
def test_override_needs_a_person(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    run_id = _failed_run(home, monkeypatch)
    status, _, _ = _override(run_id, "A justification long enough.", home, io.StringIO(run_id))
    assert status == ExitStatus.NOT_CONFIRMED
    assert outputs(home) == []
    assert not (run_folder(home) / "override.txt").exists()


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-04")
def test_justification_is_never_taken_from_the_command_line(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    status, summary, _ = run(
        ["check", "--override", run_id, "--justification", "Checked with Velmorance Pharma."],
        home,
        Terminal("A justification long enough.\n"),
    )
    assert status == ExitStatus.USAGE and "shell history" in str(summary["message"])
    assert "Velmorance" not in str(summary)
    assert outputs(home) == []


@pytest.mark.req("SR-06")
@pytest.mark.req("FR-46")
def test_justification_is_shown_before_authentication(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    err = io.StringIO()
    shown: list[str] = []

    class WatchingHost(FakeHost):
        def authenticate_user(self, reason: str) -> bool:
            shown.append(err.getvalue())
            return False

    status = main(
        ["check", "--override", run_id, "--json"],
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=WatchingHost(),
        stdout=io.StringIO(),
        stderr=err,
        stdin=Terminal("Common word taken for a name.\n"),
    )
    assert status == ExitStatus.NOT_CONFIRMED
    (before,) = shown
    assert "Justification for overriding the check" in before
    assert f"override the failed check for run {run_id}" in before
    assert "- Justification: Common word taken for a name." in before
    assert outputs(home) == []
    assert not (run_folder(home) / "override.txt").exists()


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
    assert not (run_folder(home) / "override.txt").exists()
    assert _override(run_id, "A justification long enough.", home)[0] == ExitStatus.OK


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


@pytest.mark.req("FR-46")
@pytest.mark.parametrize("report", [None, b"- Override: none\n- Override: none\n", b"\xff"])
def test_override_needs_a_readable_report(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    report: bytes | None,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    path = run_folder(home) / "report.md"
    if report is None:
        path.unlink()
    else:
        path.write_bytes(report)
    status, summary, _ = _override(run_id, "A justification long enough.", home)
    assert status == ExitStatus.REFUSED and "report" in str(summary["message"])
    assert outputs(home) == []
    assert not (run_folder(home) / "override.txt").exists()


class _FirstOnlyNer:
    """Stands in for Presidio: flags *value* at one place only, as a model may."""

    model_version = "fake"

    def __init__(self, *items: tuple[str, str, str]) -> None:
        self.items = items  # (text before, value, category)

    def detect(self, text: str) -> list[Detection]:
        found = []
        for before, value, category in self.items:
            at = text.find(before + value)
            if at != -1:
                start = at + len(before)
                found.append(Detection(start, start + len(value), category, f"presidio:{category}"))
        return found


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
def test_an_accepted_value_is_replaced_at_every_occurrence(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Anomaly #37 (decision of 17/12/2026): the model flags one occurrence of
    # "Toulouse" and one of "le"; both are accepted without a decision.
    ner = _FirstOnlyNer(("31500 ", "Toulouse", "LOCATION"), ("née ", "le", "PERSON"))
    monkeypatch.setattr(cli, "_presidio", lambda: ner)
    run_id = prepare(home / NARRATIVE, home)
    # The review file gives the number of occurrences that an accept replaces.
    rows = list(
        load_workbook(run_folder(home) / "review.xlsx")["Review"].iter_rows(values_only=True)
    )
    (toulouse,) = [row for row in rows if row[4] == "Toulouse"]
    assert toulouse[5] == 2 and str(toulouse[6]).startswith("[1 of 2 detected] ")
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    (exported,) = outputs(home)
    text = exported.read_text(encoding="utf-8")
    # At least 4 letters or digits: replaced wherever it appears, with its code.
    assert "Toulouse" not in text and text.count("{LOCATION_0001}") == 2
    # Fewer: replaced only where it was detected, and reported.
    assert "née {PERSON_0001}" in text and " le " in text
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    assert "| LOCATION | review:accepted | 1 |" in report
    assert "replaced only where detected (fewer than 4 letters or digits): 1" in report
