# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Run report and operations log (FR-42, FR-43, SR-04)."""

import hashlib
import json
import os
import pwd
from datetime import UTC, datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from secretum.check import CheckResult, Finding
from secretum.environment import EnvironmentRefused
from secretum.exitcodes import DESCRIPTIONS, SPECIFIC_DESCRIPTIONS, ExitStatus
from secretum.report import ReviewCounts, RunReport, component_versions, render_run_report
from secretum.runlog import LOG_NAME, append_entry, read_entries
from tests.integration.test_neutralise_command import (  # noqa: F401
    apply,
    home,
    neutralise,
    prepare,
    run,
    run_folder,
)
from tests.support.new_study import CASES
from tests.support.study99 import FIXTURE_ROOT, load_all

ORIGINAL_VALUES = sorted(
    {e.value for truth in load_all().values() for e in truth.entities if len(e.value) > 3}
)


def _no_original_value(text: str) -> None:
    for value in ORIGINAL_VALUES:
        assert value not in text, "an original value is in the output"


@pytest.mark.req("FR-42")
@pytest.mark.req("SR-04")
def test_run_report_after_neutralise(home: Path) -> None:  # noqa: F811
    source = home / "IA/Confidentiel/ae-narrative.txt"
    status, _, _ = neutralise(source, home)
    assert status == ExitStatus.OK
    folder = run_folder(home)
    report = (folder / "report.md").read_text(encoding="utf-8")
    info = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert f"Run ID: {folder.name}" in report
    digest = hashlib.sha256((FIXTURE_ROOT / "source/ae-narrative.txt").read_bytes()).hexdigest()
    assert digest in report and info["mapping_sha256"] in report
    for name in ("secretum", "presidio-analyzer", "spacy", "spaCy models"):
        assert f"| {name} |" in report
    assert "| SITE | denylist |" in report
    assert "- Accepted:" in report and "- Rejected: 0" in report
    assert "Check: passed" in report and "Override: none" in report
    for list_name, sha in info["list_versions"].items():
        assert f"| {list_name} | `{sha}` |" in report
    _no_original_value(report)
    assert (folder / "report.md").stat().st_mode & 0o777 == 0o600


@pytest.mark.req("FR-42")
def test_report_of_a_failed_check_names_no_value() -> None:
    check = CheckResult(
        (Finding("denylist", "SPONSOR", "word/document.xml", "denylist"),), (), 3, {}
    )
    report = render_run_report(
        RunReport(
            run_id="2027-01-12_R0001",
            source_sha256="a" * 64,
            mapping_sha256="b" * 64,
            versions=component_versions(None),
            list_versions={},
            replacements={},
            review=ReviewCounts(accepted=0),
            check=check,
            export_allowed=False,
            created=datetime(2027, 1, 12, tzinfo=UTC),
        )
    )
    assert (
        "Check: FAILED" in report and "Export to the outputs folder: blocked by the check" in report
    )
    assert "SPONSOR in word/document.xml" in report
    assert "| spaCy models | not used |" in report
    assert report.count("None.") == 2


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-04")
def test_every_operation_is_logged(home: Path) -> None:  # noqa: F811
    sources = home / "IA/Confidentiel"
    neutralise(sources / "ae-narrative.txt", home)
    run(["check", "--study", "STUDY-99", str(sources / "ae-narrative.txt")], home)
    run(["check", "--study", "STUDY-99", str(sources / "absent.txt")], home)
    logs = home / "IA/Secretum/logs"
    entries = read_entries(logs)
    assert [(e.operation, e.result) for e in entries] == [
        ("neutralise", "ok"),
        ("neutralise", "ok"),
        ("check", "findings"),
        ("check", "refused"),
    ]
    assert entries[0].run_id == entries[1].run_id == run_folder(home).name
    assert entries[2].run_id is None
    assert all(e.user and e.time.endswith("+00:00") for e in entries)
    text = (logs / LOG_NAME).read_text(encoding="utf-8")
    _no_original_value(text)
    assert "ae-narrative" not in text and "STUDY-99" not in text
    assert (logs / LOG_NAME).stat().st_mode & 0o777 == 0o600
    assert logs.stat().st_mode & 0o777 == 0o700


