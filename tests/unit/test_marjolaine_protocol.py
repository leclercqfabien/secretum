# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""MARJOLAINE, the complete protocol laid out under the headings of ICH M11 (TR-10).

These tests check the ground truth against the document and the lists only: they do not
run the detection.
"""

import pytest

from tests.support.study99 import (
    FIXTURE_ROOT,
    load_ground_truth,
    normalise_term,
    read_denylist,
)
from tests.unit.test_cip_protocol import _body_text, _exclusive_counts

ROOT = FIXTURE_ROOT.parent / "marjolaine"
SOURCE = ROOT / "source" / "protocol-ich-m11.docx"
TRUTH = load_ground_truth(ROOT / "expected" / "protocol-ich-m11.docx.json")

SECTIONS = (
    "1 PROTOCOL SUMMARY",
    "2 INTRODUCTION",
    "3 TRIAL OBJECTIVES AND ASSOCIATED ESTIMANDS",
    "4 TRIAL DESIGN",
    "5 TRIAL POPULATION",
    "6 TRIAL INTERVENTION AND CONCOMITANT THERAPY",
    "7 PARTICIPANT DISCONTINUATION OF TRIAL INTERVENTION AND DISCONTINUATION OR WITHDRAWAL "
    "FROM TRIAL",
    "8 TRIAL ASSESSMENTS AND PROCEDURES",
    "9 ADVERSE EVENTS, SERIOUS ADVERSE EVENTS, PRODUCT COMPLAINTS, PREGNANCY AND POSTPARTUM "
    "INFORMATION, AND SPECIAL SAFETY SITUATIONS",
    "10 STATISTICAL CONSIDERATIONS",
    "11 TRIAL OVERSIGHT AND OTHER GENERAL CONSIDERATIONS",
    "12 APPENDIX: SUPPORTING DETAILS",
    "13 APPENDIX: GLOSSARY OF TERMS AND ABBREVIATIONS",
    "14 APPENDIX: REFERENCES",
)


@pytest.mark.req("TR-10")
def test_marjolaine_has_the_sections_of_ich_m11() -> None:
    lines = _body_text(SOURCE).splitlines()
    positions = [lines.index(section) for section in SECTIONS]
    assert positions == sorted(positions)


@pytest.mark.req("TR-10")
def test_marjolaine_ground_truth_counts_match_the_body() -> None:
    text = _body_text(SOURCE)
    body = [e for e in TRUTH.entities if e.part == "body"]
    counts = _exclusive_counts(text, [e.value for e in body])
    for entity in body:
        assert counts[entity.value] == entity.occurrences, entity.value
    for keep in TRUTH.must_keep:
        assert _exclusive_counts(text, [keep.value])[keep.value] == keep.occurrences, keep.value


@pytest.mark.req("TR-10")
def test_marjolaine_denylist_entities_match_its_denylist() -> None:
    lines = {line.code: line for line in read_denylist(ROOT / "lists" / "denylist.txt")}
    for entity in TRUTH.entities:
        if entity.method == "denylist":
            line = lines[entity.expected_code or ""]
            assert line.category == entity.category
            assert normalise_term(entity.value) in {normalise_term(f) for f in line.forms}


@pytest.mark.req("TR-10")
def test_marjolaine_codes_belong_to_no_other_study() -> None:
    codes = {line.code for line in read_denylist(ROOT / "lists" / "denylist.txt")}
    for path in FIXTURE_ROOT.parent.glob("*/lists/denylist.txt"):
        if path.parent.parent != ROOT:
            assert not codes & {line.code for line in read_denylist(path)}, path
