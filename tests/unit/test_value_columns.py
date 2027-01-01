# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Postcodes and years alone in a table column whose header names them (FR-01, FR-02)."""

import io

import openpyxl
import pytest

from secretum.detect.columns import is_postcode_header, is_year_header
from secretum.detect.lists import combine
from secretum.detect.patterns import detect_postcode_cell, detect_year_cell
from secretum.detect.pipeline import Detector
from secretum.replace.mapping import CodeBook
from secretum.review import ReviewItem
from tests.support.measure import neutralise, output_texts
from tests.unit.test_word import cell, package, row, table


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        *((h, True) for h in ("Code postal", "CODE_POSTAL", "CP", "CP / Ville", "Postcode",
                              "Post code", "Postal code", "ZIP", "Zip code", "PLZ",
                              "Site postcode:")),
        *((h, False) for h in ("Code", "Code du centre", "CPK", "Postal address", "Zipper",
                               "Ville", "", None)),
    ],
)  # fmt: skip
def test_postcode_headers(header: str | None, expected: bool) -> None:
    assert is_postcode_header(header) is expected


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("header", "expected"),
    [
        *((h, True) for h in ("Year of birth", "YOB", "BIRTH_YEAR", "Année de naissance",
                              "Né(e) en", "Date of diagnosis", "Année", "Date")),
        *((h, False) for h in ("Patients per year", "Nombre par année", "Number by year",
                               "Dose", "Yearly dose", "Update", "", None)),
    ],
)  # fmt: skip
def test_year_headers(header: str | None, expected: bool) -> None:
    assert is_year_header(header) is expected


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("value", "span"),
    [
        *((v, v.strip()) for v in ("35200", " 35200 ", "1000", "5004", "NR9 9ZZ", "D-34117",
                                   "1100-148", "K1A 0B1", "2018")),
        *((v, None) for v in ("", "12", "Rennes", "N/A", "INCONNU", "35200 Rennes", "Site 12",
                              "{POSTCODE_0001}", "12/01/2027", "CEDEX 9")),
    ],
)  # fmt: skip
def test_postcode_cell(value: str, span: str | None) -> None:
    assert [value[d.start : d.end] for d in detect_postcode_cell(value)] == ([span] if span else [])


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("value", "span"),
    [
        ("1959", "1959"),
        (" 2011 ", "2011"),
        ("59", None),
        ("1859", None),
        ("19590", None),
        ("", None),
    ],
)
def test_year_cell(value: str, span: str | None) -> None:
    assert [value[d.start : d.end] for d in detect_year_cell(value)] == ([span] if span else [])


ROWS: list[list[str | int]] = [
    ["Participant", "Year of birth", "Postcode", "Code postal", "Dose", "Patients per year"],
    ["202-01-001", 1959, "5004", 35200, 1959, 2011],
    ["202-01-002", "1971", "34117", "21000", "2000", "2012"],
]


def _xlsx() -> bytes:
    book = openpyxl.Workbook()
    for line in ROWS:
        book.active.append(line)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def _docx() -> bytes:
    return package(table(*(row(*(cell(str(value)) for value in line)) for line in ROWS)))


def _csv() -> bytes:
    return "\n".join(";".join(map(str, row)) for row in ROWS).encode()


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("name", "data"), [("t.xlsx", _xlsx()), ("t.docx", _docx()), ("t.csv", _csv())]
)
@pytest.mark.parametrize("pattern", ["202-NN-NNN", None])
def test_cells_of_a_table(name: str, data: bytes, pattern: str | None) -> None:
    """Also beside a participant number, where initials are looked for (FR-69)."""
    denylist, allowlist, _ = combine([], [])
    detector = Detector(denylist, allowlist, participant_pattern=pattern)
    result = neutralise(name, data, detector, CodeBook(denylist))
    text = "\n".join(output_texts(name, result.data))
    for value in ("5004", "35200", "34117", "21000", "1971"):
        assert value not in text, value
    # A dose, and a number by year, are not dates: the same digits stay there.
    for value, count in (("1959", 1), ("2000", 1), ("2011", 1), ("2012", 1)):
        assert text.count(value) == count, value


@pytest.mark.req("FR-40")
@pytest.mark.parametrize("method", ["pattern:column-postcode", "pattern:column-year"])
def test_a_value_of_a_column_is_certain_and_replaced_only_there(method: str) -> None:
    item = ReviewItem(1, "DATE", (method,), "{DATE_0001}", "1959", 1, "1959")
    assert not item.to_decide
    assert not item.everywhere
