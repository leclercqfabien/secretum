# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Streets and towns of other countries, always to be decided (FR-89 c, d).

The addresses are invented, or are streets that every town has.
"""

import pytest

from secretum.detect.foreign_addresses import detect_foreign_addresses
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.matching import Detection
from secretum.detect.pipeline import Detector
from secretum.review import Occurrence, review_items


def found(text: str) -> list[tuple[str, str]]:
    return [(d.category, text[d.start : d.end]) for d in detect_foreign_addresses(text)]


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("text", "street", "town"),
    [
        ("221B Baker Street, London NW1 6XE", "221B Baker Street", "London"),
        ("17 Fennel Street, Leeds, United Kingdom", "17 Fennel Street", "Leeds"),
        ("17 Fennel Street,\nLeeds, NR9 9ZZ", "17 Fennel Street", "Leeds"),
        ("Bahnhofstraße 5, 60311 Frankfurt am Main", "Bahnhofstraße 5", "Frankfurt am Main"),
        ("Unter den Linden 77, 10117 Berlin", "Unter den Linden 77", "Berlin"),
        ("Rosenstraat 12, 1012 AB Amsterdam", "Rosenstraat 12", "Amsterdam"),
        ("Kongevej 3, 2100 København Ø, Denmark", "Kongevej 3", "København Ø"),
        ("Kongens Vej 3, 2100 København Denmark", "Kongens Vej 3", "København"),
        ("Via Garibaldi 12, 20121 Milano, Italy", "Via Garibaldi 12", "Milano"),
        ("Avenida de la Paz 45, 48013 Bilbao", "Avenida de la Paz 45", "Bilbao"),
        ("Rue des Bouchers 12, 1000 Bruxelles, Belgique", "Rue des Bouchers 12", "Bruxelles"),
    ],
)
def test_street_and_town(text: str, street: str, town: str) -> None:
    assert found(text) == [("ADDRESS", street), ("LOCATION", town)]


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Manchester M13 9WL", [("LOCATION", "Manchester")]),
        ("8000 Aarhus, Denmark", [("LOCATION", "Aarhus")]),
        ("the site at 100 Oxford Road was closed", [("ADDRESS", "100 Oxford Road")]),
        ("17 Fennel Street, France", [("ADDRESS", "17 Fennel Street")]),
    ],
)
def test_street_or_town_alone(text: str, expected: list[tuple[str, str]]) -> None:
    assert found(text) == expected


@pytest.mark.req("FR-89")
@pytest.mark.parametrize(
    "text",
    [
        # French addresses are detected, for certain, by other rules (FR-01, FR-82).
        "12 rue du Moulin, 44000 Nantes",
        "rue du 8 Mai 1945",
        # What has the form of an address in a clinical document.
        "6 Minute Walk Test",
        "The 2 Week Close Follow-up",
        "7 Day Treatment Drive",
        "Brigade 5",
        "Monitoring 12, Visit 3",
        "Visit 5, 2018 Barcelona",
        "Table 3, 1200 Participants, Germany",
        "Dose Level 3, 1200 Milligrams",
        "Hepatitis Class B 7, 12000 Platelets",
        "Vitamin B 12, 5000 IU",
        "Patients received 5000 IU Heparin daily",
        "Results were shown at ESMO 2019 Barcelona, Spain.",
        "8000 Denmark, Germany",
        "Via Oral 10 mg",
        "Via IV 5 mg",
        "Via Subcutaneous Injection 10 mg",
        "Rosenstraat 12 mg",
        "Stage Gate 2",
        "The 4 Parameter Hill model",
        "2 Site Close Out visits",
        "ECOG Status 2, 1500 Patients, Belgium",
        "Pr Jean Dupont 4, 44000 Nantes",
        "Dr Whitlow, NR9 9ZZ",
    ],
)
def test_neither_street_nor_town(text: str) -> None:
    assert found(text) == []


@pytest.mark.req("FR-89")
@pytest.mark.req("FR-40")
def test_a_street_and_a_town_need_a_decision() -> None:
    lists = Denylist(()), Allowlist(())
    text = "17 Fennel Street, Leeds NR9 9ZZ"
    items = [
        (item.category, item.value, item.to_decide)
        for d in Detector(*lists).detect(text).detections
        for item in review_items([Occurrence(text, d.start, d.end, d.category, d.method, "{X}")])
    ]
    assert items == [
        ("ADDRESS", "17 Fennel Street", True),
        ("LOCATION", "Leeds", True),
        ("POSTCODE", "NR9 9ZZ", False),
    ]


class _Persons:
    """A language model that finds one person."""

    model_version = "persons-1"

    def for_language(self, _language: str) -> "_Persons":
        return self

    def detect(self, text: str) -> list[Detection]:
        start = text.find("Emma Whitlow")
        return [] if start < 0 else [Detection(start, start + 12, "PERSON", "presidio:PERSON")]


@pytest.mark.req("FR-89")
@pytest.mark.req("FR-82")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A hospital of the French list stays certain when a number follows it.
        ("CHU Pontchaillou 2, 35000 Rennes", ("SITE", "CHU Pontchaillou")),
        ("CHU de Rennes 2, 35000 Rennes", ("SITE", "CHU de Rennes")),
        ("Hôpital Necker 149, 75015 Paris", ("SITE", "Hôpital Necker")),
        # A person stays a person beside a postcode.
        ("Emma Whitlow, NR9 9ZZ", ("PERSON", "Emma Whitlow")),
        ("Emma Whitlow 4, NR9 9ZZ", ("PERSON", "Emma Whitlow")),
        # A usual street word says more than the model.
        ("12 Emma Whitlow Road", ("ADDRESS", "12 Emma Whitlow Road")),
    ],
)
def test_an_address_hides_nothing_better_known(text: str, expected: tuple[str, str]) -> None:
    detector = Detector(Denylist(()), Allowlist(()), ner=_Persons(), french_places=True)
    first = detector.detect(text).detections[0]
    assert (first.category, text[first.start : first.end]) == expected
    assert first.method.startswith("list:") == (expected[0] == "SITE")
