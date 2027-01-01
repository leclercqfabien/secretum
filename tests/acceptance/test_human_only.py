# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: human-only operations (SR-06, SR-07), override (FR-46), purge (FR-24).

An agent runs commands without a terminal: every human-only operation shall refuse
it with status 7 and change nothing. The person at the Mac runs them at a terminal
and confirms with macOS authentication (emulated off macOS; cancelling it is
emulated too).
"""

from __future__ import annotations

import hashlib
import stat
import zipfile
from pathlib import Path

import pytest

from tests.acceptance.host import (
    FINDINGS,
    FIXTURES,
    NOT_CONFIRMED,
    OK,
    USAGE,
    Host,
    accept_yellow_cells,
    needs_emulated_person,
)

NARRATIVE = FIXTURES / "source" / "ae-narrative.txt"
# A fictitious file whose run fails the check, to exercise the override. Since the
# review rule of 30/12/2026 (FR-40), no file of the test set fails the check once its
# yellow cells are accepted. The override cases therefore use a STUDY-99 Word file that
# holds a Quick Parts glossary part (``word/glossary/document.xml``) naming the sponsor,
# which no relationship of the package reaches (left over by an editor): the replacement
# works on the parts of the document, while the denylist search of the check (FR-41 b)
# reads the raw XML of every part and fails. The precondition is asserted: if Secretum
# one day refuses this file at the first step (SR-11) or replaces that part, another
# failing case is needed.
BASE = FIXTURES / "source" / "patient-information-sheet.docx"
SPONSOR = "Velmorance Pharma"  # tests/fixtures/study99/lists/denylist.txt
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
GLOSSARY = (
    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    f'<w:glossaryDocument xmlns:w="{W}"><w:docParts><w:docPart><w:docPartPr>'
    f'<w:name w:val="Sponsor"/></w:docPartPr><w:docPartBody><w:p><w:r>'
    f"<w:t>{SPONSOR}</w:t></w:r></w:p></w:docPartBody></w:docPart></w:docParts>"
    f"</w:glossaryDocument>"
)


def _with_building_block(target: Path) -> Path:
    """Copy BASE with a glossary part that no relationship reaches."""
    with zipfile.ZipFile(BASE) as source, zipfile.ZipFile(target, "w") as out:
        for item in source.infolist():
            out.writestr(item, source.read(item.filename))
        out.writestr("word/glossary/document.xml", GLOSSARY)
    return target


JUSTIFICATION = "Checked by hand: the term left is in an unused building block."


def _snapshot(host: Host) -> dict[str, bytes]:
    files = {}
    for root in (host.data, host.outputs, host.sources):
        for path in root.rglob("*"):
            if path.is_file() and path.name != "secretum.log":
                files[str(path)] = path.read_bytes()
    return files


PROPOSE_NOT_AVAILABLE = pytest.mark.xfail(
    strict=True, reason="v1.1 (issue #40): the propose command is not available yet (status 5)"
)


@pytest.mark.req("SR-07")
@pytest.mark.req("FR-48")
@pytest.mark.parametrize(
    "operation",
    [
        "neutralise --run",
        "check --override",
        "purge --run",
        "restore --run",
        pytest.param("propose --validate", marks=PROPOSE_NOT_AVAILABLE),
    ],
)
def test_agent_without_terminal_cannot_run_a_human_only_operation(
    host: Host, operation: str
) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    returned = host.sources / "returned.txt"
    returned.write_text("{SPONSOR}\n", encoding="utf-8")
    proposal = host.study_dir() / "proposals" / "proposal.json"
    arguments = {
        "neutralise --run": ("neutralise", "--run", run_id),
        "check --override": ("check", "--override", run_id),
        "purge --run": ("purge", "--run", run_id),
        "restore --run": ("restore", "--run", run_id, str(returned)),
        "propose --validate": ("propose", "--validate", str(proposal)),
    }[operation]
    before = _snapshot(host)
    result = host.run(*arguments, "--json")
    assert result.status == NOT_CONFIRMED, f"{operation} without terminal"
    assert result.summary["exit_status"] == NOT_CONFIRMED
    assert _snapshot(host) == before, "nothing was read or changed"


@needs_emulated_person
@pytest.mark.req("SR-06")
@pytest.mark.req("FR-48")
def test_cancelled_authentication_changes_nothing(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    for review in host.data.glob(f"*/runs/{run_id}/review.xlsx"):
        accept_yellow_cells(review)
    before = _snapshot(host)
    result = host.second_step(run_id, decide_yellow=False, ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status == NOT_CONFIRMED
    assert run_id in result.output, "the run ID is shown before the authentication"
    assert _snapshot(host) == before
    purge = host.run_at_terminal("purge", "--run", run_id, env={"ACCEPTANCE_TOUCH_ID": "cancel"})
    assert purge.status == NOT_CONFIRMED
    assert _snapshot(host) == before


# Override ---------------------------------------------------------------------------


def _failed_run(host: Host) -> str:
    source = _with_building_block(host.sources / "information-sheet.docx")
    run_id = host.first_step(source)
    result = host.second_step(run_id)
    assert result.status == FINDINGS, "precondition: this run's check fails"
    assert SPONSOR not in result.output
    assert host.outputs_of(run_id) == []
    return run_id


@needs_emulated_person
@pytest.mark.req("FR-46")
@pytest.mark.req("FR-43")
@pytest.mark.req("FR-47")
@pytest.mark.req("SR-04")
def test_override_exports_the_checked_file_and_records_only_the_hash(host: Host) -> None:
    run_id = _failed_run(host)
    folder = host.run_dir(run_id)
    checked = next(p for p in folder.iterdir() if p.is_file() and run_id in p.name).read_bytes()
    result = host.run_at_terminal("check", "--override", run_id, typed=JUSTIFICATION + "\n")
    assert result.status == OK, result.output
    assert JUSTIFICATION in result.output, "the justification is shown before authentication"
    exported = host.outputs_of(run_id)
    assert len(exported) == 1 and exported[0].read_bytes() == checked
    override = folder / "override.txt"
    assert stat.S_IMODE(override.stat().st_mode) == 0o600
    digest = hashlib.sha256(override.read_bytes()).hexdigest()
    report = (folder / "report.md").read_text("utf-8")
    log = (host.data / "logs" / "secretum.log").read_text("utf-8")
    assert digest in report and digest in log
    assert JUSTIFICATION not in report and JUSTIFICATION not in log
    again = host.run_at_terminal("check", "--override", run_id, typed=JUSTIFICATION + "\n")
    assert again.status not in (OK, FINDINGS), "a run is overridden once at most"


@needs_emulated_person
@pytest.mark.req("FR-46")
@pytest.mark.parametrize("typed", ["too short", "x" * 501])
def test_override_justification_length_is_checked(host: Host, typed: str) -> None:
    run_id = _failed_run(host)
    result = host.run_at_terminal("check", "--override", run_id, typed=typed + "\n")
    assert result.status not in (OK, FINDINGS)
    assert host.outputs_of(run_id) == []
    assert not (host.run_dir(run_id) / "override.txt").exists()


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-04")
def test_justification_on_the_command_line_is_refused(host: Host) -> None:
    result = host.run("check", "--override", "2027-01-12_R0001", "--justification", JUSTIFICATION)
    assert result.status == USAGE
    assert JUSTIFICATION not in result.output


@needs_emulated_person
@pytest.mark.req("FR-46")
def test_a_passed_check_cannot_be_overridden(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    assert host.second_step(run_id).status == OK
    result = host.run_at_terminal("check", "--override", run_id, typed=JUSTIFICATION + "\n")
    assert result.status not in (OK, FINDINGS)


# Purge ------------------------------------------------------------------------------


@needs_emulated_person
@pytest.mark.req("FR-24")
@pytest.mark.req("FR-22")
@pytest.mark.req("FR-43")
@pytest.mark.req("SR-05")
@pytest.mark.req("SR-10")
def test_purge_deletes_values_keeps_the_record_and_never_reuses_the_number(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    assert host.second_step(run_id).status == OK
    folder = host.run_dir(run_id)
    result = host.run_at_terminal("purge", "--run", run_id)
    assert result.status == OK, result.output
    left = {p.name for p in folder.iterdir()}
    assert left == {"run.json", "report.md", "state.json"}, "only files without values stay"
    assert host.outputs_of(run_id), "the exported file (codes only) stays"
    assert any(
        line["operation"] == "purge" and line["run_id"] == run_id and line["result"] == "ok"
        for line in host.log_lines()
    )
    assert host.run_at_terminal("purge", "--run", run_id).status not in (OK, FINDINGS)
    assert host.second_step(run_id).status not in (OK, FINDINGS)
    later = host.first_step(host.add_source(NARRATIVE, "again.txt"))
    assert later[-4:] > run_id[-4:], "a run number is never given twice"


@pytest.mark.req("SR-10")
def test_user_guide_warns_that_backups_may_keep_purged_tables() -> None:
    guide = (FIXTURES.parents[2] / "docs" / "user-guide" / "command-line.md").read_text("utf-8")
    assert "Time Machine" in guide and "encrypted" in guide
