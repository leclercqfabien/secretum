# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Restore of Word and Excel files (FR-23, FR-26, FR-27, SR-13)."""

import datetime
import io
import zipfile
from pathlib import Path

import openpyxl
import pytest

from secretum.detect.pipeline import Detector
from secretum.io.docx import WordPackage
from secretum.io.xlsx import ExcelPackage
from secretum.neutralise import neutralise_docx, neutralise_xlsx
from secretum.replace.mapping import CodeBook
from secretum.restore import UnsupportedFormat, codes_in, restore_package, restore_text_file
from tests.support.study99 import FIXTURE_ROOT
from tests.unit.test_pipeline import ALLOWLIST, DENYLIST

SOURCE = FIXTURE_ROOT / "source"


def _neutralised(name: str) -> tuple[bytes, dict[str, str]]:
    detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")
    book = CodeBook(DENYLIST)
    neutralise = neutralise_docx if name.endswith(".docx") else neutralise_xlsx
    data = neutralise((SOURCE / name).read_bytes(), detector, book).data
    return data, dict(book.table("2026-12-17_R0001", "STUDY-99").codes)


def _texts(data: bytes, name: str) -> list[str]:
    package = WordPackage(data) if name.endswith(".docx") else ExcelPackage(data)
    return [unit.text for unit in package.units()]


@pytest.mark.req("FR-26")
@pytest.mark.req("FR-23")
@pytest.mark.parametrize(
    "name",
    [
        "patient-information-sheet.docx",
        "interim-monitoring-report.docx",
        "word-fragmentation-traps.docx",
        "protocol-synopsis.docx",
        "site-list.xlsx",
    ],
)
def test_a_neutralised_office_file_is_restored_part_by_part(name: str) -> None:
    neutralised, mapping = _neutralised(name)
    restored, result = restore_package(neutralised, Path(name).suffix, mapping, mapping)
    texts = _texts(restored, name)
    assert not [code for text in texts for code in codes_in(text)], "every code restored"
    assert result.anomalies == ()
    assert sum(result.restored.values()) >= len(mapping)
    source = _texts((SOURCE / name).read_bytes(), name)
    assert len(texts) == len(source), "same parts, same structure"
    if name in ("patient-information-sheet.docx", "interim-monitoring-report.docx"):
        assert texts == source, "same spellings in the source: the text comes back whole"


@pytest.mark.req("FR-23")
@pytest.mark.req("FR-26")
def test_hyperlink_targets_and_image_names_are_restored() -> None:
    # Path-like texts are read with underscores as spaces for detection; restore
    # works on the stored text, where the code keeps its underscore.
    neutralised, mapping = _neutralised("word-fragmentation-traps.docx")
    restored, _ = restore_package(neutralised, ".docx", mapping, mapping)
    with zipfile.ZipFile(io.BytesIO(restored)) as package:
        xml = "".join(
            package.read(name).decode("utf-8")
            for name in package.namelist()
            if name.endswith((".xml", ".rels"))
        )
    assert not codes_in(xml)
    assert "mailto:marie.blanc@tilleuls-sante.example" in xml


@pytest.mark.req("FR-23")
@pytest.mark.req("FR-27")
def test_altered_codes_in_a_word_file_are_reported_and_kept() -> None:
    neutralised, mapping = _neutralised("patient-information-sheet.docx")
    code = next(c for c in mapping if c.startswith("{PERSON_"))
    altered = code.replace("{", "{ ").replace("_", "_")
    with zipfile.ZipFile(io.BytesIO(neutralised)) as package:
        parts = {name: package.read(name) for name in package.namelist()}
    parts["word/document.xml"] = parts["word/document.xml"].replace(
        code.encode(), altered.encode(), 1
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        for name, data in parts.items():
            package.writestr(name, data)
    _, result = restore_package(buffer.getvalue(), ".docx", mapping, mapping)
    assert [(a.kind, a.found, a.likely_code) for a in result.anomalies] == [
        ("altered", altered, code)
    ]


@pytest.mark.req("FR-26")
@pytest.mark.parametrize("suffix", [".docx", ".xlsx"])
def test_unreadable_office_files_are_refused_without_a_value(suffix: str) -> None:
    with pytest.raises(
        UnsupportedFormat,
        match=r"cannot be restored: the (Word|Excel) file is not a valid package$",
    ):
        restore_package(b"PK\x03\x04 not a package", suffix, {}, ())


@pytest.mark.req("FR-26")
@pytest.mark.req("SR-13")
def test_restore_text_file_writes_a_restored_word_file(tmp_path: Path) -> None:
    neutralised, mapping = _neutralised("patient-information-sheet.docx")
    returned = tmp_path / "returned.docx"
    returned.write_bytes(neutralised)
    destination = tmp_path / "Confidentiel" / "restored" / "returned.restored-R.docx"
    result = restore_text_file(returned, destination, mapping, mapping, tmp_path / "Sorties-IA")
    assert result.anomalies == ()
    source = _texts((SOURCE / "patient-information-sheet.docx").read_bytes(), ".docx")
    assert _texts(destination.read_bytes(), ".docx") == source


@pytest.mark.req("FR-26")
def test_a_date_cell_comes_back_as_text_a_known_limit() -> None:
    neutralised, mapping = _neutralised("site-list.xlsx")
    restored, _ = restore_package(neutralised, ".xlsx", mapping, mapping)
    source = openpyxl.load_workbook(SOURCE / "site-list.xlsx")["Centres VLM-2817-202"]["G2"]
    cell = openpyxl.load_workbook(io.BytesIO(restored))["Centres VLM-2817-202"]["G2"]
    assert isinstance(source.value, datetime.datetime)
    assert cell.value == source.value.strftime("%d/%m/%Y")
