# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independent acceptance tests: column headers merged over several columns, several
marked header rows in Word (FR-69, FR-71, FR-01, FR-02; DEV-2026-013), and a year alone
in a sentence (FR-02, decision of 02/01/2027).

Written from the SRS, the user guide (formats, detection) and the description of
DEV-2026-013 only, before reading the implementation or its tests. Each case writes its
own fictitious table or text. A header of initials, names, postcodes or years counts for
every column that it covers when its cell is merged, and may stand in any of the header
rows marked in Word; the cells of the other columns stay as they are."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import openpyxl
import pytest
from defusedxml import ElementTree

from tests.acceptance.host import OK, Host, needs_emulated_person
from tests.acceptance.oracle import decide, read_review

CODE = re.compile(r"^\{[A-Z]+(_\d+)?\}$")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _export(host: Host, source: Path) -> tuple[list[dict[str, object]], Path]:
    """First step, then, as a careful person, reject every value that needs a decision
    (these tables hold no other identifier) and apply the review."""
    host.install_study()
    run_id = host.first_step(source)
    review = host.run_dir(run_id) / "review.xlsx"
    rows = read_review(review)
    decide(review, {}, rest="reject")
    second = host.second_step(run_id, decide_yellow=False)
    assert second.status == OK, second.summary
    (output,) = host.outputs_of(run_id)
    return rows, output


def _found(rows: list[dict[str, object]], category: str) -> set[str]:
    return {str(r["Value"]) for r in rows if r["Category"] == category}


def _check_cells(
    before: list[list[object]], after: list[list[object]], replaced: set[int], label: str
) -> None:
    """Cells at the ``replaced`` positions hold a code; every other cell is unchanged."""
    assert len(after) == len(before), label
    for number, (old_row, new_row) in enumerate(zip(before, after, strict=True)):
        assert len(new_row) == len(old_row), label
        for position, (old, new) in enumerate(zip(old_row, new_row, strict=True)):
            where = f"{label}, data row {number + 1}, cell {position + 1}"
            if position in replaced:
                assert isinstance(new, str) and CODE.match(new), f"{where}: not a code"
            else:
                assert new == old, f"{where}: changed"


# Word ----------------------------------------------------------------------------------

Cell = tuple[str, int]  # text, number of grid columns covered


def _tc(text: str, span: int = 1) -> str:
    properties = f'<w:tcPr><w:gridSpan w:val="{span}"/></w:tcPr>' if span > 1 else ""
    return f"<w:tc>{properties}<w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"


def _table(columns: int, headers: list[list[Cell]], marked: bool, rows: list[list[str]]) -> str:
    grid = "<w:tblGrid>" + '<w:gridCol w:w="1500"/>' * columns + "</w:tblGrid>"
    mark = "<w:trPr><w:tblHeader/></w:trPr>" if marked else ""
    body = "".join(
        f"<w:tr>{mark}" + "".join(_tc(text, span) for text, span in header) + "</w:tr>"
        for header in headers
    )
    body += "".join("<w:tr>" + "".join(_tc(text) for text in row) + "</w:tr>" for row in rows)
    return f"<w:tbl>{grid}{body}</w:tbl><w:p/>"


def _write_docx(path: Path, tables: list[str]) -> None:
    body = "<w:p><w:r><w:t>Participant list of the study</w:t></w:r></w:p>" + "".join(tables)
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
    return [
        [
            [
                "".join(t.text or "" for t in cell.iter(f"{{{W}}}t"))
                for cell in row.findall(f"{{{W}}}tc")
            ]
            for row in table.iter(f"{{{W}}}tr")
        ]
        for table in root.iter(f"{{{W}}}tbl")
    ]


# 1. "Initials" over two columns, first row not marked, between two other columns.
INITIALS_HEADER: list[Cell] = [("Centre", 1), ("Initials", 2), ("Sex", 1)]
INITIALS_ROWS = [["Centre 04", "QA", "LV", "F"], ["Centre 07", "TRB", "NM", "M"]]
# 2. Two marked header rows: a merged title row, then the headers of names, initials
#    and year of birth; the last column is a visit number.
IDENTITY_HEADERS: list[list[Cell]] = [
    [("Participant", 4), ("Suivi", 1)],
    [("Nom et prénom", 2), ("Initiales", 1), ("Année de naissance", 1), ("Visite", 1)],
]
IDENTITY_ROWS = [
    ["QUILLERET", "Aubane", "AQ", "1961", "3"],
    ["MORVILLANT", "Théodric", "TM", "1974", "1974"],
]
# 3. "Postcode" over two columns (site and pharmacy), first row not marked.
POSTCODE_HEADER: list[Cell] = [("Postcode", 2), ("Patients per year", 1)]
POSTCODE_ROWS = [["SW1A 1AA", "10115", "2018"], ["8210", "D-20099", "10115"]]


