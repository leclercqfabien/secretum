# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Streets and towns of the addresses of countries other than France (FR-89 c, d).

The language models miss many of them, and nothing distinguishes a street or a town for
certain, so each one needs a decision (FR-40). A street is found by a usual word of
the languages of Western and Northern Europe with a number ("17 Fennel Street",
"Rosenstraat 12", "Calle Mayor 8"), or by its form before a postcode. A town is found
only beside a postcode of ``foreign_formats.py`` or after such a street. French streets
are in ``patterns.py``.
"""

import re

from secretum.detect.countries import names_a_country
from secretum.detect.foreign_formats import (
    NOT_LETTERS,
    POSTCODE_METHOD,
    UNSURE_POSTCODE_METHOD,
    detect_foreign_formats,
)
from secretum.detect.matching import Detection
from secretum.detect.patterns import detect_addresses, detect_postcodes

__all__ = ["STREET_METHOD", "TOWN_BY_ADDRESS_METHOD", "detect_foreign_addresses"]

STREET_METHOD = "pattern:address-foreign"
TOWN_BY_ADDRESS_METHOD = "pattern:town-by-address"

_S = "[ \u00a0\u202f]"
_UPPER = "A-ZÀ-ÖØ-Þ"
_WORD = rf"[{_UPPER}][\w'’\-]*"
_NUMBER = r"\d{1,4}(?:[A-Za-z](?!\w))?(?!\d|[.,/]\d)"
_ENGLISH = (
    "Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Way|Court|Close|Crescent|Terrace|Gardens|"
    "Grove|Hill|Wharf|Quay|Mews|Boulevard|Blvd|Parkway|Highway|Square|Parade"
)
_JOINED = (  # the end of a word: "Rosenstraat", "Bahnhofstraße", "Kongevej"
    "straße|strasse|str\\.|platz|gasse|allee|ufer|weg|straat|laan|plein|gracht|kade|gade|"
    "vej|gatan|gata|vägen|veien|vegen|katu"
)
_APART = (
    "Straße|Strasse|Platz|Allee|Weg|Ufer|Straat|Laan|Plein|Steenweg|Gade|Vej|Allé|Plads|"
    "Gatan|Vägen|Gate|Vei"
)
_ROMANCE = (
    "Calle|Avenida|Avda\\.|Paseo|Plaza|Carrer|Via|Viale|Piazza|Corso|Rua|Praça|Travessa|"
    "Rue|Avenue|Chaussée|Boulevard"
)
_SMALL = "de los|de las|de la|de l['’]|del|della|dei|delle|degli|des|de|du|di|da|do|dos|das|la|el"
_STREETS = (
    re.compile(
        rf"(?<![\w.,/\-])\d{{1,4}}(?:[A-Za-z](?!\w))?(?:-\d{{1,4}})?,?{_S}+"
        rf"{_WORD}(?:{_S}+{_WORD}){{0,2}}?{_S}+(?:{_ENGLISH})(?![\w\-])"
    ),
    re.compile(rf"(?<![\w\-])[{_UPPER}][\w\-]{{2,40}}(?:{_JOINED}){_S}+{_NUMBER}(?![\w\-])"),
    re.compile(
        rf"(?<![\w\-]){_WORD}(?:{_S}+{_WORD}){{0,2}}{_S}+(?:{_APART}){_S}+{_NUMBER}(?![\w\-])"
    ),
    re.compile(
        rf"(?<![\w\-])(?:{_ROMANCE}){_S}+(?:(?:{_SMALL}){_S}*)?{_WORD}"
        rf"(?:{_S}+(?:(?:{_SMALL}){_S}*)?{_WORD}){{0,3}},?{_S}+(?:n\.?º{_S}*)?{_NUMBER}(?![\w\-])"
    ),
)
_NOT_STREETS = re.compile(
    r"[\w\-]*brigade\b|\d+\s+(?:minute|hour|day|week|month|year|dose|visit|patient|subject)s?\b"
    r"|.*\b(?:table|figure|section|appendix|annexe?|page|chapter|part|partie|module|version|step|"
    r"étape|item|visite?|day|jour|week|semaine|month|mois|cycle|period|période|phase|stage|grade|"
    r"level|niveau|dose|cohorte?|group|groupe|arm|bras|class|type|score|protocol|protocole|study|"
    r"étude|trial|essai|site|centre|center|patient|participant|subject|sujet|form|note|"
    r"amendment|amendement|index|scale|échelle|aged|vitamine?|kapitel|chapitre)s?"
    r"(?:\s[A-Za-z])?\s+\d+\s?[a-z]?$",
    re.IGNORECASE,
)
"""What has the form of a street in a clinical document: "Visit 5", "7 Day Drive"."""
_BEFORE_CODE = re.compile(
    rf"(?:^|[,;:\n(|]{_S}*)(?P<street>\d{{1,4}}[A-Za-z]?,?{_S}+{_WORD}(?:{_S}+[^\W\d_][\w'’\-]*){{0,4}}"
    rf"|{_WORD}(?:{_S}+[^\W\d_][\w'’\-]*){{0,4}}{_S}+\d{{1,4}}{_S}?[A-Za-z]?){_S}*[,\n]\s*$"
)
"""A house number with a name, just before a postcode or the town of a postcode."""
_LINKS = "am|an der|aan de|aan den|de|de la|del|den|der|di|do|du|im|in|la|le|na|nad|ob|on|sur|upon"
_TOWN = rf"[{_UPPER}][\w'’\-]+(?:{_S}(?:(?:{_LINKS}){_S})?[{_UPPER}][\w'’\-]*){{0,3}}"
_TOWN_AFTER = re.compile(rf"{_S}+(?P<town>{_TOWN})")
_TOWN_BEFORE = re.compile(rf"(?:^|[,;:\n(|]{_S}*)(?P<town>{_TOWN}),?{_S}*\n?$")
_NEXT_PIECE = re.compile(rf"{_S}*[,\n]{_S}*(?P<town>{_TOWN}){_S}*(?=[,;.\n)|]|$)")
_REACH = 120
_DIGIT = re.compile(r"\d")


def _without_country(town: str) -> str:
    """*town* without the country that ends it ("Aarhus Denmark"); empty for a country."""
    words = town.split(" ")
    for first in range(len(words)):
        if names_a_country(" ".join(words[first:])):
            return " ".join(words[:first])
    return town


def detect_foreign_addresses(text: str) -> list[Detection]:
    """Streets, and towns beside a postcode or a street, all to be decided."""
    if _DIGIT.search(text) is None:
        return []
    french = [(d.start, d.end) for d in detect_addresses(text)]
    codes = [
        d
        for d in detect_foreign_formats(text)
        if d.method in (POSTCODE_METHOD, UNSURE_POSTCODE_METHOD)
    ]
    streets = {
        match.span()
        for pattern in _STREETS
        for match in pattern.finditer(text)
        if not _NOT_STREETS.match(match.group())
    }
    towns: set[tuple[int, int]] = set()

    def is_french(span: tuple[int, int]) -> bool:
        return any(span[0] < end and start < span[1] for start, end in french)

    def street_before(position: int) -> bool:
        start = max(0, position - _REACH)
        match = _BEFORE_CODE.search(text[start:position])
        if match is None or _NOT_STREETS.match(match["street"]):
            return False
        street = start + match.start("street"), start + match.end("street")
        streets.add(street)
        return not is_french(street)

    def add_town(start: int, town: str) -> None:
        if (name := _without_country(town)) and name not in NOT_LETTERS:
            towns.add((start, start + len(name)))

    # The five digits of a German, Italian or Spanish postcode also have the French form.
    for code in [*codes, *detect_postcodes(text)]:
        street = street_before(code.start)
        start = max(0, code.start - _REACH)
        before = None if street else _TOWN_BEFORE.search(text[start : code.start])
        british = text[code.end - 1].isalpha() and not text[code.start].isdigit()
        if british and before is not None:
            town_at = start + before.start("town")
            add_town(town_at, before["town"])
            street_before(town_at)
        elif (after := _TOWN_AFTER.match(text, code.end)) and (
            street or code.method == POSTCODE_METHOD
        ):
            add_town(after.start("town"), after["town"])
    for _start, end in sorted(streets):
        if after := _NEXT_PIECE.match(text, end):
            add_town(after.start("town"), after["town"])
    found = [Detection(*span, "ADDRESS", STREET_METHOD) for span in streets]
    found += [Detection(*span, "LOCATION", TOWN_BY_ADDRESS_METHOD) for span in towns]
    return [
        d for d in sorted(found, key=lambda d: (d.start, d.end)) if not is_french((d.start, d.end))
    ]
