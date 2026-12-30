# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Review file of a run: writing and reading back the decisions (FR-40, SR-05)."""

import unicodedata
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from secretum.detect.french_places import TOWN_METHOD, UNSURE_TOWN_METHOD
from secretum.review import (
    REVIEW_NAME,
    Addition,
    Occurrence,
    ReviewError,
    read_review,
    review_items,
    visible,
    write_review,
)

TEXT = "Le Dr Sofiane Belkadi suit le patient 202-03-001 pour Velmorance Pharma à Lyon."


def _occurrence(value: str, category: str, method: str, code: str, text: str = TEXT) -> Occurrence:
    start = text.index(value)
    return Occurrence(text, start, start + len(value), category, method, code)


OCCURRENCES = [
    _occurrence("Sofiane Belkadi", "INVESTIGATOR", "denylist", "{INVESTIGATOR_04}"),
    _occurrence("202-03-001", "PATIENT", "pattern:participant", "{PATIENT_0001}"),
    _occurrence("Velmorance Pharma", "SPONSOR", "denylist", "{SPONSOR}"),
    _occurrence("Lyon", "LOCATION", "presidio:LOCATION", "{LOCATION_0001}"),
    _occurrence("Lyon", "LOCATION", "presidio:LOCATION", "{LOCATION_0001}", "Lyon, le 3 mars"),
]


# An outputs folder that does not exist: the review file is never written there.
OUTPUTS = Path("/nonexistent/secretum-outputs")


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "STUDY-99" / "runs" / "2027-01-12_R0001"
    folder.mkdir(parents=True)
    return folder


def _decide(
    path: Path, decisions: dict[int, str], additions: tuple[tuple[str, str], ...] = ()
) -> None:
    workbook = load_workbook(path)
    sheet = workbook["Review"]
    for row in sheet.iter_rows(min_row=2):
        item_id = row[0].value
        if item_id in decisions:
            row[7].value = decisions[item_id]
    for term, category in additions:
        workbook["Add"].append([term, category])
    workbook.save(path)


@pytest.mark.req("FR-40")
def test_items_group_occurrences_by_code() -> None:
    items = review_items(OCCURRENCES)
    assert [i.code for i in items] == [
        "{INVESTIGATOR_04}",
        "{PATIENT_0001}",
        "{SPONSOR}",
        "{LOCATION_0001}",
    ]
    lyon = items[3]
    assert lyon.occurrences == 2 and lyon.value == "Lyon"
    assert "[Lyon]" in lyon.context and "Velmorance Pharma à [Lyon]." in lyon.context
    assert items[0].locked and not items[1].locked


