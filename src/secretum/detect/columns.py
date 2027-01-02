# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Table columns whose header says what every cell holds (FR-01, FR-02, FR-69, FR-71).

In a CSV file, an Excel sheet or a Word table, the text of the first row is the
column header of the cells below it. Four kinds of columns are recognised in v1.0:

- initials: a header that contains "initiales" or "initials" (FR-69);
- person names: a header made only of name words (nom, prénom, name, surname…),
  their qualifiers (de naissance, d'usage, last, first, du patient, investigator…)
  and connectors (et, and, of), such as ``NOM``, ``Nom et prénom``, ``NOM_PRENOM``,
  ``Patient name`` (FR-71). Any other word makes it something else: ``Nom du
  centre``, ``Site name``, ``Nom de l'étude`` are not name columns;
- postcodes: a header with "code postal", "postcode", "zip"… (FR-01, FR-89);
- years: a header that speaks of a date, a year or a birth, such as ``Year of
  birth``, ``Année de naissance``, ``Date of diagnosis`` (FR-02), but not of a number
  by year (``Patients per year``).
"""

import re
import unicodedata
from functools import lru_cache

__all__ = [
    "has_known_header",
    "is_initials_header",
    "is_name_header",
    "is_only_a_header",
    "is_postcode_header",
    "is_year_header",
]

_INITIALS = re.compile(r"(?<![a-z])(?:initiales|initials)(?![a-z])", re.IGNORECASE)
# A name header is made only of name words and connectors, with at least one name
# word: "NOM", "Prénom", "Nom et prénom", "NOM_PRENOM", "Nom du patient",
# "Patient name", "Investigator name". Any other word ("Nom du centre", "Site
# name", "Nom de l'étude") makes it something else.
_NAME_WORDS = frozenset(
    "nom noms prenom prenoms name names surname surnames forename forenames"
    " lastname firstname givenname familyname".split()
)
_QUALIFIERS = frozenset(
    "last first given family naissance usage jeune fille marital maritale complet complete"
    " full patient patiente participant participante sujet subject investigateur"
    " investigatrice investigator medecin doctor principal principale co epouse epoux"
    " usuel usuelle".split()
)
_CONNECTORS = frozenset("de du des d et and of the la le l s".split())
_POSTCODE = re.compile(
    r"(?<![a-z])(?:codes? postal|codes? postaux|cp|post ?codes?|postal codes?|zip(?: ?codes?)?|plz)"
    r"(?![a-z])"
)
_YEAR_WORDS = frozenset(
    "year years annee annees birth naissance born ne nee yob dob ddn date dates".split()
)
_BY_YEAR = frozenset("per par by number nombre nb total n".split())
# A cell that is a header and nothing else. "Née" or "born" is not enough: it also
# stands between two names ("DUPONT née MARTIN"), and "BORN" is a surname.
_HEADER_NOUNS = _NAME_WORDS | frozenset(
    "initiales initials cp postcode postcodes zip zipcode plz postal postale postaux"
    " year years annee annees naissance yob dob ddn date dates".split()
)
_HEADER_WORDS = (
    _HEADER_NOUNS
    | _QUALIFIERS
    | _CONNECTORS
    | frozenset(
        "code codes post birth ne nee e au a en in at ou or jj mm aaaa dd yyyy"
        " inclusion diagnosis diagnostic visite visit consentement consent signature"
        " randomisation randomization enrolment enrollment entree entry sortie exit deces death"
        " debut start fin end derniere dernier last premiere premier contact".split()
    )
)
_BORN_ON = re.compile(r"(?i:née?(?:\(e\))?|born) (?:le|on)")
_SPLIT = re.compile(r"[\s'/&,+\-()]+")


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("’", "'"))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    plain = re.sub(r"[_\s]+", " ", plain)
    return plain.strip(" :.*")


def is_initials_header(header: str | None) -> bool:
    """A column of participant initials (FR-69)."""
    return header is not None and _INITIALS.search(header) is not None


@lru_cache(maxsize=4096)  # the same header for every cell of a column (TR-03)
def is_name_header(header: str | None) -> bool:
    """A column of person names, surnames or first names (FR-71)."""
    if header is None:
        return False
    words = [w for w in _SPLIT.split(_fold(header)) if w]
    if not any(w in _NAME_WORDS for w in words):
        return False
    return all(w in _NAME_WORDS or w in _QUALIFIERS or w in _CONNECTORS for w in words)


@lru_cache(maxsize=4096)
def is_postcode_header(header: str | None) -> bool:
    """A column of postcodes (FR-01, FR-89)."""
    return header is not None and _POSTCODE.search(_fold(header)) is not None


@lru_cache(maxsize=4096)
def is_year_header(header: str | None) -> bool:
    """A column where a year alone is a date, such as a year of birth (FR-02)."""
    if header is None:
        return False
    words = {w for w in _SPLIT.split(_fold(header)) if w}
    return not words.isdisjoint(_YEAR_WORDS) and words.isdisjoint(_BY_YEAR)


@lru_cache(maxsize=4096)
def is_only_a_header(text: str) -> bool:
    """A cell made only of header words: "Date de naissance", and not "MARTIN née DUPONT".

    Asked of a cell that may also be a value, where a word of birth or a date inside a
    longer text says nothing: a name taken for a header would stay in clear text.
    """
    words = [w for w in _SPLIT.split(_fold(text)) if w]
    if _BORN_ON.fullmatch(text.strip()):  # "Né(e) le"
        return True
    return not _HEADER_NOUNS.isdisjoint(words) and all(w in _HEADER_WORDS for w in words)


def has_known_header(header: str | None) -> bool:
    """A column of one of the kinds above: its cells are read one by one."""
    return (
        is_initials_header(header)
        or is_name_header(header)
        or is_postcode_header(header)
        or is_year_header(header)
    )