@needs_emulated_person
@pytest.mark.req("FR-69")
@pytest.mark.req("FR-71")
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
def test_word_headers_merged_over_several_columns(host: Host) -> None:
    source = host.sources / "participant-list.docx"
    _write_docx(
        source,
        [
            _table(4, [INITIALS_HEADER], False, INITIALS_ROWS),
            _table(5, IDENTITY_HEADERS, True, IDENTITY_ROWS),
            _table(3, [POSTCODE_HEADER], False, POSTCODE_ROWS),
        ],
    )
    rows, output = _export(host, source)

    assert {"QA", "LV", "TRB", "NM", "AQ", "TM"} <= _found(rows, "INITIALS")
    assert {"QUILLERET", "Aubane", "MORVILLANT", "Théodric"} <= _found(rows, "PERSON")
    assert {"1961", "1974"} <= _found(rows, "DATE")
    assert {"SW1A 1AA", "10115", "8210", "D-20099"} <= _found(rows, "POSTCODE")

    first, second, third = _read_docx_tables(output)
    assert first[0] == ["Centre", "Initials", "Sex"]
    _check_cells(INITIALS_ROWS, first[1:], {1, 2}, "initials over two columns")
    assert second[:2] == [["Participant", "Suivi"], [c for c, _ in IDENTITY_HEADERS[1]]]
    _check_cells(IDENTITY_ROWS, second[2:], {0, 1, 2, 3}, "second marked header row")
    _check_cells(POSTCODE_ROWS, third[1:], {0, 1}, "postcode over two columns")


# Excel ---------------------------------------------------------------------------------

XLSX_HEADER: list[object] = [
    "Initiales",
    None,
    "Patient name",
    None,
    "Year of birth",
    None,
    "Postal code",
    None,
    "Patients per year",
]
XLSX_MERGED = ("A1:B1", "C1:D1", "E1:F1", "G1:H1")
XLSX_ROWS: list[list[object]] = [
    ["QA", "LV", "QUILLERET", "Aubane", 1961, 1958, 10115, "SW1A 1AA", 1961],
    ["TRB", "NM", "MORVILLANT", "Théodric", 1974, 1970, 2100, 8210, 2100],
]


@needs_emulated_person
@pytest.mark.req("FR-69")
@pytest.mark.req("FR-71")
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
def test_excel_headers_merged_over_several_columns(host: Host) -> None:
    source = host.sources / "participant-list.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Participants"
    for row in (XLSX_HEADER, *XLSX_ROWS):
        sheet.append(row)
    for cells in XLSX_MERGED:
        sheet.merge_cells(cells)
    book.save(source)
    rows, output = _export(host, source)

    assert {"QA", "LV", "TRB", "NM"} <= _found(rows, "INITIALS")
    assert {"QUILLERET", "Aubane", "MORVILLANT", "Théodric"} <= _found(rows, "PERSON")
    assert {"1961", "1958", "1974", "1970"} <= _found(rows, "DATE")
    assert {"10115", "SW1A 1AA", "2100", "8210"} <= _found(rows, "POSTCODE")

    result = openpyxl.load_workbook(output)["Participants"]
    table = [list(row) for row in result.iter_rows(values_only=True)]
    assert table[0] == XLSX_HEADER
    _check_cells(XLSX_ROWS, table[1:], set(range(8)), "merged headers of Excel")


# A year alone in a sentence (FR-02, decision of 02/01/2027) ------------------------------

SENTENCES = """Narrative of the adverse event

La participante, née en 1952, a été incluse en 2019 et elle est suivie depuis 2019.
The second participant was born in 1967; the study started in 2021.
"""


@pytest.mark.req("FR-02")
def test_only_a_year_of_birth_is_replaced_in_a_sentence(host: Host) -> None:
    source = host.sources / "narrative.txt"
    source.write_text(SENTENCES, encoding="utf-8")
    rows, output = _export(host, source)

    dates = _found(rows, "DATE")
    assert {"1952", "1967"} <= dates, "a year after a word of birth is a date"
    assert not {"2019", "2021"} & dates, "another year alone stays in clear text"
    text = output.read_text(encoding="utf-8")
    assert "1952" not in text and "1967" not in text
    assert text.count("2019") == 2 and text.count("2021") == 1
    assert "née en {" in text and "born in {" in text