@pytest.mark.req("FR-40")
def test_rows_are_sorted_by_category_then_in_order_of_appearance(run_dir: Path) -> None:
    """Request of 30/12/2026: easier to read. Codes and row identifiers do not change."""
    text = "Zoé Blanc, Lyon, Anne Petit, 01 99 00 41 27"
    items = review_items(
        [
            _occurrence("Zoé Blanc", "PERSON", "presidio:PERSON", "{PERSON_0001}", text),
            _occurrence("Lyon", "LOCATION", TOWN_METHOD, "{LOCATION_0001}", text),
            _occurrence("Anne Petit", "PERSON", "presidio:PERSON", "{PERSON_0002}", text),
            _occurrence("01 99 00 41 27", "PHONE", "pattern:phone", "{PHONE_0001}", text),
        ]
    )
    path = write_review(run_dir, items, outputs=OUTPUTS)
    rows = list(load_workbook(path)["Review"].iter_rows(min_row=2, values_only=True))
    assert [(row[0], row[1], row[4]) for row in rows] == [
        (2, "LOCATION", "Lyon"),
        (1, "PERSON", "Zoé Blanc"),
        (3, "PERSON", "Anne Petit"),
        (4, "PHONE", "01 99 00 41 27"),
    ]
    _decide(path, {1: "accept", 3: "reject"})
    assert read_review(path, items).rejected == {"{PERSON_0002}"}


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-05")
def test_write_and_read_back_decisions(run_dir: Path) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    assert path == run_dir / REVIEW_NAME
    assert path.stat().st_mode & 0o777 == 0o600
    # No decision on a value of a certain format: accepted (decision Q4).
    _decide(path, {4: "accept"})
    assert read_review(path, items).rejected == frozenset()
    _decide(path, {2: "reject", 4: " Accept "}, (("Hôpital Saint-Aurèle", "site"),))
    decisions = read_review(path, items)
    assert decisions.rejected == {"{PATIENT_0001}"}
    assert decisions.additions == (Addition("Hôpital Saint-Aurèle", "SITE"),)


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_a_name_or_place_that_is_not_certain_needs_a_decision(run_dir: Path) -> None:
    """Decision of 30/12/2026: an empty cell no longer accepts what the model alone finds."""
    text = "Marie Blanc, Tours, Rennes, 01 99 00 41 27, Dr Petit"
    items = review_items(
        [
            _occurrence("Marie Blanc", "PERSON", "presidio:PERSON", "{PERSON_0001}", text),
            _occurrence("Tours", "LOCATION", UNSURE_TOWN_METHOD, "{LOCATION_0001}", text),
            _occurrence("Rennes", "LOCATION", TOWN_METHOD, "{LOCATION_0002}", text),
            _occurrence("01 99 00 41 27", "PHONE", "pattern:phone", "{PHONE_0001}", text),
            _occurrence("Dr Petit", "PERSON", "presidio:PERSON:remainder", "{PERSON_0002}", text),
        ]
    )
    assert [item.to_decide for item in items] == [True, True, False, False, True]
    path = write_review(run_dir, items, outputs=OUTPUTS)
    sheet = load_workbook(path)["Review"]
    coloured = {
        sheet.cell(row=row, column=1).value: sheet.cell(row=row, column=8).fill.fill_type
        for row in range(2, 7)
    }
    assert {key: fill is not None for key, fill in coloured.items()} == {
        item.item_id: item.to_decide for item in items
    }
    # Rows are sorted by category: the first one is Tours, a place.
    with pytest.raises(ReviewError, match=r"^3 name\(s\).*first is on row 2\)$") as error:
        read_review(path, items)
    assert "Blanc" not in str(error.value) and "Tours" not in str(error.value)
    _decide(path, {1: "accept", 2: "reject"})
    with pytest.raises(ReviewError, match=r"^1 name\(s\).*first is on row 5\)$"):
        read_review(path, items)
    _decide(path, {5: "accept"})
    assert read_review(path, items).rejected == {"{LOCATION_0001}"}


@pytest.mark.req("FR-40")
def test_a_value_also_found_by_a_certain_method_needs_no_decision() -> None:
    text = "Rennes, Rennes, tours, Tours"
    (rennes,) = review_items(
        _occurrence("Rennes", "LOCATION", method, "{LOCATION_0001}", text)
        for method in ("presidio:LOCATION", TOWN_METHOD)
    )
    assert not rennes.to_decide and rennes.everywhere
    # "Tours" accepted: the word "tours" stays in clear text (FR-82).
    (tours,) = review_items(
        [_occurrence("Tours", "LOCATION", UNSURE_TOWN_METHOD, "{LOCATION_0002}", text)]
    )
    assert tours.to_decide and not tours.everywhere


@pytest.mark.req("SR-05")
def test_review_file_is_written_only_in_a_run_folder(tmp_path: Path) -> None:
    with pytest.raises(ReviewError):
        write_review(tmp_path, review_items(OCCURRENCES), outputs=OUTPUTS)
    assert not (tmp_path / REVIEW_NAME).exists()


@pytest.mark.req("FR-40")
def test_review_file_is_never_replaced(run_dir: Path) -> None:
    items = review_items(OCCURRENCES)
    write_review(run_dir, items, outputs=OUTPUTS)
    with pytest.raises(FileExistsError):
        write_review(run_dir, items, outputs=OUTPUTS)


@pytest.mark.req("FR-40")
def test_denylist_match_cannot_be_rejected(run_dir: Path) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    _decide(path, {3: "reject"})
    with pytest.raises(ReviewError, match="denylist") as error:
        read_review(path, items)
    assert "Velmorance" not in str(error.value)


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    "change",
    [
        {"decision": "peut-être"},
        {"code": "{PATIENT_0002}"},
        {"methods": "denylist"},
        {"value": "202-03-002"},
        {"occurrences": 7},
        {"delete": True},
        {"duplicate": True},
    ],
)
def test_invalid_review_file_stops_the_run(run_dir: Path, change: dict[str, object]) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    workbook = load_workbook(path)
    sheet = workbook["Review"]
    if "decision" in change:
        sheet["H3"] = change["decision"]
    if "code" in change:
        sheet["D3"] = change["code"]
    if "methods" in change:
        sheet["C3"] = change["methods"]
    if "value" in change:
        sheet["E3"] = change["value"]
    if "occurrences" in change:
        sheet["F3"] = change["occurrences"]
    if "delete" in change:
        sheet.delete_rows(3)
    if "duplicate" in change:
        sheet.append([cell.value for cell in sheet[3]])
    workbook.save(path)
    with pytest.raises(ReviewError) as error:
        read_review(path, items)
    assert "202-03-001" not in str(error.value) and "Sofiane" not in str(error.value)


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_unreadable_review_file_stops_the_run(run_dir: Path) -> None:
    (run_dir / REVIEW_NAME).write_bytes(b"not a workbook: Velmorance Pharma")
    with pytest.raises(ReviewError, match="cannot be read") as error:
        read_review(run_dir / REVIEW_NAME, review_items(OCCURRENCES))
    assert "Velmorance" not in str(error.value)


