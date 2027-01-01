# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Organisations, sites and persons that the document itself names (FR-83).

No list and no model knows a small company or a site outside the French register. Two
closed sets of rules, in French and in English, propose them; a person decides on every
one (FR-40), nothing is replaced and nothing is added to a list without that decision:

- :func:`detect_establishments`: a word such as "Clinique", "Institut" or "Infirmary"
  with the capitalised words that name the establishment;
- :func:`labelled_terms`: the value that stands beside a label ("Sponsor", "CRO",
  "Site", "Coordonnateur") in a table, after it on a line ("Promoteur : ..."), or after
  a phrase ("sponsored by"), then the short form of a company name ("Castelrive" for
  "Castelrive Clinical Research").
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache

from secretum.detect.common_words import TITLE_WORDS, is_job, only_titles
from secretum.detect.countries import names_a_country
from secretum.detect.french_places import HOSPITAL_METHOD
from secretum.detect.matching import Detection
from secretum.detect.normalise import normalise_term
from secretum.detect.patterns import NULL_MARKERS

__all__ = [
    "ESTABLISHMENT_METHOD",
    "EXTENSION_METHOD",
    "LABEL_METHOD",
    "RULE_METHODS",
    "SHORT_LABEL_METHOD",
    "DocumentText",
    "LabelledTerm",
    "all_usual",
    "beside_hospital",
    "detect_establishments",
    "label_category",
    "labelled_terms",
    "lower_case_words",
    "short_forms",
]

RULE_METHODS = "rule:"
ESTABLISHMENT_METHOD = "rule:establishment"
EXTENSION_METHOD = "rule:establishment-unsure"
"""Words beside a hospital of the French list, which may belong to its name."""
LABEL_METHOD = "rule:label"
SHORT_LABEL_METHOD = "rule:label-short"
"""A single word, replaced only where it was found, that is with a capital letter."""


@dataclass(frozen=True)
class DocumentText:
    """A piece of text of a document: in a table, with its column header and, in a table
    of two columns, the text of the first cell of the row."""

    text: str
    column: str | None = None
    label: str | None = None


@dataclass(frozen=True)
class LabelledTerm:
    term: str
    category: str
    role: str = ""
    """``INVESTIGATOR`` for a person that the document calls so; otherwise the category.
    In a file, a person found by a rule is a ``PERSON``, as for the language model."""
    main: str = ""
    """For a short form of a company name, the name that stands in the document."""

    @property
    def short(self) -> bool:
        return len(self.term.split()) == 1


# ---------------------------------------------------------------- words

_LOWER_LINKS = "a à au aux d de del der des di du en et for l la le les of sur the van von"
_LINKS = frozenset(_LOWER_LINKS.split())
_WORD = r"(?:St\. )?[^\W\d_]+(?:['’&-][^\W\d_]+)*"
_CAPITAL = r"(?-i:(?=[^\W\d_a-zß-öø-ÿ]))" + _WORD
_SPACE = r"[ \u00a0\u202f]"
_LINK = rf"(?:(?:{'|'.join(sorted(_LINKS - {'d', 'l'}))}){_SPACE}|[dl]['’])"

_COMPANY_FORMS = frozenset(
    "ab ag bv co corp corporation eurl gmbh inc kg limited llc llp ltd nv plc pty sa sarl sas"
    " sasu se spa srl".split()
)
_COMPANY_WORDS = _COMPANY_FORMS | frozenset(
    "analytics biologics bioscience biosciences biotech biotechnologies care clinical"
    " clinique cliniques company consulting contract cro data development developpement"
    " diagnostics digital dispositifs europe france global group groupe health healthcare"
    " imagerie imaging international lab laboratoire laboratoires laboratories laboratory labs"
    " life management medical medicale medicaux medtech organisation organization"
    " pharma pharmaceutical pharmaceuticals pharmaceutique pharmaceutiques recherche"
    " research sante science sciences scientific services societe solutions statistics"
    " systems technologies technology therapeutics trial trials uk us".split()
)
"""Words of a company name that do not tell one company from another."""


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("’", "'"))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


_LETTERS = re.compile(r"[^\W\d_]+")


_ADDRESS = re.compile(r"\S*(?:@|://|[^\W\d_]\.[^\W\d_])\S*")


def lower_case_words(texts: Iterable[str]) -> frozenset[str]:
    """The words written without a capital letter in a document, without accents nor plural.

    An e-mail or Internet address does not count: it writes a company name in lower case.
    """
    return frozenset(
        _stem(_plain(word))
        for text in texts
        for word in _LETTERS.findall(_ADDRESS.sub(" ", text))
        if word.islower()
    )


