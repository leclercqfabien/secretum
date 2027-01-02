# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Postcodes and years alone in a table column whose header names them (FR-01, FR-02)."""

import io

import openpyxl
import pytest

from secretum.detect.columns import is_only_a_header, is_postcode_header, is_year_header
from secretum.detect.lists import combine
from secretum.detect.patterns import detect_dates, detect_postcode_cell, detect_year_cell
from secretum.detect.pipeline import Detector
from secretum.io.docx import WordPackage
from secretum.io.xlsx import ExcelPackage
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


def _wide(text: str, span: int = 2) -> str:
    grid = f'<w:tc><w:tcPr><w:gridSpan w:val="{span}"/></w:tcPr>'
    return cell(text).replace("<w:tc>", grid)


@pytest.mark.req("FR-69")
@pytest.mark.parametrize("marked", [False, True])
@pytest.mark.parametrize("first", [[], ["Centre"]])
def test_initials_below_a_header_merged_over_two_columns(marked: bool, first: list[str]) -> None:
    """DEV-2026-013: one or both columns stayed in clear text, and the check passed."""
    head = row(*map(cell, first), _wide("Initiales"), cell("Sexe"), header=marked)
    line = row(*(cell("01") for _ in first), cell("MB"), cell("CD"), cell("F"))
    texts = _neutralised_word(table(head, line, line))
    assert not {"MB", "CD"} & set(texts) and texts.count("F") == 2


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    ("header", "values"),
    [
        ("Code postal", ("35200", "5004")),
        ("Year of birth", ("1959", "1971")),
        ("Nom et prénom", ("BRÉVANNES", "Maëlle")),
    ],
)
def test_other_known_headers_merged_over_two_columns(header: str, values: tuple[str, str]) -> None:
    body = table(row(_wide(header), cell("Dose")), row(cell(values[0]), cell(values[1]), cell("7")))
    texts = _neutralised_word(body)
    assert not set(values) & set(texts) and "7" in texts
    assert not set(values) & set(_neutralised_sheet(header, values))


@pytest.mark.req("FR-69")
def test_initials_below_two_marked_header_rows() -> None:
    """The header that names the initials may be in either of the two rows."""
    values = row(cell("202-01-001"), cell("7"), cell("MB"))
    below = row(cell("N°"), cell("Dose"), cell("Initiales"), header=True)
    above = row(_wide("Inclusion"), cell("Participant"), header=True)
    assert "MB" not in _neutralised_word(table(above, below, values))
    above = row(cell("N°"), _wide("Initiales"), header=True)
    below = row(cell(""), cell("Patient"), cell("Conjoint"), header=True)
    values = row(cell("1"), cell("CD"), cell("MB"))
    assert not {"MB", "CD"} & set(_neutralised_word(table(above, below, values)))


@pytest.mark.req("FR-69")
def test_a_key_value_table_keeps_its_labels() -> None:
    texts = _neutralised_word(
        table(row(cell("Initiales"), cell("MB")), row(cell("TAS"), cell("120")))
    )
    assert "TAS" in texts and "MB" not in texts


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-69")
@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    ("headers", "value"),
    [
        (("Initiales", "Sexe"), "MB"),
        (("Initials", "Date of birth"), "CD"),
        (("Code postal", "Centre"), "35200"),
        (("Year of birth", "Dose"), "1959"),
        (("Nom", "Date de naissance"), "BRÉVANNES"),
    ],
)
def test_first_column_of_a_list_of_two_columns(headers: tuple[str, str], value: str) -> None:
    """Nothing marks the header row, but it cannot be a label and its value."""
    texts = _neutralised_word(table(row(*map(cell, headers)), row(cell(value), cell("7"))))
    assert value not in texts and {"7", *headers} <= set(texts)


@pytest.mark.req("FR-69")
def test_initials_below_a_header_beside_an_acronym() -> None:
    """ "ECG" may be a header or initials: both readings are kept, the safe side."""
    texts = _neutralised_word(table(row(cell("Initials"), cell("ECG")), row(cell("CD"), cell("7"))))
    assert not {"CD", "ECG"} & set(texts)


@pytest.mark.req("FR-71")
def test_labels_below_a_name_label_are_not_names() -> None:
    body = table(row(cell("Nom"), cell("BRÉVANNES")), row(cell("Dose"), cell("7")))
    texts = _neutralised_word(body)
    assert "Dose" in texts and "BRÉVANNES" not in texts


