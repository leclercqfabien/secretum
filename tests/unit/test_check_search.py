# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The search of the check finds a term wherever a plain search would (FR-41, TR-03)."""

import random

import pytest

from secretum.check.denylist import _occurs, find_terms, find_terms_outside, fold
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.pipeline import Detector

_CHARACTERS = "aAbé1²_-' .`’\n\u00ad\u0301ß"


@pytest.mark.req("FR-41")
@pytest.mark.req("TR-03")
def test_the_search_by_first_words_finds_what_a_plain_search_finds() -> None:
    choose = random.Random(99)  # noqa: S311 - a repeatable sample

    def text(longest: int) -> str:
        return "".join(choose.choice(_CHARACTERS) for _ in range(choose.randint(0, longest)))

    found = 0
    for _ in range(1500):
        terms = [(text(5), str(number)) for number in range(6)]
        places = [(str(n), text(25) + choose.choice(terms)[0] + text(4)) for n in range(4)]
        expected = {
            (place, number)
            for place, where in places
            for term, number in terms
            if _occurs(fold(term).strip(), fold(where))
        }
        assert find_terms(places, terms) == expected
        found += len(expected)
    assert found > 1000


@pytest.mark.req("FR-41")
def test_a_text_seen_twice_is_reported_in_both_places() -> None:
    places = [("a", "Velmora 5 mg"), ("b", "Velmora 5 mg"), ("c", "none")]
    assert find_terms_outside(places, [("velmora", "PRODUCT")], ["velmora trial"]) == {
        ("a", "PRODUCT"),
        ("b", "PRODUCT"),
    }


@pytest.mark.req("TR-03")
def test_a_cell_of_figures_is_not_given_to_the_language_model() -> None:
    read: list[str] = []

    class Model:
        def for_language(self, _language: str) -> "Model":
            return self

        def detect(self, text: str) -> list[object]:
            read.append(text)
            return []

    detector = Detector(Denylist(entries=()), Allowlist(terms=()), ner=Model())  # type: ignore[arg-type]
    for text in ("12", "3.5", "2027-01-12", "Vu 12"):
        detector.detect(text)
    assert read == ["Vu 12"]
