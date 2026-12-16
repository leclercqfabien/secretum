# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Run report and operations log (FR-42, FR-43, SR-04)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from secretum.check import CheckResult, Finding
from secretum.exitcodes import ExitStatus
from secretum.report import ReviewCounts, RunReport, component_versions, render_run_report
from secretum.runlog import LOG_NAME, append_entry, read_entries
from tests.integration.test_neutralise_command import home, run, run_folder  # noqa: F401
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
    status, _, _ = run(["neutralise", "--study", "STUDY-99", str(source)], home)
    assert status == ExitStatus.OK
    folder = run_folder(home)
    report = (folder / "report.md").read_text(encoding="utf-8")
    info = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert f"Run ID: {folder.name}" in report
    digest = hashlib.sha256((FIXTURE_ROOT / "source/ae-narrative.txt").read_bytes()).hexdigest()
    assert digest in report and info["mapping_sha256"] in report
    for name in ("secretum", "presidio-analyzer", "spacy", "spaCy model"):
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
            exported=False,
            created=datetime(2027, 1, 12, tzinfo=UTC),
        )
    )
    assert "Check: FAILED" in report and "Exported to the outputs folder: no" in report
    assert "SPONSOR in word/document.xml" in report
    assert "| spaCy model | not used |" in report
    assert report.count("None.") == 2


@pytest.mark.req("FR-43")
@pytest.mark.req("SR-04")
def test_every_operation_is_logged(home: Path) -> None:  # noqa: F811
    sources = home / "IA/Confidentiel"
    run(["neutralise", "--study", "STUDY-99", str(sources / "ae-narrative.txt")], home)
    run(["check", "--study", "STUDY-99", str(sources / "ae-narrative.txt")], home)
    run(["check", "--study", "STUDY-99", str(sources / "absent.txt")], home)
    logs = home / "IA/Secretum/logs"
    entries = read_entries(logs)
    assert [(e.operation, e.result) for e in entries] == [
        ("neutralise", "ok"),
        ("check", "findings"),
        ("check", "refused"),
    ]
    assert entries[0].run_id == run_folder(home).name
    assert entries[1].run_id is None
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
    assert status == ExitStatus.INTERNAL_ERROR
    assert "log cannot be written" in str(summary["message"])
