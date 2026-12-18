# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: ``secretum check`` before sending (use case U4) and refused files.

``check`` is not a human-only operation: it runs without a terminal, as an agent
skill would run it (SR-07).
"""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

import pytest

from tests.acceptance.conftest import Runs
from tests.acceptance.host import FINDINGS, FIXTURES, OK, STUDY, Host
from tests.acceptance.oracle import STUDY99_SOURCES, entities

SOURCE = FIXTURES / "source"


def _values(name: str) -> set[str]:
    return {e.value for r in ("v1.0", "v1.1") for e in entities(name, release=r)}


def _assert_no_value(output: str, name: str) -> None:
    leaked = [v for v in _values(name) if len(v) > 3 and v in output]
    assert not leaked, "the check output quotes original values"


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-48")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize("name", STUDY99_SOURCES)
def test_check_of_a_source_file_fails_without_quoting_values(host: Host, name: str) -> None:
    source = host.add_source(SOURCE / name)
    result = host.run("check", "--json", "--study", STUDY, source)
    assert result.status == FINDINGS, "denylist terms and detections fail the check"
    summary = result.summary
    assert summary["command"] == "check" and summary["exit_status"] == FINDINGS
    assert summary["status"] == "findings"
    _assert_no_value(result.output, name)
    assert name not in result.stdout, "the JSON summary names no file"


# Issue #57: on some days only, the date of the run ID in the exported file name is
# taken for a place. Not strict here, because the result depends on today's date; the
# deterministic case below is strict. Deviation DEV-2026-005.
RUN_DATE_TAKEN_FOR_A_PLACE = pytest.mark.xfail(
    strict=False, reason="issue #57: on some days the run ID date in the name is a place"
)


@pytest.mark.req("FR-45")
@pytest.mark.parametrize(
    "name",
    [
        pytest.param("ae-narrative.txt", marks=RUN_DATE_TAKEN_FOR_A_PLACE),
        "subject-listing-utf8.csv",
        "site-list.xlsx",
    ],
)
def test_check_of_a_neutralised_file_passes(runs: Runs, name: str) -> None:
    done = runs[name]
    assert done.exported, "the run's own check passed"
    result = runs.host.run("check", "--json", "--study", done.study, done.exported[0])
    assert result.status == OK, result.output
    assert result.summary["status"] == "ok"


@pytest.mark.xfail(strict=True, reason="issue #57: the run ID date in the name is a place")
@pytest.mark.req("FR-45")
@pytest.mark.req("FR-47")
def test_check_passes_whatever_the_date_of_the_run_id_in_the_name(runs: Runs) -> None:
    """The exported file under the name Secretum gives it on another day: the run ID
    in the name is not personal data, whatever its date."""
    done = runs["ae-narrative.txt"]
    assert done.exported, "the run's own check passed"
    named = runs.host.sources / "ae-narrative.2026-12-18_R0001.txt"  # failed on main
    shutil.copyfile(done.exported[0], named)
    result = runs.host.run("check", "--json", "--study", done.study, named)
    assert result.status == OK, result.output


@pytest.mark.req("FR-45")
def test_check_reports_codes_properties_comments_and_tracked_changes(host: Host) -> None:
    source = host.add_source(SOURCE / "word-fragmentation-traps.docx")
    result = host.run("check", "--study", STUDY, source)
    assert result.status == FINDINGS
    text = result.output.lower()
    for item in ("comment", "tracked change", "author"):
        assert item in text, f"the check reports {item}s for review"


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-68")
def test_possible_rpps_number_is_reported_and_does_not_fail_the_check(host: Host) -> None:
    number = _luhn_complete("1099987654")  # 11 digits, starts with 10, valid key
    source = host.sources / "note.txt"
    source.write_text(f"Numéro de dossier : {number}.\n", encoding="utf-8")
    result = host.run("check", "--study", STUDY, source)
    assert result.status == OK, "a possible RPPS number does not fail the check"
    assert "rpps" in result.output.lower(), "it is reported for a check by hand"
    assert number not in result.output


@pytest.mark.req("FR-45")
def test_codes_left_in_a_file_are_reported_without_failing(host: Host) -> None:
    source = host.sources / "suivi.txt"
    source.write_text("Le centre {SITE_01} a inclus {PATIENT_0001}.\n", encoding="utf-8")
    result = host.run("check", "--study", STUDY, source)
    assert result.status == OK, result.output
    assert "2" in result.output and "code" in result.output.lower()


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
def test_denylist_term_in_the_file_name_fails_the_check(host: Host) -> None:
    source = host.sources / "Velmorance Pharma notes.txt"
    source.write_text("Compte rendu sans donnée.\n", encoding="utf-8")
    result = host.run("check", "--study", STUDY, source)
    assert result.status == FINDINGS
    assert "Velmorance" not in result.output


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
def test_denylist_term_in_raw_xml_is_found(host: Host) -> None:
    """A term hidden in a part's raw XML (custom property) fails the check."""
    neutral = host.sources / "neutral.docx"
    _write_docx(neutral, body="Compte rendu.", custom_property="VLM-2817-202")
    result = host.run("check", "--study", STUDY, neutral)
    assert result.status == FINDINGS


