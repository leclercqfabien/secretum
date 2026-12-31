# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Country names are not proposed as places (FR-77)."""

from typing import Self

import pytest

from secretum.detect.lists import Denylist, combine, parse_denylist
from secretum.detect.matching import Detection
from secretum.detect.pipeline import Detector


class Model:
    """A model that proposes the given spans."""

    model_version = "fake"

    def __init__(self, *spans: tuple[str, str]) -> None:
        self.spans = spans

    def for_language(self, language: str) -> "Self":
        return self

    def detect(self, text: str) -> list[Detection]:
        return [
            Detection(text.index(span), text.index(span) + len(span), kind, f"presidio:{kind}")
            for span, kind in self.spans
        ]


def _found(text: str, *spans: tuple[str, str], denylist: Denylist | None = None) -> list[str]:
    empty, allowlist, _ = combine([], [])
    detector = Detector(denylist or empty, allowlist, ner=Model(*spans))
    return [text[d.start : d.end] for d in detector.detect(text).detections]


@pytest.mark.req("FR-77")
@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("Essai mené en France et ailleurs", "France"),
        ("ESSAI MENÉ EN FRANCE", "FRANCE"),
        ("Centres de la France.", "la France"),
        ("aux États-Unis d'Amérique", "États-Unis d'Amérique"),
        ("aux Etats Unis", "Etats Unis"),
        ("en Côte d’Ivoire", "Côte d’Ivoire"),
        ("sites in the UK and the USA", "UK"),
        ("Lyon (Royaume-Uni)", "Royaume-Uni"),
        ("Pays : Belgique, Suisse", "Belgique"),
        ("sites in The Netherlands", "The Netherlands"),
        ("BELGIQUE, FRANCE", "FRANCE"),
        ("CENTRES DE FRANCE", "FRANCE"),
        ("Pays : France", "France"),
        ("Essai mené en 2027, France", "France"),
    ],
)
def test_a_country_is_not_proposed_as_a_place(text: str, span: str) -> None:
    assert _found(text, (span, "LOCATION")) == []


@pytest.mark.req("FR-77")
@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("vu par Mme France", "France"),
        ("vu par M. le Dr France", "France"),
        ("vu par France Martin", "France"),
        ("vu par FRANCE MARTIN", "FRANCE"),
        ("Marie-France", "France"),
        # A surname that the model does not find (independent review of PR 2).
        ("Infirmière : MARTIN France", "France"),
        ("Infirmière : Martin France", "France"),
        ("MARTIN, France, infirmière", "France"),
        ("LE GOFF ; France", "France"),
        ("Prénom : France", "France"),
        ("PRÉNOM(S) FRANCE", "FRANCE"),
        ("Nom : France", "France"),
        ("First name: France", "France"),
        ("vu par J. France", "France"),
        ("Jordan est venu", "Jordan"),
        ("Maurice est venu", "Maurice"),
        ("né en Île-de-France", "Île-de-France"),  # a region
        ("MARTIN, France, infirmière", "MARTIN, France"),
        ("né à Toulouse", "Toulouse"),
    ],
)
def test_names_cities_and_regions_are_still_proposed(text: str, span: str) -> None:
    assert _found(text, (span, "LOCATION")) == [span]


@pytest.mark.req("FR-77")
@pytest.mark.parametrize(
    ("text", "span", "left"),
    [
        ("né à Lyon, France", "Lyon, France", ["Lyon"]),
        ("à Lyon (France).", "Lyon (France", ["Lyon"]),
        ("in Rouen, France, and Ghent, Belgium", "Rouen, France, and Ghent, Belgium",
         ["Rouen", "and Ghent"]),
        ("in Ghent / Belgium", "Ghent / Belgium", ["Ghent"]),
        ("in France, Belgium and Spain", "France, Belgium", []),
        ("in St. Gallen, Switzerland", "St. Gallen, Switzerland", ["St. Gallen"]),
        ("à Villeurbanne, Rhône", "Villeurbanne, Rhône", ["Villeurbanne, Rhône"]),
        # A town of the French list just before: not a surname in capitals (FR-82).
        ("69003 LYON, France", "LYON, France", ["LYON"]),
        ("à Lyon France en mai", "Lyon France", ["Lyon"]),
    ],
)  # fmt: skip
def test_the_country_of_a_longer_place_is_kept(text: str, span: str, left: list[str]) -> None:
    empty, allowlist, _ = combine([], [])
    detector = Detector(empty, allowlist, ner=Model((span, "LOCATION")), french_places=True)
    places = [d for d in detector.detect(text).detections if d.category == "LOCATION"]
    assert [text[d.start : d.end] for d in places] == left


@pytest.mark.req("FR-77")
def test_a_country_taken_for_a_person_or_beside_one_is_still_proposed() -> None:
    assert _found("vu par France", ("France", "PERSON")) == ["France"]
    beside = _found("vu par Martin France", ("Martin", "PERSON"), ("France", "LOCATION"))
    assert beside == ["Martin", "France"]
    apart = _found("Martin, en France", ("Martin", "PERSON"), ("France", "LOCATION"))
    assert apart == ["Martin"]


@pytest.mark.req("FR-77")
@pytest.mark.req("FR-03")
def test_a_country_of_the_denylist_is_still_replaced() -> None:
    denylist, _, _ = combine(
        [parse_denylist(b"France ; LOCATION ; {LOCATION_0001}\n", "STUDY-99/denylist.txt")], []
    )
    assert _found("en France", ("France", "LOCATION"), denylist=denylist) == ["France"]


@pytest.mark.req("FR-05")
@pytest.mark.parametrize(
    "name",
    [
        "Declaration of Helsinki",
        "DECLARATION OF HELSINKI",
        "Helsinki Declaration",
        "Déclaration d’Helsinki",
        "déclaration d'Helsinki",
    ],
)
def test_the_declaration_of_helsinki_is_kept_in_every_study(name: str) -> None:
    text = f"Conduct: {name}, 2024. The site of Helsinki is open."
    empty, allowlist, _ = combine([], [])
    town = name[name.lower().index("helsinki") :][:8]
    detector = Detector(
        empty,
        allowlist,
        ner=Model((town, "LOCATION"), ("site of Helsinki", "LOCATION")),
        accepted=[("Helsinki", "LOCATION")],
    )
    (found,) = detector.detect(text).detections
    assert text[found.start : found.end] == "site of Helsinki"
    denylist, _, _ = combine(
        [parse_denylist(b"Helsinki ; LOCATION ; {LOCATION_0001}\n", "STUDY-99/denylist.txt")], []
    )
    assert _found(f"The {name}.", denylist=denylist) == [town]  # the denylist always wins


@pytest.mark.req("FR-05")
@pytest.mark.req("FR-68")
def test_the_word_siret_is_kept_and_its_number_replaced() -> None:
    text = "SIRET : 834 567 890 00019"
    assert _found(text, ("SIRET", "PERSON")) == ["834 567 890 00019"]
    assert _found(text, ("SIRET : 834 567 890 00019", "PERSON")) == ["834 567 890 00019"]
