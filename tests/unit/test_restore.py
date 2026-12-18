# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Restore (FR-23, FR-26, FR-27), on the STUDY-99 restore set."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import secretum.restore
import secretum.storage
from secretum.io.textfile import EncodingError
from secretum.restore import (
    Anomaly,
    UnsupportedFormat,
    codes_in,
    restore_csv,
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
        ("{SITE_01", "altered", "{SITE_01}"),
        ("SITE_09}", "unknown", "{SITE_09}"),
        ("{SITE_09", "unknown", "{SITE_09}"),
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
@pytest.mark.req("SR-13")
@pytest.mark.parametrize(
    ("returned", "expected"),
    [
        ("notes.2027-01-12_R0001.md", "notes.restored-2027-01-12_R0001.md"),
        ("notes.md", "notes.restored-2027-01-12_R0001.md"),
        ("notes.2027-01-12_R0002.md", "notes.2027-01-12_R0002.restored-2027-01-12_R0001.md"),
    ],
)
def test_the_run_id_is_not_repeated_in_the_restored_name(
    tmp_path: Path, returned: str, expected: str
) -> None:
    destination = restored_path(tmp_path, returned, "2027-01-12_R0001")
    assert destination == tmp_path / "restored" / expected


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


@pytest.mark.req("SR-13")
def test_folder_swapped_for_the_outputs_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The destination folder is replaced by a link to the outputs folder after the first check."""
    returned = tmp_path / "returned.txt"
    returned.write_text(RETURNED, encoding="utf-8")
    outputs = tmp_path / "Sorties-IA"
    outputs.mkdir()
    destination = tmp_path / "restored" / "out.txt"
    make_dirs = secretum.restore.make_private_dirs

    def make_then_swap(folder: Path) -> None:
        make_dirs(folder)
        folder.rmdir()
        folder.symlink_to(outputs, target_is_directory=True)

    monkeypatch.setattr(secretum.restore, "make_private_dirs", make_then_swap)
    with pytest.raises(ValueError, match="SR-13"):
        restore_text_file(returned, destination, MAPPING, set(), outputs)
    assert list(outputs.iterdir()) == []


@pytest.mark.req("FR-26")
@pytest.mark.parametrize("suffix", [".docx", ".xlsx", ".pdf", ".TXT.zip"])
def test_unsupported_or_unreadable_files_are_refused(tmp_path: Path, suffix: str) -> None:
    returned = tmp_path / f"returned{suffix}"
    returned.write_bytes(b"PK")
    with pytest.raises(UnsupportedFormat):
        restore_text_file(returned, tmp_path / f"out{suffix}", MAPPING, set(), tmp_path / "o")
    assert not (tmp_path / f"out{suffix}").exists()


@pytest.mark.req("FR-26")
def test_encoding_and_line_endings_are_kept(tmp_path: Path) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_bytes(b"\xef\xbb\xbf{SITE_01}\r\nline\nend\r")
    destination = tmp_path / "restored" / "out.txt"
    restore_text_file(returned, destination, MAPPING, set(), tmp_path / "Sorties-IA")
    assert destination.read_bytes() == (
        b"\xef\xbb\xbf" + b"Clinique des Tilleuls" + b"\r\nline\nend\r"
    )


@pytest.mark.req("FR-26")
def test_windows_1252_is_kept(tmp_path: Path) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_bytes("{SITE_01} \u00e9t\u00e9\r\n".encode("cp1252"))
    destination = tmp_path / "restored" / "out.txt"
    restore_text_file(returned, destination, MAPPING, set(), tmp_path / "Sorties-IA")
    assert destination.read_bytes() == "Clinique des Tilleuls \u00e9t\u00e9\r\n".encode("cp1252")


POLISH_SITE = {"{SITE_01}": "Centre \u0141\u00f3d\u017a"}


@pytest.mark.req("FR-26")
def test_value_outside_the_encoding_is_refused(tmp_path: Path) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_bytes("{SITE_01} \u00e9t\u00e9".encode("cp1252"))
    destination = tmp_path / "restored" / "out.txt"
    with pytest.raises(EncodingError):
        restore_text_file(returned, destination, POLISH_SITE, set(), tmp_path / "o")
    assert not destination.parent.exists()


@pytest.mark.req("FR-26")
def test_missing_folders_are_private(tmp_path: Path) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_text("{SITE_01}", encoding="utf-8")
    destination = tmp_path / "Confidentiel" / "restored" / "out.txt"
    restore_text_file(returned, destination, MAPPING, set(), tmp_path / "Sorties-IA")
    for folder in (destination.parent, destination.parent.parent):
        assert folder.stat().st_mode & 0o777 == 0o700


@pytest.mark.req("FR-26")
def test_a_failed_write_leaves_no_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_text("{SITE_01}", encoding="utf-8")
    destination = tmp_path / "restored" / "out.txt"

    def broken_link(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(secretum.storage.os, "link", broken_link)
    with pytest.raises(OSError, match="disk full"):
        restore_text_file(returned, destination, MAPPING, set(), tmp_path / "Sorties-IA")
    assert list(destination.parent.iterdir()) == []


@pytest.mark.req("SR-13")
def test_outputs_folder_is_recognised_by_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A spelling the path comparison misses (case, normalisation, firmlink) is caught."""
    returned = tmp_path / "returned.txt"
    returned.write_text("{SITE_01}", encoding="utf-8")
    outputs = tmp_path / "Sorties-IA"
    (outputs / "sub").mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(outputs)
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self)
    with pytest.raises(ValueError, match="SR-13"):
        restore_text_file(returned, alias / "sub" / "out.txt", MAPPING, set(), outputs)
    assert list((outputs / "sub").iterdir()) == []


