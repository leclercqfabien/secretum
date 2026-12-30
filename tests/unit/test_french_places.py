# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""French towns that have a hospital, and French hospitals (FR-82)."""

import re
from importlib.resources import files

import pytest

from secretum.detect import french_places
from secretum.detect.french_places import (
    HOSPITAL_METHOD,
    TOWN_METHOD,
    UNSURE_TOWN_METHOD,
    UNSURE_TOWNS,
    detect_french_places,
)
from secretum.detect.lists import Allowlist, Denylist, parse_allowlist, parse_denylist
from secretum.detect.pipeline import Detector

DATA = files("secretum.detect").joinpath("data/french_places.tsv").read_text("utf-8")
NAMES = {method: method.removeprefix("list:french-") for method in
         (TOWN_METHOD, UNSURE_TOWN_METHOD, HOSPITAL_METHOD)}  # fmt: skip


def _found(text: str) -> list[tuple[str, str]]:
    return [(text[d.start : d.end], NAMES[d.method]) for d in detect_french_places(text)]


@pytest.mark.req("FR-82")
@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("Un centre à Rennes.", "Rennes"),
        ("RENNES", "RENNES"),
        ("a visit in Dijon, France", "Dijon"),
        ("35000 Rennes", "Rennes"),
        ("St-Étienne", "St-Étienne"),
        ("SAINT ETIENNE", "SAINT ETIENNE"),
        ("Aix-en-Provence", "Aix-en-Provence"),
        ("Villefranche sur Saône", "Villefranche sur Saône"),
        ("L\u2019Haÿ-les-Roses", "L\u2019Haÿ-les-Roses"),
        ("à La Rochelle", "La Rochelle"),
        ("au centre du Mans", "Mans"),
        ("au Havre", "Havre"),
        ("dans le Havre", "Havre"),
        ("Le Mans", "Le Mans"),
    ],
)
def test_towns(text: str, town: str) -> None:
    assert _found(text) == [(town, "town")]


@pytest.mark.req("FR-82")
@pytest.mark.parametrize(
    "text",
    [
        "rennes",  # no capital letter
        "la rochelle",
        "Dr Laval",  # a person
        "Mme Le Mans",
        "Rochelle",  # without its article
        "Rennesson",  # inside a longer word
        "in the EU and the US",
        "Le port du masque, la garde, un tour, la Garde",
        "La\nRochelle",  # two paragraphs
        "Aix; en Provence",
        "",
        "Change from baseline",
        "Sees the investigator",
    ],
)
def test_what_is_not_a_town(text: str) -> None:
    assert _found(text) == []


@pytest.mark.req("FR-82")
@pytest.mark.req("FR-40")
@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("CHANGE", "CHANGE"),
        ("suivi à Changé", "Changé"),
        ("Nice, France", "Nice"),
        ("CHAMBRE À TOURS", "TOURS"),
        ("Le Port", "Le Port"),
        ("Habite à Vienne ; il faut qu'il vienne au centre", "Vienne"),
        ("Neville will call", "Neville"),
        ("Albert et la patiente", "Albert"),
        ("Dr Kay, Beaumont", "Beaumont"),
        ("Melle : absente", "Melle"),
        ("Cannes anglaises", "Cannes"),
        ("Uvea and retina", "Uvea"),
        ("Maçon, il habite près du centre", "Maçon"),
        ("Orgelet : non grave", "Orgelet"),
        ("Muret de soutien", "Muret"),
    ],
)
def test_a_town_with_another_meaning_needs_a_decision(text: str, value: str) -> None:
    assert _found(text) == [(value, "town-unsure")]


@pytest.mark.req("FR-82")
@pytest.mark.parametrize(
    ("text", "hospitals"),
    [
        ("Le CHU de Rennes participe.", ["CHU de Rennes"]),
        ("au centre hospitalier du Mans", ["centre hospitalier du Mans"]),
        ("Centre Hospitalier Régional Universitaire de Lille",
         ["Centre Hospitalier Régional Universitaire de Lille"]),
        ("hôpital Pontchaillou", ["hôpital Pontchaillou"]),
        ("Hôpital de la Pitié-Salpêtrière", ["Hôpital de la Pitié-Salpêtrière"]),
        ("Hôpital européen Georges-Pompidou", ["Hôpital européen Georges-Pompidou"]),
        ("Rennes University Hospital", ["Rennes University Hospital"]),
        ("University Hospital of Dijon", ["University Hospital of Dijon"]),
        ("Institut Bergonié", ["Institut Bergonié"]),
        ("Gustave Roussy", ["Gustave Roussy"]),
        ("CHU de Tours", ["CHU de Tours"]),
        ("hôpital de jour", []),
        ("Hôpital", []),
        ("un hôpital. Paul", []),
        ("Hôpital public", []),
        ("CHU\nRennes", []),
    ],
)  # fmt: skip
def test_hospitals(text: str, hospitals: list[str]) -> None:
    assert [value for value, kind in _found(text) if kind == "hospital"] == hospitals


@pytest.mark.req("FR-82")
def test_the_list_is_well_formed_and_every_closed_name_is_in_it() -> None:
    lines = [line for line in DATA.splitlines() if not line.startswith("#")]
    assert lines == sorted(set(lines))
    assert all(re.fullmatch(r"(town|site|full)\t[a-z0-9]+( [a-z0-9]+)*", line) for line in lines)
    assert "Licence Ouverte" in DATA and "FINESS" in DATA
    towns = {line.split("\t")[1] for line in lines if line.startswith("town")}
    assert UNSURE_TOWNS <= towns
    assert len(towns) > 1900 and "eu" not in towns


def _detector(denylist: str = "", allowlist: str = "", *, places: bool = True) -> Detector:
    return Detector(
        parse_denylist(denylist.encode(), "denylist.txt") if denylist else Denylist(()),
        parse_allowlist(allowlist.encode(), "allowlist.txt") if allowlist else Allowlist(()),
        french_places=places,
    )


@pytest.mark.req("FR-82")
@pytest.mark.req("FR-05")
def test_lists_of_the_study_and_the_setting_come_first() -> None:
    text = "CHU de Rennes, 1 centre à Dijon"

    def found(detector: Detector) -> list[tuple[str, str, str | None]]:
        return [
            (text[d.start : d.end], d.category, d.code) for d in detector.detect(text).detections
        ]

    assert found(_detector()) == [("CHU de Rennes", "SITE", None), ("Dijon", "LOCATION", None)]
    assert found(_detector("CHU de Rennes ; SITE ; {SITE_01}\n", "Dijon\n")) == [
        ("CHU de Rennes", "SITE", "{SITE_01}")
    ]
    # Without the list, the usual word still proposes the hospital, not the town (FR-83).
    (left,) = _detector(places=False).detect(text).detections
    assert (left.start, left.end, left.method) == (0, 13, "rule:establishment")
    assert _detector().detect(text, names=False).detections == ()  # name of a Word style


@pytest.mark.req("FR-08")
@pytest.mark.req("FR-82")
def test_positions_are_those_of_the_original_text() -> None:
    text = "à\u00a0 La\u202fRo\u00adchelle"
    (found,) = detect_french_places(text)
    assert text[found.start : found.end] == "La\u202fRo\u00adchelle"
    assert french_places.detect_french_places(text) == [found]