def all_usual(text: str, usual: frozenset[str]) -> bool:
    """True if *text* holds words, each also written in lower case in the document."""
    words = [_stem(_plain(word)) for word in _LETTERS.findall(text)]
    return bool(words) and all(word in usual for word in words)


# ---------------------------------------------------------------- establishments

_KIND = (
    r"(?:(?:groupe|centre)s?\s+hospitaliers?(?:\s+(?:et\s+)?(?:universitaires?|r[ée]gional"
    r"|intercommunal|sp[ée]cialis[ée]|g[ée]n[ée]ral|priv[ée]))*"
    r"|h[ôo]pital|h[ôo]pitaux|(?:poly)?clinique|maternit[ée]|institut|fondation|CHU|CHRU|CHR|CHI|CH|GH"
    r"|centre\s+(?:m[ée]dical|de\s+sant[ée]|d['’]investigation\s+clinique)"
    r"|maison\s+de\s+sant[ée])"
)
_FRENCH_NAME = re.compile(
    rf"(?<![\w-]){_KIND}"
    rf"(?:{_SPACE}+[a-zà-öø-ÿ-]{{4,}}){{0,2}}{_SPACE}+"
    rf"(?:{_LINK}{_SPACE}*){{0,2}}{_CAPITAL}"
    rf"(?:{_SPACE}(?:{_LINK}{_SPACE}*){{0,2}}{_CAPITAL}){{0,4}}",
    re.IGNORECASE,
)
_ENGLISH_KIND = (
    r"(?:Hospitals?|Infirmary|Clinic|Hospice|Institute|Medical\ Cent(?:re|er)|Health\ Cent(?:re|er)"
    r"|Cancer\ Cent(?:re|er)|NHS(?:\ Foundation)?\ Trust)"
)
_ENGLISH_BEFORE = re.compile(
    rf"(?<![\w-]){_CAPITAL}(?:\ (?:(?:of|and|the)\ )?{_CAPITAL}){{0,5}}?\ {_ENGLISH_KIND}(?!\w)"
    rf"(?:\ {_ENGLISH_KIND})*"
)
_ENGLISH_AFTER = re.compile(
    rf"(?<![\w-])(?:{_CAPITAL}\ ){{0,3}}?{_ENGLISH_KIND}\ (?:of|for)\ (?:the\ )?"
    rf"{_CAPITAL}(?:\ (?:(?:of|and|the)\ )?{_CAPITAL}){{0,4}}"
)
_CLINICAL = re.compile(rf"([^\W\d_]+){_SPACE}+$")
"""Word before "clinique": after a noun it is an adjective ("étude clinique Ortolan")."""
_GENERIC = frozenset(
    "a academic all and any central children city clinic clinical community coordinating"
    " day each emergency every field for general health home hospital hospitals infirmary"
    " institute investigating investigator investigators lead local main medical name"
    " national nhs number of off on other our outpatient participating private public"
    " referring regional research same site sites specialist study teaching the this trial"
    " trials trust university visit with your centre center cancer foundation in at from"
    " department ward patient patients participant participants phase list adresse nom"
    " investigateur investigateurs participants etude essai promoteur sponsor".split()
)
"""Words that do not name an establishment on their own."""

_KIND_WORDS = _LINKS | frozenset(
    "ap aphm aphp centre centres ch chi chr chru chu clinic clinique ghu gh general groupe hopital"
    " hopitaux hospital hospitalier hospitaliers hospitals institut intercommunal maternite"
    " polyclinique prive regional specialise universitaire universitaires university".split()
)
"""Words that say what an establishment is, not its name."""
_STOPS = frozenset(
    "coordinateur coordinating coordinator coordonnateur coordonnatrice coordinatrice"
    " investigateur investigateurs investigator investigators investigatrice participant"
    " participants patient patients promoteur sponsor".split()
) | frozenset(TITLE_WORDS)
"""Words that open something else than the name of an establishment."""


def _name_end(
    text: str,
    start: int,
    end: int,
    usual: frozenset[str] = frozenset(),
    stops: frozenset[str] = _STOPS,
) -> int:
    """Where a name read in ``text[start:end]`` stops: before a courtesy title, a role, a
    trade or a word of *usual* that stands after a word of the name ("Clinique du Docteur
    Martin" keeps its title)."""
    named = False
    last = start
    for match in _LETTERS.finditer(text, start, end):
        word = _plain(match.group())
        alone = match.start() == start or text[match.start() - 1].isspace()
        if named and alone and word not in _LINKS:
            if word in stops or is_job(match.group()) or _stem(word) in usual:
                return last
        if word not in _KIND_WORDS:
            named = True
        if word not in _LINKS:
            last = match.end()
    return end