@pytest.mark.req("FR-43")
def test_log_appends_and_reads(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    first = append_entry(logs, "restore", "ok", "restored", "2027-01-12_R0001")
    append_entry(logs, "purge", "refused", "not available")
    assert read_entries(logs)[0] == first
    assert len((logs / LOG_NAME).read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.req("FR-43")
def test_a_log_that_cannot_be_written_fails_the_command(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from secretum import cli

    def broken(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(cli, "append_entry", broken)
    source = home / "IA/Confidentiel/ae-narrative.txt"
    status, summary, _ = run(["check", "--study", "STUDY-99", str(source)], home)
    assert status == ExitStatus.FINDINGS  # the real status is kept
    assert "log cannot be written" in str(summary["message"])
    source_ok = home / "IA/Confidentiel/ae-narrative.txt"
    status, summary, _ = run(["neutralise", "--study", "STUDY-99", str(source_ok)], home)
    assert status == ExitStatus.INTERNAL_ERROR
    assert "the work was done but the log cannot be written" in str(summary["message"])


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-02")
def test_log_permissions_are_enforced(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir(mode=0o700)
    (logs / LOG_NAME).write_text("", encoding="utf-8")
    (logs / LOG_NAME).chmod(0o644)
    append_entry(logs, "check", "ok", "success")
    assert (logs / LOG_NAME).stat().st_mode & 0o777 == 0o600


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-02")
def test_a_log_that_is_a_link_is_refused(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir(mode=0o700)
    elsewhere = tmp_path / "elsewhere.log"
    elsewhere.write_text("", encoding="utf-8")
    (logs / LOG_NAME).symlink_to(elsewhere)
    with pytest.raises(EnvironmentRefused):
        append_entry(logs, "check", "ok", "success")
    assert elsewhere.read_text(encoding="utf-8") == ""


@pytest.mark.req("FR-43")
def test_log_user_comes_from_the_system(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USER", "someone-else")
    monkeypatch.setenv("LOGNAME", "someone-else")
    entry = append_entry(tmp_path / "logs", "check", "ok", "success")
    assert entry.user == pwd.getpwuid(os.getuid()).pw_name


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-04")
def test_refusals_are_logged_with_fixed_messages(home: Path) -> None:  # noqa: F811
    sources = home / "IA/Confidentiel"
    pdf = sources / "Velmorance Pharma notes.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    run(["neutralise", "--study", "STUDY-99", str(pdf)], home)
    run(["neutralise", "--study", "STUDY-99", str(sources / "absent.txt")], home)
    run(["purge", "--run", "2027-01-12_R0001"], home)  # no such run
    entries = read_entries(home / "IA/Secretum/logs")
    assert [e.result for e in entries] == ["refused", "refused", "refused"]
    assert {e.message for e in entries} <= {*DESCRIPTIONS.values(), *SPECIFIC_DESCRIPTIONS}
    text = (home / "IA/Secretum/logs" / LOG_NAME).read_text(encoding="utf-8")
    assert "Velmorance" not in text and ".pdf" not in text and "STUDY-99" not in text


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-04")
def test_a_malformed_log_is_refused_without_quoting_it(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / LOG_NAME).write_text('{"user": "Velmorance"\n', encoding="utf-8")
    with pytest.raises(EnvironmentRefused) as error:
        read_entries(logs)
    assert "Velmorance" not in str(error.value)


@pytest.mark.req("FR-67")
@pytest.mark.req("FR-42")
def test_report_says_when_the_participant_pattern_is_missing() -> None:
    def render(defined: bool) -> str:
        return render_run_report(
            RunReport(
                run_id="2027-01-12_R0001",
                source_sha256="a" * 64,
                mapping_sha256="b" * 64,
                versions=component_versions(None),
                list_versions={},
                replacements={},
                review=ReviewCounts(accepted=0),
                check=CheckResult((), (), 0, {}),
                export_allowed=True,
                participant_pattern_defined=defined,
            )
        )

    assert "Participant number pattern: defined" in render(True)
    assert "NOT DEFINED" in render(False)


@pytest.mark.req("FR-42")
@pytest.mark.req("FR-04")
@pytest.mark.req("FR-82")
@pytest.mark.parametrize("english", [True, False])
def test_report_gives_the_language_and_the_use_of_the_french_list(
    home: Path,  # noqa: F811
    english: bool,
) -> None:
    settings = home / "IA/Secretum/STUDY-99/study.toml"
    in_france = "true" if english else "false"
    with settings.open("a", encoding="utf-8") as handle:
        handle.write(f"sites_in_france = {in_france}\n")
    document = CASES[0].source if english else home / "IA/Confidentiel/ae-narrative.txt"
    run_id = prepare(document, home)
    path = run_folder(home) / "review.xlsx"
    workbook = load_workbook(path)
    for row in workbook["Review"].iter_rows(min_row=2):
        row[7].value = row[7].value or "accept"
    workbook.save(path)
    apply(run_id, home)
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    language = "English" if english else "French"
    used = "looked for (FR-82)" if english else "NOT looked for"
    assert f"- Main language of the document: {language}\n" in report
    assert f"- French towns and hospitals: {used}" in report


@pytest.mark.req("FR-42")
def test_model_version_is_known_before_any_text() -> None:
    from secretum.detect.presidio import PresidioNer

    assert PresidioNer().model_version.startswith("fr_core_news_md-")