@pytest.mark.req("FR-40")
@pytest.mark.parametrize(
    ("term", "category"),
    [("", "SITE"), ("Lyon", "CITY"), ("{SITE_01}", "SITE"), ("x" * 201, "PERSON")],
)
def test_invalid_additions_stop_the_run(run_dir: Path, term: str, category: str) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    _decide(path, {4: "accept"}, ((term, category),))
    with pytest.raises(ReviewError, match="Add sheet"):
        read_review(path, items)


@pytest.mark.req("FR-40")
@pytest.mark.parametrize("second", [("lyon", "SITE"), ("LYON ", "LOCATION")])
def test_a_term_added_twice_stops_the_run(run_dir: Path, second: tuple[str, str]) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    _decide(path, {4: "accept"}, (("Lyon", "LOCATION"), second))
    with pytest.raises(ReviewError, match="row 3 of the Add sheet: the term is already added"):
        read_review(path, items)


@pytest.mark.req("FR-40")
@pytest.mark.parametrize("value", ["=HYPERLINK(1)", "+33639981234", "-12", "@home"])
def test_values_never_become_formulas(run_dir: Path, value: str) -> None:
    text = f"{value} and more"
    items = review_items([_occurrence(value, "TERM", "denylist", "{TERM_0001}", text)])
    path = write_review(run_dir, items, outputs=OUTPUTS)
    cell = load_workbook(path)["Review"]["E2"]
    # Written as text, not altered: it can be copied into the Add sheet as it is.
    assert cell.data_type == "s" and cell.value == value


def _save_like_numbers(path: Path) -> None:
    """What Numbers did on the reference Mac (18/12/2026): each text cell is cut at
    its first character that cannot be seen, and may come back in Unicode NFD."""
    workbook = load_workbook(path)
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    text = cell.value
                    for index, char in enumerate(text):
                        if char != " " and unicodedata.category(char)[0] in "CZ":
                            text = text[:index]
                            break
                    cell.value = unicodedata.normalize("NFD", text)
    workbook.save(path)


INVISIBLE_VALUES = [
    "tirvo\u00adplatide",  # soft hyphen, the case found on the reference Mac
    "Belka\u200bdi",  # zero-width space
    "M.\u00a0Durand",  # no-break space
    "Ga\u00ebl\u202fRoux",  # narrow no-break space, and an accent
    "Lyon\u200e",  # left-to-right mark
]


@pytest.mark.req("FR-40")
@pytest.mark.parametrize("value", INVISIBLE_VALUES)
def test_invisible_characters_survive_a_save_in_numbers(run_dir: Path, value: str) -> None:
    text = f"Suivi par {value} au centre."
    items = review_items([_occurrence(value, "TERM", "pattern:x", "{TERM_0001}", text)])
    path = write_review(run_dir, items, outputs=OUTPUTS)
    sheet = load_workbook(path)["Review"]
    shown = sheet["E2"].value
    # Every character can be seen, and the code point of each invisible one is named.
    assert shown == visible(value) and "<U+" in shown
    assert visible(shown) == shown and visible(sheet["G2"].value) == sheet["G2"].value
    _decide(path, {1: "reject"})
    _save_like_numbers(path)
    assert read_review(path, items).rejected == {"{TERM_0001}"}


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_a_changed_value_is_still_refused_in_its_visible_form(run_dir: Path) -> None:
    value = "tirvo\u00adplatide"
    text = f"Suivi par {value} au centre."
    items = review_items([_occurrence(value, "TERM", "pattern:x", "{TERM_0001}", text)])
    path = write_review(run_dir, items, outputs=OUTPUTS)
    workbook = load_workbook(path)
    workbook["Review"]["E2"].value = "tirvoplatide"
    workbook.save(path)
    with pytest.raises(ReviewError, match="row 2 of the Review sheet was changed"):
        read_review(path, items)


