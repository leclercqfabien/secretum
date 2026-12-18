# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Purge of a run (FR-24, SR-05, SR-06, SR-07, SR-10)."""

import io
from pathlib import Path

import pytest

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
from tests.integration.test_review_flow import NARRATIVE, _failed_run
from tests.unit.test_cli import FakeHost


def purge(run_id: str, home: Path) -> tuple[int, dict[str, object], str]:  # noqa: F811
    return run(["purge", "--run", run_id], home, Terminal(run_id + "\n"))


@pytest.mark.req("FR-24")
@pytest.mark.req("SR-05")
@pytest.mark.req("SR-10")
def test_purge_deletes_the_files_holding_values(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    assert apply(run_id, home)[0] == ExitStatus.OK
    folder = run_folder(home)
    assert (folder / "mapping.json").exists() and (folder / "review.xlsx").exists()
    status, summary, err = purge(run_id, home)
    assert status == ExitStatus.OK, err
    assert "Time Machine" in str(summary["message"])
    # What is deleted is shown before Touch ID (SR-06).
    assert f"purge the run for run {run_id}" in err and "the override justification" in err
    # Kept: records without any value, so the run and its number stay on record.
    assert sorted(p.name for p in folder.iterdir()) == ["report.md", "run.json", "state.json"]
    assert len(outputs(home)) == 1  # the exported file holds codes only and stays
    entry = read_entries(home / "IA/Secretum/logs")[-1]
    assert (entry.operation, entry.result, entry.run_id) == ("purge", "ok", run_id)
    # Nothing can be applied, overridden or purged again.
    assert purge(run_id, home)[0] == ExitStatus.REFUSED
    assert apply(run_id, home)[0] == ExitStatus.REFUSED


@pytest.mark.req("FR-24")
def test_purge_of_a_run_waiting_for_review_or_override(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    folder = run_folder(home)
    assert any(p.suffix == ".txt" for p in folder.iterdir())  # failed check: file kept
    assert purge(run_id, home)[0] == ExitStatus.OK
    assert sorted(p.name for p in folder.iterdir()) == ["report.md", "run.json", "state.json"]
    status, _, _ = run(
        ["check", "--override", run_id],
        home,
        Terminal("A justification long enough.\n"),
    )
    assert status == ExitStatus.REFUSED
    assert outputs(home) == []


@pytest.mark.req("FR-24")
def test_purge_right_after_the_first_step(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    assert purge(run_id, home)[0] == ExitStatus.OK
    assert sorted(p.name for p in run_folder(home).iterdir()) == ["run.json", "state.json"]


@pytest.mark.req("SR-06")
@pytest.mark.req("SR-07")
def test_purge_needs_a_person(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    folder = run_folder(home)
    before = sorted(p.name for p in folder.iterdir())
    host = FakeHost()
    assert run(["purge", "--run", run_id], home, io.StringIO(run_id), host)[0] == (
        ExitStatus.NOT_CONFIRMED
    )
    assert host.reasons == []
    refusing = FakeHost(authenticated=False)
    assert run(["purge", "--run", run_id], home, Terminal(run_id + "\n"), refusing)[0] == (
        ExitStatus.NOT_CONFIRMED
    )
    assert sorted(p.name for p in folder.iterdir()) == before


@pytest.mark.req("FR-48")
def test_purge_of_an_unknown_run_is_refused(home: Path) -> None:  # noqa: F811
    assert purge("2027-01-12_R0042", home)[0] == ExitStatus.REFUSED
    assert run(["purge"], home, Terminal())[0] == ExitStatus.USAGE


@pytest.mark.req("FR-24")
@pytest.mark.parametrize("state", [None, b"not json"])
def test_purge_of_a_run_without_a_valid_state(home: Path, state: bytes | None) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    folder = run_folder(home)
    if state is None:  # a run made before the state file existed
        (folder / "state.json").unlink()
    else:
        (folder / "state.json").write_bytes(state)
    assert purge(run_id, home)[0] == ExitStatus.OK
    assert sorted(p.name for p in folder.iterdir()) == ["run.json", "state.json"]
    assert purge(run_id, home)[0] == ExitStatus.REFUSED


@pytest.mark.req("SR-06")
def test_no_authentication_is_asked_for_an_unknown_run(home: Path) -> None:  # noqa: F811
    host = FakeHost()
    status, _, _ = run(["purge", "--run", "2027-01-12_R0042"], home, Terminal(), host)
    assert status == ExitStatus.REFUSED
    assert host.reasons == []


@pytest.mark.req("FR-24")
@pytest.mark.req("SR-04")
def test_purge_deletes_the_override_justification(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    status, _, err = run(
        ["check", "--override", run_id],
        home,
        Terminal("Checked by hand, see notes.\n"),
    )
    assert status == ExitStatus.OK, err
    folder = run_folder(home)
    assert (folder / "override.txt").exists()
    assert purge(run_id, home)[0] == ExitStatus.OK
    assert sorted(p.name for p in folder.iterdir()) == ["report.md", "run.json", "state.json"]


@pytest.mark.req("FR-24")
@pytest.mark.req("SR-05")
def test_purge_deletes_copies_of_the_review(home: Path) -> None:  # noqa: F811
    # Found on the reference Mac (18/12/2026): copies of the review saved in the run
    # folder (an Excel export, a Numbers document) were left after the run.
    run_id = prepare(home / NARRATIVE, home)
    folder = run_folder(home)
    (folder / "review2.xlsx").write_bytes((folder / "review.xlsx").read_bytes())
    numbers = folder / "review.numbers"
    (numbers / "Data").mkdir(parents=True)  # a Numbers document can be a folder
    (numbers / "Index.zip").write_bytes(b"x")
    (folder / "notes.txt").write_text("kept: not a spreadsheet")
    assert purge(run_id, home)[0] == ExitStatus.OK
    assert not (folder / "review2.xlsx").exists() and not numbers.exists()
    assert (folder / "notes.txt").exists()
