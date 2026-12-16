# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Person names in a table column headed as a name column (FR-71)."""

import pytest

from secretum.detect.columns import is_initials_header, is_name_header
from secretum.detect.lists import combine
from secretum.detect.patterns import detect_name_cell
from secretum.detect.pipeline import Detector
from secretum.io.csvfile import parse_csv
from secretum.io.textfile import decode
from secretum.neutralise import neutralise_csv
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT, load_all


@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    "header", ["NOM", "Nom", "PRENOM", "Prénom", "prénoms", "Nom de naissance", "Nom d'usage",
               "Last name", "FIRST NAME", "Surname", "Nom :"],
)  # fmt: skip
def test_name_headers(header: str) -> None:
    assert is_name_header(header)


@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    "header", ["Nom du centre", "Nom de l'étude", "Site name", "SUBJID", "Initiales", "", None]
)
def test_other_headers(header: str | None) -> None:
    assert not is_name_header(header)


def test_initials_headers() -> None:
    assert is_initials_header("Initiales patient") and not is_initials_header(None)


@pytest.mark.req("FR-71")
@pytest.mark.parametrize(
    ("value", "span"),
    [
        ("BRÉVANNES", "BRÉVANNES"),
        ("  Lagardère-Pons ", "Lagardère-Pons"),
        ("GUIVARC'H", "GUIVARC'H"),
        ("Jean Marie", "Jean Marie"),
        ("", None),
        ("   ", None),
        ("202-01-001", None),
        ("{PERSON_0001}", None),
        ("a@b.example", None),
    ],
)
def test_name_cell(value: str, span: str | None) -> None:
    found = detect_name_cell(value)
    if span is None:
        assert found == []
    else:
        (detection,) = found
        assert value[detection.start : detection.end] == span
        assert (detection.category, detection.method) == ("PERSON", "pattern:name-column")


@pytest.mark.req("FR-71")
@pytest.mark.parametrize("name", ["subject-listing-utf8.csv", "subject-listing-cp1252.csv"])
def test_listing_names_are_replaced_without_ner(name: str) -> None:
    empty = combine([], [])
    detector = Detector(empty[0], empty[1], participant_pattern="202-NN-NNN")
    data = (FIXTURE_ROOT / "source" / name).read_bytes()
    result = neutralise_csv(data, detector, CodeBook(empty[0]))
    table = parse_csv(decode(result.data).text)
    header = table.header()
    columns = {header.index("NOM"), header.index("PRENOM")}
    cells = [f.value for f in table.fields if f.row > 0 and f.column in columns]
    assert cells and all(c.startswith("{PERSON_") for c in cells)
    names = [e.value for e in load_all()[name].entities if e.category == "PERSON"]
    output = decode(result.data).text
    for value in names:
        assert value not in output.split(","), value
