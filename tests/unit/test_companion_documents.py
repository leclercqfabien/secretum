# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Companion documents of the four fictitious studies (TR-10).

These tests check the ground truth against the documents and the lists only: they do not
run the detection.
"""

import re
from pathlib import Path

import openpyxl
import pytest

from tests.support.study99 import (
    FIXTURE_ROOT,
    load_all,
    normalise_term,
    read_denylist,
    source_files,
)
from tests.unit.test_cip_protocol import _body_text, _exclusive_counts

STUDIES = ("study99", "ortolan", "calanque", "marjolaine")
ROOTS = {study: FIXTURE_ROOT.parent / study / "companion" for study in STUDIES}
FILES = [(study, name) for study in STUDIES for name in source_files(ROOTS[study])]
# Documents that each study has, here or in its main folder (which holds the synopsis of
# STUDY-99 and CALANQUE, and the monitoring visit report of STUDY-99).
EXPECTED_KINDS = (
    "synopsis",
    "investigator-list",
    "monitoring-visit-report",
    "newsletter",
    "progress-report",
    "participant-information",
    "site-initiation",
)


def _cell_text(path: Path) -> str:
    """Texts of the visible sheets, one cell per line; dates as DD/MM/YYYY."""
    lines = []
    for sheet in openpyxl.load_workbook(path).worksheets:
        if sheet.sheet_state != "visible":
            continue
        for row in sheet.iter_rows():
            for cell in row:
                if cell.is_date:
                    lines.append(cell.value.strftime("%d/%m/%Y"))
                elif cell.value is not None:
                    lines.append(str(cell.value))
    return "\n".join(lines)


@pytest.mark.req("TR-10")
@pytest.mark.parametrize("study", STUDIES)
def test_each_study_has_the_usual_documents(study: str) -> None:
    names = source_files(ROOTS[study]) + source_files(ROOTS[study].parent)
    for kind in EXPECTED_KINDS:
        assert any(kind in name for name in names), kind


@pytest.mark.req("TR-10")
@pytest.mark.parametrize("study", STUDIES)
def test_each_companion_document_has_its_ground_truth(study: str) -> None:
    assert sorted(load_all(ROOTS[study])) == source_files(ROOTS[study])


@pytest.mark.req("TR-10")
@pytest.mark.parametrize(("study", "name"), FILES)
def test_companion_ground_truth_counts_match_the_document(study: str, name: str) -> None:
    truth = load_all(ROOTS[study])[name]
    path = ROOTS[study] / "source" / name
    part, text = (
        ("cells", _cell_text(path)) if name.endswith(".xlsx") else ("body", _body_text(path))
    )
    entities = [e for e in truth.entities if e.part == part]
    keep = [k for k in truth.must_keep if k.part == part]
    values = {e.value for e in entities} | {k.value for k in keep}
    counts = _exclusive_counts(text, sorted(values))
    expected = dict.fromkeys(values, 0)
    for item in [*entities, *keep]:
        expected[item.value] += item.occurrences
    assert counts == expected


@pytest.mark.req("TR-10")
@pytest.mark.parametrize("study", STUDIES)
def test_companion_denylist_entities_match_the_study_denylist(study: str) -> None:
    path = ROOTS[study].parent / "lists" / "denylist.txt"
    lines = {line.code: line for line in read_denylist(path)}
    for truth in load_all(ROOTS[study]).values():
        for entity in truth.entities:
            if entity.method == "denylist":
                line = lines[entity.expected_code or ""]
                assert line.category == entity.category
                assert normalise_term(entity.value) in {normalise_term(f) for f in line.forms}


@pytest.mark.req("TR-10")
@pytest.mark.parametrize("study", STUDIES)
def test_companion_contacts_use_reserved_ranges(study: str) -> None:
    """E-mail addresses end in .example; telephone numbers are in ranges reserved for fiction."""
    fiction = re.compile(
        r"(?:\+33 ?|0)(?:1 99 00|2 61 91|3 53 01|4 65 71|5 36 49|6 39 98)"
        r"|\+44 (?:20 7946 0|113 496 0)|01632 960|07700 900|030 23125|\+49 40 66969"
    )
    for truth in load_all(ROOTS[study]).values():
        for entity in truth.entities:
            if entity.category == "EMAIL":
                assert entity.value.endswith(".example"), entity.value
            if entity.category == "PHONE":
                assert fiction.match(entity.value), entity.value
