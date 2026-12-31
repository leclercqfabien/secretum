# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Common words that the language model takes for names or places (FR-01, FR-74).

The models propose some headings, visit numbers, labels of annexes and courtesy
titles as persons or places ("Signatures", "S12", "Annex B", "Dr"). Such a proposal
is set aside when the whole span is on this short, closed list (decision of
28/12/2026). The list is applied to named entities only: denylists, patterns, name
columns and the terms added in the review are never filtered.

Safeguard: after a courtesy title the word may be a surname ("M. Champ"), so the
proposal is kept.
"""

import re

from secretum.detect.normalise import normalise_term

__all__ = [
    "TITLE_ARTICLES",
    "TITLE_WORDS",
    "after_title",
    "heading_title",
    "is_common_word",
    "is_job",
    "only_titles",
]

TITLE_WORDS = (
    "dr", "pr", "prof", "docteur", "professeur", "m", "mme", "mlle", "mr", "mrs", "ms",
    "monsieur", "madame", "mademoiselle",
)  # fmt: skip
"""Courtesy titles, in lower case without the full stop (FR-70; also used by the check)."""
TITLE_ARTICLES = ("le", "la")
"""Articles that may stand between two titles (``M. le Dr``)."""

_TITLES = re.compile(
    rf"\s*(?:(?:{'|'.join(TITLE_WORDS)})\b\.?\s*(?:(?:{'|'.join(TITLE_ARTICLES)})\b\s*)?)*",
    re.IGNORECASE,
)

_WORDS = frozenset(
    normalise_term(word)
    for word in (
        "audit", "centre", "centres", "champ", "champs", "critère", "critères", "list", "liste",
        "montant", "président", "présidente", "signature", "signatures", "téléphone",
        "abbreviations", "annex", "annexe", "appendix", "background", "comité", "comités",
        "committee", "committees", "concomitant", "example", "exemple", "glossary", "références",
        "references", "résumé", "summary", "synopsis", "biostatistician", "investigator",
        "investigators", "item", "monitor", "participant", "participants", "patient",
        "patients", "sponsor", "visit", "visits",
    )
)  # fmt: skip
"""Headings and form labels seen as false names or places on the test set."""

_JOBS = frozenset(
    normalise_term(word)
    for word in (
        "anaesthetist", "anesthésiste", "biologist", "biologiste", "biostatisticien",
        "biostatisticienne", "biostatistician", "cardiologist", "cardiologue", "chirurgien",
        "chirurgienne", "coordinateur", "coordinatrice", "coordinator", "coordonnateur",
        "coordonnatrice", "dermatologist", "dermatologue", "diabetologist", "diabétologue",
        "endocrinologist", "endocrinologue", "epidemiologist", "épidémiologiste",
        "gastroenterologist", "gastroentérologue", "geriatrician", "gynaecologist",
        "gynécologue", "gériatre", "haematologist", "hématologue", "hepatologist",
        "hépatologue", "immunologist", "immunologiste", "infectiologue", "infirmier",
        "infirmière", "internist", "interniste", "midwife", "nephrologist", "néphrologue",
        "neurologist", "neurologue", "neurosurgeon", "nurse", "nutritionist", "obstetrician",
        "obstétricien", "oncologist", "oncologue", "ophthalmologist", "ophtalmologue",
        "orthopaedist", "orthopédiste", "paediatrician", "pédiatre", "pathologist",
        "anatomopathologiste", "pharmacien", "pharmacienne", "pharmacist", "pharmacologist",
        "pharmacologue", "physician", "physiotherapist", "kinésithérapeute", "pneumologue",
        "psychiatre", "psychiatrist", "psychologist", "psychologue", "pulmonologist",
        "radiologist", "radiologue", "rheumatologist", "rhumatologue", "sage-femme",
        "statisticien", "statisticienne", "statistician", "stomatologue", "surgeon",
        "toxicologist", "toxicologue", "urologist", "urologue", "virologist", "virologue",
    )
)  # fmt: skip
"""Medical specialties and trades of a clinical study. A surname such as "Boulanger" is
not on the list; after a courtesy title no word is set aside."""
_JOB_QUALIFIERS = frozenset(
    "chief clinical clinique clinician deputy general head hospitalier hospitaliere"
    " interventional junior lead medical medicale paediatric principal research senior site"
    " study trial".split()
)

_LABEL = re.compile(
    r"(?:annexe?|appendix|figure|item|section|table|tableau|visite?) "
    r"(?:[A-Z]|\d{1,2}(?:\.\d{1,2})*)|phases? (?:I|II|III|IV)[ab]?",
    re.IGNORECASE,
)
"""Label of a part of a document ("Annex B", "Table 3") or phase of a study."""
_PART = re.compile(
    r"\s*(?:(?:annexe?|appendix|appendice|figure|item|section|table|tableau) "
    r"(?:[IVX]{1,4}|[A-Z]|\d{1,2}(?:\.\d{1,2})*)\b(?:[ .:)–-]+|$)|\d{1,2}(?:\.\d{1,2})+\.? +)",
    re.IGNORECASE,
)
"""Label or number that opens a heading ("Annex E. Committees", "6.7 Concomitant")."""
_VISIT = re.compile(r"[SVJMDW](?!0\d\d)\d{1,3}")
"""Week, visit, day or month number (``S12``, ``V3``, ``J28``); ``S001`` has the usual
shape of a subject number and is kept."""
_ARTICLE_LAST = re.compile(rf"\b(?:{'|'.join(TITLE_ARTICLES)})\s*$", re.IGNORECASE)
_NUMERAL = re.compile(r"(?:I|II|III|IV)[ab]?")
_PHASE_BEFORE = re.compile(r"\bphases?\s+$", re.IGNORECASE)
_TITLE_BEFORE = re.compile(
    rf"\b(?:{'|'.join(TITLE_WORDS)})\b\.?\s*(?:(?:{'|'.join(TITLE_ARTICLES)})\s+)?$",
    re.IGNORECASE,
)


def only_titles(text: str) -> bool:
    """True if *text* is only courtesy titles (each a whole word) and spaces.

    An article may follow each title, also the last one: *text* may be what stands
    before a term ("M. le " before "Dr Martin", FR-70).
    """
    return _TITLES.fullmatch(text) is not None


def after_title(before: str) -> bool:
    """True if *before*, the text that stands before a word, ends with a courtesy title."""
    return _TITLE_BEFORE.search(before) is not None


def is_job(text: str) -> bool:
    """True if *text* is only the name of a trade ("Urologist", "Lead statistician")."""
    words = [normalise_term(word) for word in text.split()]
    return any(word in _JOBS for word in words) and all(
        word in _JOBS or word in _JOB_QUALIFIERS for word in words
    )


def heading_title(text: str, start: int, end: int) -> int | None:
    """Where the title starts, if ``text[start:end]`` holds the first words of a heading
    that a label or a number opens ("Annex B. Example"); None anywhere else."""
    line = max(text.rfind(char, 0, start) for char in "\n\r") + 1
    label = _PART.match(text, line)
    if label is None or not start <= label.end() < end:
        return None
    return label.end()


def is_common_word(text: str, start: int, end: int) -> bool:
    """True if ``text[start:end]`` is wholly a listed common word, used as such."""
    span = text[start:end]
    if only_titles(span):
        # After a title, a last "Le" or "La" may be a surname ("Mme Le").
        return _ARTICLE_LAST.search(span) is None
    before = text[max(0, start - 40) : start]
    if after_title(before):
        return False
    if normalise_term(span) in _WORDS or _VISIT.fullmatch(span) or _LABEL.fullmatch(span):
        return True
    if is_job(span):
        return True
    return _NUMERAL.fullmatch(span) is not None and _PHASE_BEFORE.search(before) is not None