def beside_hospital(
    text: str, longer: Detection, start: int, end: int, usual: frozenset[str]
) -> list[Detection]:
    """What to add when *longer* holds a hospital of the French list, at *start*, *end*.

    The hospital is certain, the words beside it are not (FR-83): they are proposed
    apart, so that a person named after the hospital never enters its code, and so that
    the hospital is replaced whatever the decision. Words that only say what the
    establishment is ("Groupe hospitalier") go with the hospital.
    """
    found: list[Detection] = []
    first, last = start, end
    before = _LETTERS.findall(_plain(text[longer.start : start]))
    if all(word in _KIND_WORDS for word in before):
        first = longer.start
    elif not any(word in _STOPS for word in before):
        stop = longer.start + len(text[longer.start : start].rstrip())
        found.append(Detection(longer.start, stop, "SITE", EXTENSION_METHOD))
    after = [m for m in _LETTERS.finditer(text, end, longer.end)]
    if all(_plain(m.group()) in _KIND_WORDS for m in after):
        last = longer.end
    else:
        # The hospital is the word of the name that comes before: a stop may come first.
        stop = _name_end(text, start, longer.end, usual) if after else end
        names = [m for m in after if m.end() <= stop and _plain(m.group()) not in _LINKS]
        if names:
            found.append(Detection(names[0].start(), stop, "SITE", EXTENSION_METHOD))
    if (first, last) != (start, end):
        found.append(replace(longer, start=first, end=last, method=HOSPITAL_METHOD))
    return found


def detect_establishments(text: str) -> list[Detection]:
    """Establishments named in *text* by a usual word and capitalised words."""
    found: list[Detection] = []
    for pattern in (_FRENCH_NAME, _ENGLISH_BEFORE, _ENGLISH_AFTER):
        for match in pattern.finditer(text):
            start, end = match.span()
            if pattern is not _ENGLISH_BEFORE:
                end = _name_end(text, start, end)
            value = _plain(match.group())
            if value.startswith("clinique"):
                before = _CLINICAL.search(text[max(0, start - 30) : start])
                if before and _plain(before[1]) not in _LINKS | {"une", "in", "at", "and"}:
                    continue
            words = _LETTERS.findall(_plain(match.group()))
            if pattern is not _FRENCH_NAME:
                # A word that opens the sentence is not part of the name ("The", "Each").
                skipped = 0
                while words[skipped:] and words[skipped] in {"the", "each", "at", "in", "from"}:
                    skipped += 1
                if skipped:
                    start += [m.end() for m in _LETTERS.finditer(match.group())][skipped - 1]
                    while text[start] == " ":
                        start += 1
                    words = words[skipped:]
                if all(word in _GENERIC for word in words):
                    continue
            elif match.group().isupper() and value.startswith("clinique"):
                continue  # a heading in capitals ("PLAN CLINIQUE ...") says nothing
            found.append(Detection(start, end, "SITE", ESTABLISHMENT_METHOD))
    return found


# ---------------------------------------------------------------- labels