@pytest.mark.req("SR-13")
def test_no_folder_is_created_in_the_outputs_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    returned = tmp_path / "returned.txt"
    returned.write_text("{SITE_01}", encoding="utf-8")
    outputs = tmp_path / "Sorties-IA"
    outputs.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(outputs)
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self)
    with pytest.raises(ValueError, match="SR-13"):
        restore_text_file(returned, alias / "new" / "out.txt", MAPPING, set(), outputs)
    assert list(outputs.iterdir()) == []


@pytest.mark.req("FR-27")
def test_report_without_codes_or_anomalies() -> None:
    report = restore_report(restore_text("plain text", MAPPING, set()), "2027-01-12_R0001")
    assert "None." in report and "No anomalies found." in report
    assert "| --- |" not in report


@pytest.mark.req("SR-13")
@pytest.mark.req("FR-26")
def test_portable_fallback_outside_posix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from secretum import storage

    monkeypatch.setattr(storage, "_POSIX", False)
    returned = tmp_path / "returned.txt"
    returned.write_text("{SITE_01}\r\n", encoding="utf-8")
    outputs = tmp_path / "Sorties-IA"
    (outputs / "sub").mkdir(parents=True)
    destination = tmp_path / "restored" / "out.txt"
    restore_text_file(returned, destination, MAPPING, set(), outputs)
    assert destination.read_bytes() == b"Clinique des Tilleuls\r\n"
    with pytest.raises(FileExistsError):
        restore_text_file(returned, destination, MAPPING, set(), outputs)
    assert sorted(p.name for p in destination.parent.iterdir()) == ["out.txt"]
    alias = tmp_path / "alias"
    alias.symlink_to(outputs)
    with pytest.raises(ValueError, match="SR-13"):
        restore_text_file(returned, alias / "sub" / "out.txt", MAPPING, set(), outputs)
    assert list((outputs / "sub").iterdir()) == []


@pytest.mark.req("FR-26")
def test_csv_is_restored_field_by_field(tmp_path: Path) -> None:
    mapping = {"{SITE_01}": "Clinique des Tilleuls", "{SPONSOR}": "Velmorance; Pharma"}
    returned = tmp_path / "listing.csv"
    returned.write_bytes(b'Site;"Note"\r\n{SITE_01};"vu par {SPONSOR}"\r\n{SPONSOR};x\r\n')
    destination = tmp_path / "restored" / "listing.csv"
    result = restore_text_file(
        returned, destination, mapping, {"{SITE_01}", "{SPONSOR}", "{SITE_02}"}, tmp_path / "o"
    )
    assert destination.read_bytes() == (
        b'Site;"Note"\r\nClinique des Tilleuls;"vu par Velmorance; Pharma"\r\n'
        b'"Velmorance; Pharma";x\r\n'
    )
    assert result.restored == {"{SITE_01}": 1, "{SPONSOR}": 2}
    assert [(a.kind, a.code) for a in result.anomalies] == [("missing", "{SITE_02}")]


@pytest.mark.req("FR-26")
def test_unreadable_returned_csv_is_refused(tmp_path: Path) -> None:
    returned = tmp_path / "listing.csv"
    returned.write_bytes(b'a,b\n"{SITE_01},c\n')
    with pytest.raises(UnsupportedFormat, match="CSV"):
        restore_text_file(returned, tmp_path / "out.csv", MAPPING, set(), tmp_path / "o")
    assert not (tmp_path / "out.csv").exists()


@pytest.mark.req("FR-26")
def test_restore_csv_reports_altered_codes() -> None:
    result = restore_csv("a,b\n{SITE_1},{SITE_01}\n", MAPPING, {"{SITE_01}"})
    assert [(a.kind, a.likely_code) for a in result.anomalies] == [("altered", "{SITE_01}")]