@pytest.mark.req("FR-69")
@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    ("first", "label"),
    [
        (("Nom", "LE GOFF Maëlle née BRÉVANNES"), "Adresse"),
        (("Nom", "DUPONT née MARTIN"), "Sexe"),
        (("Nom du patient", "BORN"), "Adresse"),
        (("Nom", "Martin, date inconnue"), "Adresse"),
        (("Initiales", "MB née 1950"), "TAS"),
    ],
)
def test_a_value_that_speaks_of_a_birth_is_not_a_header(first: tuple[str, str], label: str) -> None:
    """Review of pull request 16: the name stayed in clear text, and the label was replaced."""
    texts = _neutralised_word(table(row(*map(cell, first)), row(cell(label), cell("7"))))
    assert label in texts and first[1] not in texts
    assert not any(word in " ".join(texts) for word in ("GOFF", "DUPONT", "BORN", "Martin", "1950"))


@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Date de naissance", True),
        ("DATE DE NAISSANCE", True),
        ("Né(e) le", True),
        ("Date d'inclusion", True),
        ("Year of birth", True),
        ("Code postal", True),
        ("Initiales du patient", True),
        ("Prénom", True),
        ("MARTIN née DUPONT", False),
        ("Née", False),
        ("BORN", False),
        ("12/03/1950", False),
        ("Date de naissance 12/03/1950", False),
        ("", False),
    ],
)
def test_a_cell_that_is_only_a_header(text: str, expected: bool) -> None:
    assert is_only_a_header(text) is expected


@pytest.mark.req("FR-69")
def test_initials_below_a_merged_header_in_excel() -> None:
    assert not {"MB", "CD"} & set(_neutralised_sheet("Initiales", ("MB", "CD")))


def _detector() -> tuple[Detector, CodeBook]:
    denylist, allowlist, _ = combine([], [])
    return Detector(denylist, allowlist), CodeBook(denylist)


def _neutralised_word(body: str) -> list[str]:
    result = neutralise("t.docx", package(body), *_detector())
    return [unit.text for unit in WordPackage(result.data).units()]


def _neutralised_sheet(header: str, values: tuple[str, str]) -> list[str]:
    book = openpyxl.Workbook()
    book.active.append(["Centre", header, None, "Dose"])
    book.active.append([1, *values, 7])
    book.active.merge_cells("B1:C1")
    stream = io.BytesIO()
    book.save(stream)
    result = neutralise("t.xlsx", stream.getvalue(), *_detector())
    return [unit.text for unit in ExcelPackage(result.data).units()]


@pytest.mark.req("FR-02")
@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Patiente née en 1950, suivie", ["1950"]),
        ("né(e) en 1950", ["1950"]),
        ("Année de naissance : 1950", ["1950"]),
        ("The participant was born in 1950.", ["1950"]),
        ("Year of birth: 1950", ["1950"]),
        ("YOB 1950", ["1950"]),
        ("born around 1950", ["1950"]),
        ("née le 12/03/1950", ["12/03/1950"]),
        ("née en mars 1950", ["mars 1950"]),
        ("hypertendue depuis 2019", []),
        ("en 2027", []),
        ("born before 2010", []),
        ("né en France en 2019", ["2019"]),
        ("né à Rennes en 1950", ["1950"]),
        ("born in Lyon in 1950", ["1950"]),
        ("née Martin en 1950", ["1950"]),
        ("NÉE MARTIN EN 1950", ["1950"]),
        ("née Le Goff à Châlons-en-Champagne en 1950", ["1950"]),
        ("née à La Rochelle (17) en 1950", ["1950"]),
        ("né à l'Haÿ-les-Roses, 1950", ["1950"]),
        ("Année de naissance du patient : 1950", ["1950"]),
        ("Date de naissance (année) : 1950", ["1950"]),
        ("Year of birth of the participant (approximate): 1950", ["1950"]),
        ("née à Brest, suivie depuis 2019", []),
        ("né à Rennes et inclus en 2019", []),
        ("née à Brest. En 2019, elle", []),
        ("né à Rennes depuis 2019", []),
        ("born in Lyon and enrolled in 2021", []),
        ("naissance de 1950 enfants", []),
        ("born in 1950-2020 cohorts", ["1950"]),
        ("année 2019", []),
    ],
)
def test_a_year_of_birth_in_a_sentence(text: str, found: list[str]) -> None:
    """DEV-2026-012: the other years alone stay in clear text."""
    assert [text[d.start : d.end] for d in detect_dates(text)] == found