_ORGANISATION, _SITE, _PERSON = "organisation", "site", "person"
_LABELS: tuple[tuple[str, str, str], ...] = (
    # (kind, category, words that make the label)
    (_ORGANISATION, "CRO", r"cro|contract research organi[sz]ations?|clinical research organi[sz]"
     r"ations?|organisme de recherche sous contrat|societe de recherche sous contrat|arc externe"),
    (_ORGANISATION, "VENDOR", r"(?:central|local|reference|core|imaging|bioanalytical|safety)"
     r"(?: \w+)? lab(?:orator(?:y|ies))?|lab(?:orator(?:y|ies))|laboratoires? (?:central|centralise"
     r"|d'analyses?|de reference)|vendors?|suppliers?|(?:service |technology )?providers?"
     r"|sub-?contractors?|manufacturers?|legal representatives?|fournisseurs?|prestataires?"
     r"|sous-traitants?|fabricants?|representants? legal|mandataire"),
    (_ORGANISATION, "SPONSOR", r"(?:legal )?sponsors?|co-?sponsors?|promoteurs?|co-?promoteurs?"
     r"|(?:study |trial )?funder|financeur|marketing authori[sz]ation holder"),
    (_SITE, "SITE", r"(?:(?:investigational |investigating |investigator |study |trial |clinical "
     r"|coordinating |lead |participating )?(?:sites?|cent(?:re|er)s?|hospitals?|institutions?"
     r"|establishments?|clinics?))|(?:centres?|sites?|etablissements?|hopital|hopitaux"
     r"|cliniques?)(?: (?:investigateurs?|investigatrices?|coordonnateurs?|coordinateurs?"
     r"|participants?|associes?|de l'etude|de l'essai|de sante|d'inclusion|de recherche))?"),
    (_PERSON, "PERSON", r"(?:(?:national |international |chief |principal |lead |site |study )?"
     r"(?:coordinating |co-?ordinating |co-|sub-)?investigators?)"
     r"|(?:study |trial |site |national )?"
     r"co-?ordinators?|(?:medical|sponsor|responsible) (?:expert|monitor|contact|physician)"
     r"|sponsor medical expert|(?:clinical |study |trial )?(?:project manager|project lead)"
     r"|(?:lead |trial |study )?(?:statistician|biostatistician)|signator(?:y|ies)|monitor"
     r"|(?:co-?)?investigat(?:eur|rice)s?(?: (?:principal|principale|coordonnateur|coordinateur"
     r"|coordonnatrice|coordinatrice))?|(?:medecin )?(?:coordonnat|coordinat)(?:eur|rice)s?"
     r"(?: (?:national|nationale|de l'etude|principal))?|chefs? de projet(?: clinique)?"
     r"|responsables? (?:medical|medicale|du promoteur|medical du promoteur|de l'etude"
     r"|scientifique)|attachee? de recherche clinique|arc|(?:bio)?statisticien(?:ne)?"),
)  # fmt: skip
_EXTRA = re.compile(
    r"\b(?:name|names|address|details|nom|noms|adresse|coordonnees|raison sociale|and|et|of|de|du"
    r"|des|la|le|the|in|for|pour|dans|european union|eu|union europeenne|ue|france|study|trial"
    r"|etude|essai|no|number|numero|\d{1,2})\b|\b[ld]'|\(s\)|n[o°]|[/&,()]"
)
"""What a label may hold besides its listed words."""
_LABEL_WORDS = [
    (kind, category, re.compile(rf"(?<![\w-])(?:{words})(?![\w-])"))
    for kind, category, words in _LABELS
]
_INVESTIGATOR = re.compile(r"investigat|coordonnat|coordinat(?:eur|rice)|coordinating")
_MAX_LABEL = 90


@dataclass(frozen=True)
class _Label:
    kind: str
    category: str
    role: str


@lru_cache(maxsize=4096)  # the same header for every cell of a column (TR-03)
def _label(label: str | None) -> _Label | None:
    """What the values beside *label* are, or None.

    Only a label made of listed words counts: "Sponsor protocol identifier" and "Site
    distribution" name something else. The first listed word gives the category.
    """
    if label is None or len(label) > _MAX_LABEL:
        return None
    rest = " ".join(_plain(label).split()).strip(" :.*-–")
    first: tuple[int, _Label] | None = None
    for kind, category, pattern in _LABEL_WORDS:
        while (match := pattern.search(rest)) is not None:
            if first is None or match.start() < first[0]:
                investigator = kind == _PERSON and _INVESTIGATOR.search(match.group())
                role = "INVESTIGATOR" if investigator else category
                first = (match.start(), _Label(kind, category, role))
            # The same length, so that positions stay those of the label.
            rest = rest[: match.start()] + " " * len(match.group()) + rest[match.end() :]
    if first is None or _EXTRA.sub(" ", rest).strip():
        return None
    return first[1]


def label_category(label: str | None) -> str | None:
    """The category of the values beside *label*, or None if it is not a listed label."""
    found = _label(label)
    return None if found is None else found.category


_LINE_LABEL = re.compile(
    r"^[ \t•*–-]*([^\W\d_][^:\n]{1,88}?)[ \t\u00a0\u202f]*:[ \t\u00a0]*(\S.*)$", re.M
)
_PHRASES = (
    (re.compile(r"\b(?:sponsored|funded|financed|promu(?:e|s|es)?|financ[ée]+s?)\s+(?:by|par)\s+",
                re.IGNORECASE), "SPONSOR"),
    (re.compile(r"\b(?:developed|d[ée]velopp[ée]+s?|marketed|commercialis[ée]+s?)\s+(?:by|par)\s+",
                re.IGNORECASE), "SPONSOR"),
    (re.compile(r"\b(?:manufactured|supplied|provided|hosted|fabriqu[ée]+s?|fourni(?:e|s|es)?"
                r"|h[ée]berg[ée]+s?)\s+(?:by|par)\s+", re.IGNORECASE), "VENDOR"),
    (re.compile(r"\b(?:CRO|contract research organi[sz]ation)\s*,?\s+(?=[^\W\d_a-z])"), "CRO"),
)  # fmt: skip
_CHAIN = re.compile(rf"{_CAPITAL}(?:{_SPACE}(?:{_LINK}{_SPACE}*)?{_CAPITAL}){{0,5}}")
_SEGMENT_END = re.compile(r"[,;:()\n\r\t|/]|\s[–—-]\s|\d|\.(?=\s|$)")
_TITLE = re.compile(
    r"(?:(?:dr|pr|prof|docteur|professeur|m|mme|mr|mrs|ms)\b\.?\s*)+", re.IGNORECASE
)