@pytest.mark.req("SR-05")
def test_review_file_is_never_written_in_the_outputs_folder(tmp_path: Path) -> None:
    outputs = tmp_path / "outputs"
    run = outputs / "runs" / "2027-01-12_R0001"  # a run folder name, inside the outputs
    run.mkdir(parents=True)
    with pytest.raises(ReviewError, match="outputs"):
        write_review(run, review_items(OCCURRENCES), outputs=outputs)
    assert not (run / REVIEW_NAME).exists()


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_corrupt_sheet_stops_the_run_with_a_fixed_message(run_dir: Path) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    with zipfile.ZipFile(path) as source:
        parts = {name: source.read(name) for name in source.namelist()}
    parts["xl/worksheets/sheet1.xml"] = b"<worksheet><sheetData><row"
    with zipfile.ZipFile(path, "w") as broken:
        for name, data in parts.items():
            broken.writestr(name, data)
    with pytest.raises(ReviewError, match="cannot be read"):
        read_review(path, items)


@pytest.mark.req("FR-40")
def test_error_names_the_real_spreadsheet_row(run_dir: Path) -> None:
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    workbook = load_workbook(path)
    workbook["Review"].insert_rows(2)  # a blank row above the items
    workbook["Review"]["H4"] = "peut-être"  # item 2, now on row 4
    workbook.save(path)
    with pytest.raises(ReviewError, match="row 4:"):
        read_review(path, items)


@pytest.mark.req("FR-40")
def test_detector_drops_rejected_values_and_finds_added_terms() -> None:
    from secretum.detect.lists import parse_allowlist, parse_denylist
    from secretum.detect.pipeline import Detector

    denylist = parse_denylist(b"Velmorance Pharma ; SPONSOR ; {SPONSOR}\n", "d")
    allowlist = parse_allowlist(b"Lyon\n", "a")
    text = "Velmorance Pharma, visite du 14/02/2027 et du 14/02/2027 a Lyon."
    plain = Detector(denylist, allowlist)
    assert [d.category for d in plain.detect(text).detections] == ["SPONSOR", "DATE", "DATE"]
    reviewed = Detector(
        denylist,
        allowlist,
        rejected={("DATE", "14/02/2027"), ("SPONSOR", "velmorance pharma")},
        added=[("LYON", "LOCATION")],
    )
    found = reviewed.detect(text).detections
    # A denylist match is never rejected; an added term wins over the allowlist.
    assert [(d.category, d.method) for d in found] == [
        ("SPONSOR", "denylist"),
        ("LOCATION", "review:added"),
    ]


@pytest.mark.req("FR-40")
def test_seeded_codes_are_kept_and_numbers_are_not_reused() -> None:
    from secretum.detect.lists import Denylist
    from secretum.replace.mapping import CodeBook

    book = CodeBook(Denylist(()))
    book.seed("14/02/2027", "DATE", "{DATE_0002}")
    book.reserve("{DATE_0001}")
    assert book.code_for("14/02/2027", "DATE") == "{DATE_0002}"
    assert book.code_for("20/04/2027", "DATE") == "{DATE_0003}"
    assert "{DATE_0001}" not in book.table("2027-01-12_R0001", "STUDY-99").codes
    with pytest.raises(ValueError, match="category"):
        book.seed("x", "PERSON", "{DATE_0004}")


@pytest.mark.req("FR-40")
def test_only_decisions_can_be_written_and_the_file_says_how(run_dir: Path) -> None:
    # Found on the reference Mac (18/12/2026): rows were cleared to reject values.
    items = review_items(OCCURRENCES)
    path = write_review(run_dir, items, outputs=OUTPUTS)
    workbook = load_workbook(path)
    assert workbook.sheetnames == ["Review", "Add", "How to review"]
    sheet = workbook["Review"]
    assert sheet.protection.sheet
    by_id = {item.item_id: item for item in items}
    for row in range(2, len(items) + 2):
        item = by_id[sheet.cell(row=row, column=1).value]
        assert sheet.cell(row=row, column=8).protection.locked is item.locked
        assert all(sheet.cell(row=row, column=c).protection.locked for c in range(1, 8))
    assert "reject" in sheet["H1"].comment.text
    how_to = "\n".join(str(c.value) for c in workbook["How to review"]["A"])
    assert "Never clear, delete, sort or add a row" in how_to
    assert "review.xlsx" in how_to
    assert not workbook["Add"].protection.sheet
    assert "yellow Decision cell must be filled in" in how_to
    _decide(path, {4: "accept"})
    assert read_review(path, items).rejected == frozenset()
