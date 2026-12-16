# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Restore (FR-23, FR-26, FR-27), on the STUDY-99 restore set."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from secretum.restore import (
    Anomaly,
    UnsupportedFormat,
    codes_in,
    restore_report,
    restore_text,
    restore_text_file,
    restored_path,
)
from tests.support.study99 import FIXTURE_ROOT, load_restore_expectation

RESTORE = FIXTURE_ROOT / "source" / "restore"
MAPPING: dict[str, str] = json.loads((RESTORE / "mapping.json").read_text(encoding="utf-8"))
NEUTRALISED = (RESTORE / "neutralised.md").read_text(encoding="utf-8")
RETURNED = (RESTORE / "returned.md").read_text(encoding="utf-8")
EXPECTED = load_restore_expectation()


@pytest.mark.req("FR-23")
def test_study99_restored_text() -> None:
    result = restore_text(RETURNED, MAPPING, codes_in(NEUTRALISED))
    assert result.text == EXPECTED.expected_restored_text
    assert result.restored == EXPECTED.restored


@pytest.mark.req("FR-23")
def test_study99_anomalies() -> None:
    result = restore_text(RETURNED, MAPPING, codes_in(NEUTRALISED))
    expected = [
        Anomaly(a.kind, a.reason, a.found, a.likely_code, a.code) for a in EXPECTED.anomalies
    ]
    assert sorted(result.anomalies, key=repr) == sorted(expected, key=repr)


@pytest.mark.req("FR-23")
@pytest.mark.parametrize(
    ("returned", "kind", "likely"),
    [
        ("{SPONSOR }", "altered", "{SPONSOR}"),
        ("{sponsor}", "altered", "{SPONSOR}"),
        ("{PROMOTEUR}", "altered", "{SPONSOR}"),
        ("{SITE_001}", "altered", "{SITE_01}"),
        ("{SITE_01", "altered", "{SITE_01}"),
        ("et SITE_01 ici", "altered", "{SITE_01}"),
        ("{ÉTUDE_0001}", "altered", "{STUDY_0001}"),
        ("{PERSON_0001}", "unknown", None),
        ("{SITE_9}", "unknown", "{SITE_09}"),
    ],
)
def test_altered_and_unknown_codes_are_reported_and_kept(
    returned: str, kind: str, likely: str | None
) -> None:
    result = restore_text(returned, MAPPING, set())
    assert result.text == returned, "an anomaly is never restored by guess"
    assert [(a.kind, a.likely_code) for a in result.anomalies] == [(kind, likely)]


@pytest.mark.req("FR-23")
@pytest.mark.parametrize(
    "text", ["{}", '{"key": 1}', "{foo}", "MAX_2 values", "a_1}", "x{SITE_01}y"]
)
def test_ordinary_text_is_not_an_anomaly(text: str) -> None:
    result = restore_text(text, MAPPING, set())
    if "{SITE_01}" in text:
        assert result.text == "xClinique des Tilleulsy"
    else:
        assert result.text == text
        assert result.anomalies == ()


@pytest.mark.req("FR-23")
def test_missing_codes() -> None:
    result = restore_text("{SPONSOR}", MAPPING, {"{SPONSOR}", "{SITE_01}", "{SITE_02}"})
    assert [(a.kind, a.code) for a in result.anomalies] == [
        ("missing", "{SITE_01}"),
        ("missing", "{SITE_02}"),
    ]


@pytest.mark.req("FR-27")
def test_report_holds_codes_and_counts_only() -> None:
    result = restore_text(RETURNED, MAPPING, codes_in(NEUTRALISED))
    report = restore_report(result, "2027-01-12_R0001", datetime(2027, 1, 20, tzinfo=UTC))
    assert "Run ID: 2027-01-12_R0001" in report
    assert "| SITE |" not in report  # no exact site code was restored
    assert "| PRODUCT | 2 |" in report
    assert "| INVESTIGATOR | 1 |" in report
    assert "`{CENTRE_04}`" in report and "`{SITE_04}`" in report
    for value in MAPPING.values():
        assert value not in report


@pytest.mark.req("FR-26")
def test_restore_text_file_to_the_sources_folder(tmp_path: Path) -> None:
    returned = tmp_path / "returned.md"
    returned.write_bytes(RETURNED.replace("\n", "\r\n").encode())
    destination = restored_path(tmp_path / "Confidentiel", returned.name, "2027-01-12_R0001")
    assert destination == (
        tmp_path / "Confidentiel" / "restored" / "returned.restored-2027-01-12_R0001.md"
    )
    result = restore_text_file(
        returned, destination, MAPPING, codes_in(NEUTRALISED), tmp_path / "Sorties-IA"
    )
    written = destination.read_bytes()
    assert written.decode() == EXPECTED.expected_restored_text.replace("\n", "\r\n")
    assert result.restored == EXPECTED.restored
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        restore_text_file(returned, destination, MAPPING, set(), tmp_path / "Sorties-IA")


@pytest.mark.req("FR-26")
@pytest.mark.req("SR-13")
def test_restore_never_writes_to_the_outputs_folder(tmp_path: Path) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_text(RETURNED, encoding="utf-8")
    outputs = tmp_path / "Sorties-IA"
    with pytest.raises(ValueError, match="SR-13"):
        restore_text_file(returned, outputs / "x.txt", MAPPING, set(), outputs)
    assert not outputs.exists()


@pytest.mark.req("FR-26")
def test_formats_not_yet_supported(tmp_path: Path) -> None:
    returned = tmp_path / "returned.docx"
    returned.write_bytes(b"PK")
    with pytest.raises(UnsupportedFormat):
        restore_text_file(returned, tmp_path / "out.docx", MAPPING, set(), tmp_path / "o")
