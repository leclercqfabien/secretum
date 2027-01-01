# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Telephone numbers and postcodes of countries other than France (FR-89).

The French formats and the international telephone numbers are in ``patterns.py``.
A national telephone number is found by its leading zero and its groups, or by a label
beside it. A postcode of four or five digits looks like any other number: it is found
only with a sign that it is one, and needs a decision when the sign is weak: a dose, a
year or a code may look the same ("5000 IU Heparin", "2019 Barcelona", "P-1234 Protocol").
"""

import re

from secretum.detect.countries import names_a_country
from secretum.detect.matching import Detection
from secretum.detect.patterns import detect_dates, detect_phones, detect_postcodes

__all__ = [
    "COUNTED",
    "NOT_LETTERS",
    "POSTCODE_METHOD",
    "UNSURE_POSTCODE_METHOD",
    "detect_foreign_formats",
]

PHONE_METHOD = "pattern:phone-national"
POSTCODE_METHOD = "pattern:postcode-foreign"
UNSURE_POSTCODE_METHOD = "pattern:postcode-street"

_S = "[ \u00a0\u202f]"
_JOIN = rf"(?:{_S}?[./\-]{_S}?|{_S})"
_GROUPED = re.compile(
    rf"(?<![\w+./,\-(])(?<!\d{_S})(?:\(0[1-9]\d{{0,4}}\){_S}?|0[1-9]\d{{0,4}}{_JOIN})"
    rf"\d{{2,8}}(?:{_JOIN}\d{{2,8}}){{0,4}}(?!\w|[./,\-]\d)"
)
_LABELLED = re.compile(
    r"(?i:\b(?:tel|tél|telephone|téléphone|phone|mobile|mob|mobil|cell|portable|fax|telefax|"
    r"télécopie|telefon|tlf|gsm)\b\.?"
    rf"(?:{_S}+(?:no\.?|number|n°|nr\.?|numéro))?){_S}*:?{_S}*"
    rf"(?P<n>\(?\d(?:{_JOIN}?\(?\d\)?){{6,14}})(?!\w|[./,\-]\d)"
)
_MONTH = r"(?:0?[1-9]|1[0-2])"
_DATE_PART = (  # a month and a year, or a day and a month in either order
    rf"(?:{_MONTH}{_S}?[./\- \u00a0\u202f]{_S}?(?:19|20)\d\d"
    rf"|(?:0?[1-9]|[12]\d|3[01])[./\-](?:0?[1-9]|[12]\d|3[01]))(?!\d)"
)
_DATE_PARTS = re.compile(rf"{_DATE_PART}(?:{_S}*[/\-]{_S}*|{_S}+){_DATE_PART}")
"""Two partial dates that follow: "01/2027-12/2027", "05/06 07/08"."""


def _overlaps(start: int, end: int, others: list[Detection]) -> bool:
    return any(start < o.end and o.start < end for o in others)


def _phones(text: str) -> list[Detection]:
    known = [*detect_phones(text), *detect_dates(text)]
    spans = [
        m.span() for m in _GROUPED.finditer(text) if 9 <= sum(map(str.isdigit, m.group())) <= 12
    ]
    spans += [m.span("n") for m in _LABELLED.finditer(text)]
    return [
        Detection(start, end, "PHONE", PHONE_METHOD)
        for start, end in sorted(set(spans))
        if not _overlaps(start, end, known) and _DATE_PARTS.match(text, start, end) is None
    ]


_UPPER = "A-ZÀ-ÖØ-Þ"
_LINKS = (
    "am|an|an der|aan de|aan den|de|de la|del|den|der|di|do|du|im|in|la|le|na|nad|ob|on|sur|upon"
)
_TOWN = rf"[{_UPPER}][\w'’\-]+(?:{_S}(?:(?:{_LINKS}){_S})?[{_UPPER}][\w'’\-]*){{0,3}}"
_UK = re.compile(rf"(?<![\w\-])[A-Z]{{1,2}}\d[A-Z\d]?{_S}\d[ABD-HJLNP-UW-Z]{{2}}(?![\w\-])")
_DUTCH = re.compile(rf"(?<![\w.,/\-])[1-9]\d{{3}}{_S}?(?P<letters>[A-Z]{{2}}){_S}+{_TOWN}")
NOT_LETTERS = frozenset(
    "IU UI IE MG ML MM CM KG KM DL UL MW HZ KJ NM CC GY EU US UK UN UE CE AD BC AM PM HR".split()
)
"""Units and usual abbreviations, never read alone as the letters of a Dutch postcode."""
_PREFIXED = re.compile(
    rf"(?<![\w\-])(?:A|B|CH|CZ|D|DK|E|FI|I|L|N|NL|P|PL|S|SE)-\d{{4,5}}(?={_S}+(?P<town>{_TOWN}))"
)
_LABELLED_CODE = re.compile(
    rf"(?i:\b(?:post{_S}?code|postal{_S}code|zip(?:{_S}code)?|plz|postleitzahl)\b)"
    rf"{_S}*:?{_S}*(?P<n>\d{{4}}{_S}?[A-Z]{{2}}|\d{{4,5}})(?![\w\-])"
)
_BEFORE_TOWN = re.compile(rf"(?<![\w.,/\-])(?P<n>\d{{4,5}}){_S}+(?P<town>{_TOWN})")
_YEAR = re.compile(r"(?:19|20)\d\d")
COUNTED = re.compile(
    r"(?:patient|participant|subject|sujet|site|centre|center)e?s?\b", re.IGNORECASE
)
_PIECE_START = re.compile(r"(?:^|[,;\n(|]|\.\s)\s*$")
_NEXT_PIECE = re.compile(r"[^\S\n]*[,(–-][^\S\n]*([^,;()\n.]+)")
_STREET = re.compile(
    rf"(?:^|[,;:\n(|])\s*(?:\d{{1,4}}[A-Za-z]?,?{_S}+[^\W\d_][^,;:\n\d]*"
    rf"|[^\W\d_][^,;:\n\d]*{_S}\d{{1,4}}{_S}?[A-Za-z]?)\s*[,\n]\s*$"
)
"""A house number with a name, before a comma: "71 Larkspur Road, ", "Kaaiweg 57, "."""


def _postcodes(text: str) -> list[Detection]:
    known = [*detect_postcodes(text), *detect_dates(text)]
    found: dict[tuple[int, int], str] = {m.span(): POSTCODE_METHOD for m in _UK.finditer(text)}

    def signs(start: int, end: int) -> tuple[bool, bool]:
        """A country after the town that stops at *end*; a street before *start*."""
        after = _NEXT_PIECE.match(text, end)
        return (
            after is not None and names_a_country(after[1]),
            _STREET.search(text[max(0, start - 80) : start]) is not None,
        )

    letters_after = set()
    for match in _DUTCH.finditer(text):
        letters_after.add(match.start())
        confirmed = any(signs(match.start(), match.end()))
        usual = match["letters"] in NOT_LETTERS
        if usual and not confirmed:
            continue  # "5000 IU Heparin", "2016 EU Regulation"
        sure = confirmed and not usual and not _YEAR.match(match.group())
        span = match.start(), match.end("letters")
        found[span] = POSTCODE_METHOD if sure else UNSURE_POSTCODE_METHOD
    for match in _PREFIXED.finditer(text):
        confirmed = any(signs(match.start(), match.end("town")))
        found[match.span()] = POSTCODE_METHOD if confirmed else UNSURE_POSTCODE_METHOD
    for match in _BEFORE_TOWN.finditer(text):
        if match.start() in letters_after:
            continue
        country, street = signs(match.start(), match.end())
        starts = _PIECE_START.search(text[max(0, match.start() - 80) : match.start()])
        plain = not (
            _YEAR.fullmatch(match["n"])
            or COUNTED.match(match["town"])
            or match["town"] in NOT_LETTERS
        )
        if country and starts and plain:
            found[match.span("n")] = POSTCODE_METHOD
        elif country or street:
            found[match.span("n")] = UNSURE_POSTCODE_METHOD
    found |= {m.span("n"): POSTCODE_METHOD for m in _LABELLED_CODE.finditer(text)}
    return [
        Detection(start, end, "POSTCODE", method)
        for (start, end), method in sorted(found.items())
        if not _overlaps(start, end, known)
    ]


def detect_foreign_formats(text: str) -> list[Detection]:
    """National telephone numbers and postcodes of other countries (FR-89)."""
    return _phones(text) + _postcodes(text)