# Refusals ---------------------------------------------------------------------------


@pytest.mark.req("FR-25")
@pytest.mark.req("SR-11")
def test_source_holding_a_code_is_refused(host: Host) -> None:
    source = host.sources / "already.txt"
    source.write_text("Promoteur : {SPONSOR}. Centre : Clinique des Tilleuls.\n", "utf-8")
    result = host.run("neutralise", "--study", STUDY, source)
    assert result.status not in (OK, FINDINGS)
    assert host.run_ids() == set() or all(
        not (host.run_dir(r) / "review.xlsx").exists() for r in host.run_ids()
    )
    assert "Tilleuls" not in result.output


@pytest.mark.req("FR-61")
@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    ("origin", "renamed"),
    [
        ("protocol-synopsis.docx", "synopsis.txt"),
        ("site-list.xlsx", "site-list.docx"),
        ("protocol-synopsis.docx", "synopsis.xlsx"),
        ("ae-narrative.txt", "narrative.pdf"),
        ("ae-narrative.txt", "narrative.pptx"),
        ("subject-listing-utf8.csv", "listing.docx"),
    ],
)
def test_unsupported_or_mismatched_file_is_refused(host: Host, origin: str, renamed: str) -> None:
    source = host.add_source(SOURCE / origin, renamed)
    for command in (("neutralise", "--study", STUDY), ("check", "--study", STUDY)):
        result = host.run(*command, source)
        assert result.status not in (OK, FINDINGS), f"{command[0]} refuses the file"
        assert renamed not in result.output, "the message never repeats the file name"
    assert list(host.outputs.iterdir()) == []


@pytest.mark.req("FR-54")
@pytest.mark.req("SR-11")
def test_csv_of_undeterminable_encoding_is_refused(host: Host) -> None:
    source = host.sources / "listing.csv"
    source.write_bytes("Nom;Prénom\nDupont;Zoé\n".encode("utf-16"))
    result = host.run("neutralise", "--study", STUDY, source)
    assert result.status not in (OK, FINDINGS)


# Helpers ----------------------------------------------------------------------------


def _luhn_complete(digits: str) -> str:
    for key in "0123456789":
        candidate = digits + key
        total = 0
        for index, char in enumerate(reversed(candidate)):
            value = int(char) * (2 if index % 2 else 1)
            total += value - 9 if value > 9 else value
        if total % 10 == 0:
            return candidate
    raise AssertionError


def _write_docx(path: Path, body: str, custom_property: str) -> None:
    """A minimal Word package written by hand (ECMA-376), with one custom property."""
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ct = "application/vnd.openxmlformats"
    props = "http://schemas.openxmlformats.org/officeDocument/2006"
    parts = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="{ct}-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            f'ContentType="{ct}-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/docProps/custom.xml" '
            f'ContentType="{ct}-officedocument.custom-properties+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{r}/officeDocument" Target="word/document.xml"/>'
            f'<Relationship Id="rId2" Type="{r}/custom-properties" Target="docProps/custom.xml"/>'
            "</Relationships>"
        ),
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<w:document xmlns:w="{w}"><w:body><w:p><w:r><w:t>{body}</w:t></w:r></w:p>'
            "</w:body></w:document>"
        ),
        "docProps/custom.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Properties xmlns="{props}/custom-properties" '
            f'xmlns:vt="{props}/docPropsVTypes">'
            '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="Study">'
            f"<vt:lpwstr>{custom_property}</vt:lpwstr></property></Properties>"
        ),
    }
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        for name, text in parts.items():
            package.writestr(name, text)
