# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independent acceptance tests: postcodes and years found by the header of a table
column (FR-01 a, FR-02, FR-89 b).

Written from the SRS and the user guide (detection, "Column" rows) only, before reading
the implementation or its tests. Each case writes its own fictitious table, in CSV,
Excel and Word, with French and English headers and postcodes of several countries.
Beside the columns of postcodes and years, columns hold the same digits without being
a postcode or a year (patients per year, doses, batch numbers): they stay in clear text
("replaced only in such cells", user guide; FR-89: "2018" in an address, not the year
2018)."""

from __future__ import annotations

import csv
import re
import zipfile
from pathlib import Path

import openpyxl
import pytest
from defusedxml import ElementTree

from tests.acceptance.host import OK, Host, needs_emulated_person
from tests.acceptance.oracle import decide, read_review

CODE = re.compile(r"^\{[A-Z]+(_\d+)?\}$")


def _review(host: Host, run_id: str) -> list[dict[str, object]]:
    return read_review(host.run_dir(run_id) / "review.xlsx")


def _found(rows: list[dict[str, object]], category: str) -> dict[str, bool]:
    """Values of ``category`` in the review, with whether each needs a decision."""
    return {str(r["Value"]): bool(r["Needs decision"]) for r in rows if r["Category"] == category}


def _export(host: Host, source: Path) -> tuple[list[dict[str, object]], Path]:
    host.install_study()
    run_id = host.first_step(source)
    rows = _review(host, run_id)
    # These tables hold no other identifier: as a careful person, reject every value
    # that needs a decision (a header word, a country), and accept the rest.
    decide(host.run_dir(run_id) / "review.xlsx", {}, rest="reject")
    second = host.second_step(run_id, decide_yellow=False)
    assert second.status == OK, second.summary
    (output,) = host.outputs_of(run_id)
    return rows, output


def _check_columns(
    header: list[str],
    before: list[list[object]],
    after: list[list[object]],
    replaced: set[str],
) -> None:
    """Cells of the ``replaced`` columns hold a code; every other cell is unchanged."""
    assert len(after) == len(before)
    for old_row, new_row in zip(before, after, strict=True):
        for name, old, new in zip(header, old_row, new_row, strict=True):
            if name in replaced:
                assert isinstance(new, str) and CODE.match(new), (
                    f"column {name!r}: a cell of {len(str(old))} characters is not a code"
                )
            else:
                assert new == old, f"column {name!r}: a cell that is no postcode or year changed"


# CSV, French headers ------------------------------------------------------------------

CSV_HEADER = ["Pays", "Code postal", "Année de naissance", "Patients par an", "Dose (UI)"]
CSV_ROWS = [
    ["France", "35200", "1959", "2018", "5000"],
    ["Belgique", "2018", "1972", "1959", "2500"],
    ["Danemark", "8210", "1985", "1000", "1972"],
    ["Allemagne", "D-20099", "1964", "8210", "1000"],
    ["Royaume-Uni", "SW1A 1AA", "1990", "35", "2000"],
]


@needs_emulated_person
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-89")
def test_a_csv_file_with_french_headers(host: Host) -> None:
    source = host.sources / "sites-fr.csv"
    with source.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([CSV_HEADER, *CSV_ROWS])
    rows, output = _export(host, source)

    postcodes = _found(rows, "POSTCODE")
    for postcode in ("35200", "2018", "8210", "D-20099", "SW1A 1AA"):
        assert postcode in postcodes, f"postcode of {len(postcode)} characters"
        assert not postcodes[postcode], "a postcode found by its header needs no decision"
    dates = _found(rows, "DATE")
    for year in ("1959", "1972", "1985", "1964", "1990"):
        assert year in dates, "a year of birth is a date (FR-02)"

    with output.open(encoding="utf-8", newline="") as handle:
        table = list(csv.reader(handle))
    assert table[0] == CSV_HEADER
    _check_columns(CSV_HEADER, CSV_ROWS, table[1:], {"Code postal", "Année de naissance"})


# Excel, English headers, numbers stored as numbers ------------------------------------

XLSX_HEADER = [
    "Country",
    "Postcode",
    "Year of birth",
    "Date of diagnosis",
    "Patients per year",
    "Visit",
]
XLSX_ROWS: list[list[object]] = [
    ["United Kingdom", "EC1A 1BB", 1948, 2019, 2019, 3],
    ["Germany", 10115, 1961, 2021, 1961, 1],
    ["Denmark", 2100, 1977, 2020, 2100, 2],
    ["Belgium", 1000, 1983, 2018, 1000, 2],
    ["Netherlands", "1012 AB", 1955, 2022, 2022, 4],
]


@needs_emulated_person
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-89")
def test_an_excel_sheet_with_english_headers_and_numbers(host: Host) -> None:
    source = host.sources / "sites-en.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Sites"
    for row in (XLSX_HEADER, *XLSX_ROWS):
        sheet.append(row)
    book.save(source)
    rows, output = _export(host, source)

    postcodes = _found(rows, "POSTCODE")
    for postcode in ("EC1A 1BB", "10115", "2100", "1000", "1012 AB"):
        assert postcode in postcodes, f"postcode of {len(postcode)} characters"
        assert not postcodes[postcode], "a postcode found by its header needs no decision"
    dates = _found(rows, "DATE")
    for year in ("1948", "1961", "1977", "1983", "1955", "2019", "2021", "2020", "2018", "2022"):
        assert year in dates, "a year of birth or of diagnosis is a date (FR-02)"

    result = openpyxl.load_workbook(output)["Sites"]
    table = [list(row) for row in result.iter_rows(values_only=True)]
    assert table[0] == XLSX_HEADER
    _check_columns(
        XLSX_HEADER, XLSX_ROWS, table[1:], {"Postcode", "Year of birth", "Date of diagnosis"}
    )


# Word tables, German, French and English headers ---------------------------------------

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WORD_TABLES: list[tuple[list[str], list[list[str]]]] = [
    (
        ["Land", "PLZ", "Année de naissance", "Numéro de lot"],
        [["Deutschland", "80331", "1966", "1966"], ["Deutschland", "20099", "1971", "80331"]],
    ),
    (
        ["Country", "ZIP", "Year of birth", "Tablets per year"],
        [["United States", "02139", "1950", "1988"], ["United States", "94105", "1988", "730"]],
    ),
    (
        ["Pays", "CP", "Année de naissance", "Patients par an"],
        [["France", "37100", "1969", "37100"], ["Belgique", "4000", "1980", "1969"]],
    ),
]
WORD_REPLACED = {"PLZ", "ZIP", "CP", "Année de naissance", "Year of birth"}


def _cell(text: str) -> str:
    return f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"


def _write_docx(path: Path) -> None:
    body = "<w:p><w:r><w:t>Site list of the study</w:t></w:r></w:p>"
    for header, rows in WORD_TABLES:
        body += "<w:tbl>"
        for row in (header, *rows):
            body += "<w:tr>" + "".join(_cell(text) for text in row) + "</w:tr>"
        body += "</w:tbl><w:p/>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "word/document.xml",
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>',
        )


def _read_docx_tables(path: Path) -> list[list[list[str]]]:
    with zipfile.ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    tables = []
    for table in root.iter(f"{{{W}}}tbl"):
        tables.append(
            [
                ["".join(t.text or "" for t in cell.iter(f"{{{W}}}t")) for cell in row]
                for row in table.iter(f"{{{W}}}tr")
            ]
        )
    return tables


@needs_emulated_person
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-89")
def test_word_tables_with_german_french_and_english_headers(host: Host) -> None:
    source = host.sources / "site-list.docx"
    _write_docx(source)
    rows, output = _export(host, source)

    postcodes = _found(rows, "POSTCODE")
    for postcode in ("80331", "20099", "02139", "94105", "37100", "4000"):
        assert postcode in postcodes, f"postcode of {len(postcode)} characters"
        assert not postcodes[postcode], "a postcode found by its header needs no decision"
    dates = _found(rows, "DATE")
    for year in ("1966", "1971", "1950", "1988", "1969", "1980"):
        assert year in dates, "a year of birth is a date (FR-02)"

    tables = _read_docx_tables(output)
    assert len(tables) == len(WORD_TABLES)
    for (header, before), after in zip(WORD_TABLES, tables, strict=True):
        assert after[0] == header
        _check_columns(header, before, after[1:], WORD_REPLACED & set(header))
