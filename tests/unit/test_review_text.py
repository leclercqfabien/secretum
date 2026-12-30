# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The text shown during the review, and what it adds to the lists (FR-14, FR-87, FR-88)."""

import pytest

from secretum.detect.lists import Denylist, DenylistEntry
from secretum.propose.document import terms_of_review
from secretum.replace.mapping import UnitStart
from secretum.review import Occurrence
from secretum.review_text import Mark, Section, find_term, review_text


def _occurrence(text: str, value: str, code: str) -> Occurrence:
    start = text.index(value)
    return Occurrence(text, start, start + len(value), "PERSON", "presidio:PERSON", code)


@pytest.mark.req("FR-87")
def test_the_body_comes_first_and_the_marks_follow_their_text() -> None:
    header, body, cell, style = "Header of Vauban", "\U0001f4c4 by Vauban", "Vauban", "Heading 1"
    units = [
        UnitStart("header", header, True, 0),
        UnitStart("body", body, True, 1),
        UnitStart("styles", style, False, 2),
        UnitStart("body", "  ", True, 2),
        UnitStart("cells", cell, True, 2),
    ]
    found = [_occurrence(text, "Vauban", "{PERSON_0001}") for text in (header, body, cell)]
    shown = review_text(units, found)
    assert shown.text == f"{body}\n{cell}\n{header}\n"  # neither the style nor the blank text
    assert shown.sections == (Section(0, "body"), Section(20, "header"))
    # The first character of the body counts for two, as in a text of macOS.
    assert shown.marks == (
        Mark(6, 6, "{PERSON_0001}"),
        Mark(13, 6, "{PERSON_0001}"),
        Mark(30, 6, "{PERSON_0001}"),
    )


@pytest.mark.req("FR-87")
def test_a_text_without_names_is_shown_when_something_is_replaced_in_it() -> None:
    unit = UnitStart("styles", "Style Vauban", False, 0)
    shown = review_text([unit], [_occurrence(unit.text, "Vauban", "{SPONSOR}")])
    assert shown.sections == (Section(0, "styles"),) and shown.marks == (Mark(6, 6, "{SPONSOR}"),)


@pytest.mark.req("FR-87")
def test_a_term_is_found_by_whole_words_inside_a_line() -> None:
    text = "\U0001f4c4 Élodie Vauban\nVaubane, élodie  VAUBAN\nÉlodie\nVauban\n"
    assert find_term("elodie vauban", text) == [(3, 13), (26, 14)]


@pytest.mark.req("FR-14")
@pytest.mark.req("FR-88")
def test_the_terms_of_a_review_are_grouped_and_ticked_with_care() -> None:
    known = Denylist((DenylistEntry("Orvance", "SPONSOR", "{SPONSOR}", (), "s", 1),))
    terms = terms_of_review(
        [
            ("LOCATION", "Tours", False),  # also a usual word
            ("PERSON", "Petit", True),  # a surname alone
            ("INVESTIGATOR", "Dr Morvillers", True),
            ("INVESTIGATOR", "Bastien Morvillers", True),
            ("SPONSOR", "Orvance", True),  # already listed
            ("DATE", "14 March 2027", True),  # never a term of a list
            ("TERM", "a | b", True),
            ("CRO", "Castelrive", False),  # one company with the next line
            ("CRO", "Castelrive Clinical Research", True),
        ],
        known=known,
        common=Denylist(()),
    )
    assert [(t.category, t.forms, t.ticked) for t in terms] == [
        ("CRO", ("Castelrive Clinical Research", "Castelrive"), True),
        ("INVESTIGATOR", ("Bastien Morvillers", "Dr Morvillers"), True),
        ("PERSON", ("Petit",), False),
        ("LOCATION", ("Tours",), False),
    ]
