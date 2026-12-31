# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Telephone numbers and postcodes of countries other than France (FR-89).

The French formats and the international telephone numbers are in ``patterns.py``.
A national telephone number is found by its leading zero and its groups, or by a label
beside it. A postcode of four or five digits looks like any other number: it is found
only with a sign that it is one (a country, a country prefix, a label), and needs a
decision when the only sign is a street before it.
"""

import re

from secretum.detect.countries import names_a_country
from secretum.detect.matching import Detection
from secretum.detect.patterns import detect_dates, detect_phones, detect_postcodes

__all__ = ["POSTCODE_METHOD", "UNSURE_POSTCODE_METHOD", "detect_foreign_formats"]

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
        if not _overlaps(start, end, known)
    ]


_UPPER = "A-ZÀ-ÖØ-Þ"
_LINKS = (
    "am|an|an der|aan de|aan den|de|de la|del|den|der|di|do|du|im|in|la|le|na|nad|ob|on|sur|upon"
)
_TOWN = rf"[{_UPPER}][\w'’\-]+(?:{_S}(?:(?:{_LINKS}){_S})?[{_UPPER}][\w'’\-]*){{0,3}}"
_UK = re.compile(rf"(?<![\w\-])[A-Z]{{1,2}}\d[A-Z\d]?{_S}\d[ABD-HJLNP-UW-Z]{{2}}(?![\w\-])")
_DUTCH = re.compile(rf"(?<![\w\-])[1-9]\d{{3}}{_S}?[A-Z]{{2}}(?={_S}+{_TOWN})(?!{_S}?[A-Z]{{3}})")
_PREFIXED = re.compile(
    rf"(?<![\w\-])(?:A|B|CH|CZ|D|DK|E|FI|I|L|N|NL|P|PL|S|SE)-\d{{4,5}}(?={_S}+{_TOWN})"
)
_LABELLED_CODE = re.compile(
    rf"(?i:\b(?:post{_S}?code|postal{_S}code|zip(?:{_S}code)?|plz|postleitzahl)\b)"
    rf"{_S}*:?{_S}*(?P<n>\d{{4,5}})(?![\w\-])"
)
_BEFORE_TOWN = re.compile(rf"(?<![\w.,/\-])(?P<n>\d{{4,5}}){_S}+{_TOWN}")
_NEXT_PIECE = re.compile(r"[^\S\n]*[,(–-][^\S\n]*([^,;()\n.]+)")
_STREET = re.compile(
    rf"(?:^|[,;:\n(|])\s*(?:\d{{1,4}}[A-Za-z]?,?{_S}+[^\W\d_][^,;:\n\d]*"
    rf"|[^\W\d_][^,;:\n\d]*{_S}\d{{1,4}}{_S}?[A-Za-z]?)\s*[,\n]\s*$"
)
"""A house number with a name, before a comma: "71 Larkspur Road, ", "Kaaiweg 57, "."""


def _postcodes(text: str) -> list[Detection]:
    known = [*detect_postcodes(text), *detect_dates(text)]
    found: dict[tuple[int, int], str] = {}
    for pattern in (_UK, _DUTCH, _PREFIXED):
        found |= {m.span(): POSTCODE_METHOD for m in pattern.finditer(text)}
    found |= {m.span("n"): POSTCODE_METHOD for m in _LABELLED_CODE.finditer(text)}
    for match in _BEFORE_TOWN.finditer(text):
        after = _NEXT_PIECE.match(text, match.end())
        if after is not None and names_a_country(after[1]):
            found[match.span("n")] = POSTCODE_METHOD
        elif _STREET.search(text[max(0, match.start() - 80) : match.start()]):
            found.setdefault(match.span("n"), UNSURE_POSTCODE_METHOD)
    return [
        Detection(start, end, "POSTCODE", method)
        for (start, end), method in sorted(found.items())
        if not _overlaps(start, end, known)
    ]


def detect_foreign_formats(text: str) -> list[Detection]:
    """National telephone numbers and postcodes of other countries (FR-89)."""
    return _phones(text) + _postcodes(text)
