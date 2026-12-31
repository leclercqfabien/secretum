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


def _forms(
    values: list[tuple[str, str]],
    known: list[tuple[str, str]] | None = None,
    others: list[tuple[str, str]] | None = None,
) -> list[tuple[tuple[str, ...], bool, str]]:
    entries = tuple(
        DenylistEntry(term, category, f"{{{category}_{n:04}}}", (), "s", n)
        for n, (category, term) in enumerate(known or [], start=1)
    )
    terms = terms_of_review(
        [(category, value, True) for category, value in values],
        known=Denylist(entries),
        common=Denylist(()),
        others=others or [],
    )
    return [(t.forms, t.ticked, t.known) for t in terms]


@pytest.mark.req("FR-14")
@pytest.mark.req("FR-88")
def test_two_people_never_share_a_line() -> None:
    short, anne = ("PERSON", "Dr Petitjean"), ("PERSON", "Anne Petitjean")
    jean = ("INVESTIGATOR", "Jean Petitjean")
    apart = [(("Anne Petitjean",), True, ""), (("Dr Petitjean",), False, "")]
    # The other person is in the denylist, or only named by the document, or proposed too.
    assert _forms([short, anne], known=[jean]) == apart
    assert _forms([short, anne], known=[("PERSON", "Petitjean Jean")]) == apart
    assert _forms([short, anne], others=[jean]) == apart
    assert _forms([short, anne, jean])[-1] == (("Dr Petitjean",), False, "")
    # The title written with a full name makes no short form that two people could bear.
    titled = ("PERSON", "Dr Anne Petitjean")
    assert _forms([titled], known=[jean]) == [(("Anne Petitjean",), True, "")]
    assert _forms([titled]) == [(("Anne Petitjean", "Dr Petitjean"), True, "")]
    # A longer name is not the same person, whatever its last words.
    assert len(_forms([("PERSON", "Jean Marie Petitjean"), ("PERSON", "Marie Petitjean")])) == 2
    # One person only can bear it: a new spelling of the term already listed.
    assert _forms([short], known=[jean]) == [(("Dr Petitjean",), True, "Jean Petitjean")]
    # Not proposed itself, a person of the document does not take the term either.
    assert _forms([short], others=[anne]) == [(("Dr Petitjean",), False, "")]
    # An initial tells two people apart.
    initial = ("PERSON", "A. Petitjean")
    assert _forms([initial, anne], known=[jean]) == [(("Anne Petitjean", "A. Petitjean"), True, "")]


@pytest.mark.req("FR-14")
@pytest.mark.req("FR-88")
@pytest.mark.parametrize(
    ("category", "values", "others", "lines"),
    [
        ("SITE", ["Clinique du Lac", "Hopital du Lac"], [], 2),
        ("SITE", ["CHU de Montclair", "Centre Hospitalier Universitaire de Montclair"], [], 1),
        ("SITE", ["CHU de Montclair", "Montclair"], [], 1),
        ("SITE", ["CHU de Montclair", "Montclair"], ["Clinique de Montclair"], 2),
        ("VENDOR", ["Orvance Pharma SAS", "Orvance Pharma", "Orvance"], [], 1),
        ("VENDOR", ["Orvance SAS", "Orvance GmbH"], [], 2),
        ("VENDOR", ["Orvance SAS", "Orvance GmbH", "Orvance"], [], 3),
    ],
)
def test_two_sites_or_companies_never_share_a_line(
    category: str, values: list[str], others: list[str], lines: int
) -> None:
    found = _forms([(category, v) for v in values], others=[(category, o) for o in others])
    assert len(found) == lines
    if lines == 3 or others:  # the short form has two readings
        assert found[-1][1] is False


@pytest.mark.req("FR-87")
def test_a_value_covered_by_a_longer_one_is_still_shown() -> None:
    unit = UnitStart("body", "Laurent Ferrand-Valcourt", True, 0)
    long = _occurrence(unit.text, "Laurent Ferrand-Valcourt", "{PERSON_0001}")
    short = _occurrence(unit.text, "Valcourt", "{PERSON_0002}")
    shown = review_text([unit], [long], ([unit], [short]))
    assert shown.marks == (Mark(0, 24, "{PERSON_0001}"),)
    assert shown.inside == (Mark(16, 8, "{PERSON_0002}"),)


@pytest.mark.req("FR-88")
def test_a_surname_of_two_words_is_a_surname_alone() -> None:
    yann = ("PERSON", "Yann Le Goff")
    assert _forms([("PERSON", "Dr Le Goff")]) == [(("Dr Le Goff",), False, "")]
    assert _forms([("PERSON", "Le Goff")]) == [(("Le Goff",), False, "")]
    assert _forms([("PERSON", "Dr Le Goff"), yann]) == [(("Yann Le Goff", "Dr Le Goff"), True, "")]
    assert _forms([("PERSON", "Le Goff"), yann]) == [(("Yann Le Goff",), True, "")]
    assert _forms([("PERSON", "de la Tour")]) == [(("de la Tour",), False, "")]
    # The surname first is still a full name.
    last_first = ("PERSON", "Le Goff Yann")
    assert _forms([last_first]) == [(("Le Goff Yann",), True, "")]
    assert _forms([yann, last_first]) == [(("Yann Le Goff", "Le Goff Yann"), True, "")]
    assert _forms([("PERSON", "Dr Le Goff Yann")]) == [(("Le Goff Yann",), True, "")]
    both = [("PERSON", "Dr Le Goff Yann"), yann]
    assert _forms(both) == [(("Le Goff Yann", "Yann Le Goff"), True, "")]