def _segment(value: str) -> str:
    """The first element of a value: what stands before a comma, a digit or a bracket."""
    value = value.strip()
    end = _SEGMENT_END.search(value)
    return " ".join((value[: end.start()] if end else value).split()).strip(" .'’\"«»")


def _accept(value: str, kind: str, usual: frozenset[str], *, column: bool) -> str | None:
    """*value* if it can be the name of a *kind* of thing, else None."""
    if not 3 <= len(value) <= 80 or _plain(value) in NULL_MARKERS or only_titles(value):
        return None
    if _label(value) is not None or is_job(value):
        return None
    if kind != _PERSON and _TITLE.match(value):
        return None  # a person beside the label of an organisation
    words = value.split()
    if len(words) > 8 or not words or all_usual(value, usual):
        return None
    capitals = [any(c.isupper() for c in w) for w in words]
    if not any(capitals):
        return None
    named = [c for w, c in zip(words, capitals, strict=True) if _plain(w) not in _LINKS]
    if kind == _PERSON:
        # A person has two words or more here, each with a capital letter.
        return value if len(words) in (2, 3, 4, 5) and all(named) else None
    if len(words) > 1 and not any(capitals[1:]):
        return None  # a sentence: "To be determined", "Keeps a copy"
    if all(w in _COMPANY_WORDS | _GENERIC for w in _LETTERS.findall(_plain(value))):
        return None
    if column and kind == _ORGANISATION:
        return None  # a table of tasks: "Approves", "Writes the Report"
    return value


def short_forms(name: str) -> list[str]:
    """Shorter forms of a company name: without its legal form, then without the words
    that every company uses. None when nothing distinctive would remain."""
    words = name.split()
    forms: list[str] = []
    while len(words) > 1 and _plain(words[-1]).replace(".", "") in _COMPANY_FORMS:
        words.pop()
        forms = [" ".join(words)]
    own = [i for i, word in enumerate(words) if _plain(word) not in _COMPANY_WORDS | _LINKS]
    if own:
        short = " ".join(words[own[0] : own[-1] + 1])
        if len(short) >= 4 and short != name and short not in forms:
            forms.append(short)
    return forms


def labelled_terms(
    texts: Iterable[DocumentText], usual: frozenset[str] = frozenset()
) -> tuple[LabelledTerm, ...]:
    """The terms that the labels of a document point to, in order, each once.

    *usual* holds the words that the document also writes in lower case: a value made
    only of them ("Approves", "Responsible") is not a name.
    """
    found: dict[str, LabelledTerm] = {}

    def add(value: str, label: _Label, *, column: bool = False) -> None:
        title = _TITLE.match(value.strip()) if label.kind == _PERSON else None
        value = value.strip()[title.end() :] if title else value
        segment = _segment(value)
        if label.kind != _PERSON:  # "Site: CHU de Rennes Dr Paul Martin"
            stops = _STOPS if label.kind == _SITE else frozenset(TITLE_WORDS)
            segment = segment[: _name_end(segment, 0, len(segment), stops=stops)]
        name = _accept(segment, label.kind, usual, column=column)
        if name is None or (label.kind != _PERSON and names_a_country(name)):
            return  # "Site: Germany" (FR-77)
        forms = short_forms(name) if label.kind == _ORGANISATION else []
        for form in (name, *forms):
            if not all_usual(form, usual):
                main = "" if form == name else name
                term = LabelledTerm(form, label.category, label.role, main)
                found.setdefault(normalise_term(form), term)

    for item in texts:
        beside = _label(item.label)
        above = _label(item.column) if beside is None else None
        if beside is not None:
            add(item.text, beside)
        elif above is not None:
            add(item.text, above, column=True)
        for match in _LINE_LABEL.finditer(item.text):
            named = _label(match[1])
            if named is not None:
                add(match[2], named)
        for pattern, category in _PHRASES:
            for match in pattern.finditer(item.text):
                chain = _CHAIN.match(item.text, match.end())
                if chain is not None:
                    add(chain.group(), _Label(_ORGANISATION, category, category))
    return tuple(found.values())
