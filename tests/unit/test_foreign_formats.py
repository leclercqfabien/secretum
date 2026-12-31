# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Telephone numbers and postcodes of countries other than France (FR-89).

Every number, name and address is invented.
"""

import pytest

from secretum.detect.foreign_formats import (
    POSTCODE_METHOD,
    UNSURE_POSTCODE_METHOD,
    detect_foreign_formats,
)
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.pipeline import Detector
from secretum.review import Occurrence, review_items


def _found(text: str, category: str) -> list[str]:
    return [text[d.start : d.end] for d in detect_foreign_formats(text) if d.category == category]


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Call 07700 900 417 at any time.", "07700 900 417"),
        ("(020) 7946 0583, London", "(020) 7946 0583"),
        ("office line 030 23125 709.", "030 23125 709"),
        ("040/66969-427", "040/66969-427"),
        ("02 555 12 34", "02 555 12 34"),
        ("Tlf.: 86 12 34 56", "86 12 34 56"),
        ("Phone (555) 010-4567", "(555) 010-4567"),
        ("Telephone number: 02079460583", "02079460583"),
    ],
)
def test_national_telephone_numbers(text: str, expected: str) -> None:
    assert _found(text, "PHONE") == [expected]


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    "text",
    [
        "01.02.2026 12:30",
        "Visit on 02 03 2026 10 mg",
        "Telephone: 12/03/2026",
        "001 002 003",
        "0.05 1234 5678",
        "batch 86 12 34 56",
        "2 52 07 44 999 123 36",
        "Phone visit 3, week 12",
        "01/2027-12/2027",
        "03.2026 - 09.2026",
        "03-2026 / 09-2026",
        "01 2027 - 12 2027",
        "05/06 07/08 09/10",
        "visits 05/06 07/08 12 mg",
        "+44 20 7946 0583",  # found by the international format
        "Tél. 01 99 00 73 12",  # found by the French format
    ],
)
def test_not_a_national_telephone_number(text: str) -> None:
    assert _found(text, "PHONE") == []


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("text", "expected", "method"),
    [
        ("Marrowfield, Norwich NR9 9ZZ, United Kingdom", "NR9 9ZZ", POSTCODE_METHOD),
        ("8210 Aarhus, Denmark", "8210", POSTCODE_METHOD),
        ("99084 Erfurt (Germany)", "99084", POSTCODE_METHOD),
        ("99310 Neustadt am Rennsteig, Allemagne", "99310", POSTCODE_METHOD),
        ("Damrak 4, 1012 AB Amsterdam", "1012 AB", POSTCODE_METHOD),
        ("1012 AB Amsterdam, Netherlands", "1012 AB", POSTCODE_METHOD),
        ("Postcode: 1012 AB", "1012 AB", POSTCODE_METHOD),
        ("Hafenweg 3, D-20099 Hamburg", "D-20099", POSTCODE_METHOD),
        # Nothing around them confirms these ones: a person decides.
        ("1012 AB Amsterdam", "1012 AB", UNSURE_POSTCODE_METHOD),
        ("2511 MG Den Haag, Netherlands", "2511 MG", UNSURE_POSTCODE_METHOD),
        ("D-20099 Hamburg", "D-20099", UNSURE_POSTCODE_METHOD),
        ("P-1234 Protocol", "P-1234", UNSURE_POSTCODE_METHOD),
        ("ESMO 2019 Barcelona, Spain", "2019", UNSURE_POSTCODE_METHOD),
        ("2018 Merck, Germany", "2018", UNSURE_POSTCODE_METHOD),
        ("1200 Participants, Germany", "1200", UNSURE_POSTCODE_METHOD),
        ("enrolled 1200 Adults (Germany)", "1200", UNSURE_POSTCODE_METHOD),
        ("5000 MG, Germany", "5000", UNSURE_POSTCODE_METHOD),
        ("Postal code: 2018", "2018", POSTCODE_METHOD),
        ("Kaaiweg 57, 2018 Antwerpen", "2018", UNSURE_POSTCODE_METHOD),
        ("71 Larkspur Road, 5004 Namur", "5004", UNSURE_POSTCODE_METHOD),
    ],
)
def test_postcodes_of_other_countries(text: str, expected: str, method: str) -> None:
    found = [d for d in detect_foreign_formats(text) if d.category == "POSTCODE"]
    assert [(text[d.start : d.end], d.method) for d in found] == [(expected, method)]


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    "text",
    [
        "In 2018 Smith and Berlin, Germany",
        "in 2018 Denmark joined",
        "1200 Participants",
        "2018 Antwerpen",
        "5000 mg, Belgium",
        "heparin 5000 IU Heparin daily",
        "5000 UI Héparine",
        "1000 IU Vitamin D",
        "5000 MG Tablets",
        "the 2016 EU Regulation",
        "2020 US Census",
        "31500 Toulouse, France",  # found by the French format
    ],
)
def test_not_a_postcode(text: str) -> None:
    assert _found(text, "POSTCODE") == []


@pytest.mark.req("FR-89")
@pytest.mark.req("FR-40")
def test_a_postcode_is_replaced_only_where_it_was_found() -> None:
    text = "Kaaiweg 57, 2018 Antwerpen; approved in 2018. 8210 Aarhus, Denmark"
    found = Detector(Denylist(()), Allowlist(())).detect(text).detections
    items = {
        text[d.start : d.end]: item
        for d in found
        if d.category == "POSTCODE"  # the street and the towns: test_foreign_addresses.py
        for item in review_items([Occurrence(text, d.start, d.end, d.category, d.method, "{X}")])
    }
    assert {v: (i.to_decide, i.everywhere) for v, i in items.items()} == {
        "2018": (True, False),
        "8210": (False, False),
    }
