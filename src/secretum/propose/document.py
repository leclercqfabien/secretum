# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""First terms of a study, read in its documents (FR-84).

A person who creates a study has a protocol, a synopsis or a list of sites, not a list
of terms. This module reads one or more documents and proposes the terms of the study
denylist, one line per organisation, product, site or person, with the other ways in
which the documents write it. It only proposes: the person unticks, corrects or
completes in the window of Secretum.app, and nothing is written without them (SR-07).

It uses the detection of a run (FR-01, FR-82, FR-83), and rules of its own for the
product and the study, whose names have no known format:

- registration numbers (NCT, EU CT, EudraCT, ID-RCB, CIV);
- codes such as ``ABC-1234`` and ``ABC-1234-301``: when both stand in the documents, the
  short one is the product and the long one the study;
- words always written in capitals, with a word beside them that says what they are
  ("the ORTOLAN investigation", "the TIBRAVIA stimulator");
- the name between brackets beside a code (``ABC-1234 (nerulafant)``).
"""

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from secretum.check import file_language
from secretum.detect.common_words import TITLE_WORDS, is_job
from secretum.detect.foreign_formats import detect_foreign_formats
from secretum.detect.french_places import TOWN_METHOD
from secretum.detect.labels import (
    RULE_METHODS,
    DocumentText,
    all_usual,
    lower_case_words,
    short_forms,
)
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.matching import TermMatcher
from secretum.detect.normalise import normalise, normalise_term
from secretum.detect.patterns import CLINICAL_ACRONYMS, detect_dates, detect_phones
from secretum.detect.pipeline import Detector, NerBackend
from secretum.io.document import document_texts
from secretum.io.formats import FileFormat
from secretum.neutralise import NEUTRALISERS
from secretum.replace.mapping import CodeBook

__all__ = ["FAMILIES", "Candidate", "Proposal", "propose_terms", "terms_of_review"]

FAMILIES = (
    "SPONSOR", "CRO", "VENDOR", "PRODUCT", "STUDY", "SITE", "INVESTIGATOR", "PERSON",
    "LOCATION", "TERM",
)  # fmt: skip
"""Categories of the terms of a study, in the order of the window."""
_CONTEXT = 60


@dataclass(frozen=True)
class Candidate:
    """One line of the window: a term, its other spellings, and where it stands."""

    category: str
    term: str
    variants: tuple[str, ...] = ()
    occurrences: int = 0
    before: str = ""
    shown: str = ""
    after: str = ""
    ticked: bool = True
    """False when the model alone, or a weak sign, proposes the term."""
    known: str = ""
    """The term of the study denylist that these spellings complete, if any."""

    @property
    def forms(self) -> tuple[str, ...]:
        return (self.term, *self.variants)


@dataclass(frozen=True)
class Proposal:
    candidates: tuple[Candidate, ...]
    languages: tuple[str, ...]
    """Main language of each document, in order."""
    participant_pattern: str | None = None
    participant_example: str = ""


# ---------------------------------------------------------------- study and product

_REGISTRATION = re.compile(
    r"\b(?:NCT\d{8}|ISRCTN\d{8}|20\d\d-\d{6}-\d{2}(?:-\d{2})?|20\d\d-A\d{5}-\d{2}"
    r"|CIV-(?:[A-Z]{2}-)?\d{2}-\d{2}-\d{6})\b"
)
_CODE = re.compile(
    r"(?<![\w-])[A-Z]{2,6}(?:-?[A-Z]{0,3}\d{1,6})(?:-[A-Z]{0,3}\d{1,4}){0,2}(?![\w-])"
)
_NOT_A_CODE = re.compile(
    r"(?:ICH|ISO|IEC|EN|CTCAE|COVID|SARS|EQ|SF|QLQ|PHQ|GAD|NYHA|ICD|CIM|WHO|OMS|IL|TNF|HLA|CD"
    r"|CYP|HB|SPO|FEV|MRC|GCP|MDR|GDPR|RGPD|IP|USB|IPX|CE|UE|EU|AWG|BP|PH|VAS|ECOG|ASA|BMI)"
    r"[- ]?[A-Z]?\d.*"
)
"""Standards, scales and biological markers, which have the shape of a code."""
_CAPITALS = re.compile(r"(?<![\w-])[^\W\d_a-zß-öø-ÿ]{4,}(?![\w-])")
_GENERAL_ACRONYMS = CLINICAL_ACRONYMS | frozenset(
    "ANSM ANOVA CIOMS CNIL CONSORT COVID CTCAE DSMB ECOG EMEA EQUATOR EUDAMED EUDRACT GDPR"
    " HIPAA HIV IDMC IMPD ISO ISRCTN IWRS LOCF MCMC MEDDRA MHRA MMRM NIHSS NYHA RECIST RGPD"
    " SPIRIT STROBE SUSAR TITLE WHODRUG".split()
)
_STUDY_WORD = r"(?:study|studies|trial|investigation|extension|étude|essai|investigation clinique)"
_PRODUCT_WORD = (
    r"(?:tablets?|capsules?|injections?|solution|syringes?|system|devices?|stimulators?|electrodes?"
    r"|implants?|applications?|software|app|kits?|inhibitor|arm|comprimés?|gélules?|dispositifs?"
    r"|système|logiciel|implant|électrodes?|stimulateurs?|seringues?|inhibiteur|mg|placebo)"
)
_KIND_OF_PRODUCT = re.compile(_PRODUCT_WORD, re.IGNORECASE)
_STUDY_NEAR = (
    re.compile(rf"\s(?:\w+\s)?{_STUDY_WORD}\b", re.IGNORECASE),
    re.compile(rf"\b{_STUDY_WORD}\s(?:\w+\s)?$", re.IGNORECASE),
)
_PRODUCT_NEAR = (
    re.compile(rf"[®™]|\s(?:\w+\s){{0,2}}{_PRODUCT_WORD}\b", re.IGNORECASE),
    re.compile(rf"\b{_PRODUCT_WORD}\s(?:\w+\s)?$", re.IGNORECASE),
)
_STUDY_LABEL = re.compile(
    r"\b(?:acronym|acronyme|short title|titre court|(?:protocol|study|trial|plan) (?:number|code"
    r"|identifier|id|no)|sponsor protocol identifier|(?:numéro|code|n[°o]) (?:du |de l'|d')?"
    r"(?:protocole|étude|essai))\b",
    re.IGNORECASE,
)
_PRODUCT_LABEL = re.compile(
    r"\b(?:investigational (?:medicinal )?(?:product|device|drug)|study (?:drug|product|device)"
    r"|trial intervention|product (?:name|code)|(?:médicament|produit) (?:expérimental|étudié"
    r"|à l'étude)|dispositif (?:médical )?(?:expérimental|étudié)|DCI|INN|IMP)\b",
    re.IGNORECASE,
)
_NAME = r"[^\W\d_]{5,}"
_BRACKETS = re.compile(
    rf"(?<![\w-])({_NAME}|[A-Z][A-Z0-9-]{{3,}})\s\(({_NAME}|[A-Z][A-Z0-9-]{{3,}})\)"
)


@dataclass
class _Mention:
    text: str
    start: int
    end: int

    def context(self) -> tuple[str, str, str]:
        line_start = max(self.text.rfind("\n", 0, self.start) + 1, self.start - _CONTEXT)
        line_end = self.text.find("\n", self.end)
        line_end = len(self.text) if line_end < 0 else line_end
        return (
            " ".join(self.text[line_start : self.start].split()),
            " ".join(self.text[self.start : self.end].split()),
            " ".join(self.text[self.end : min(line_end, self.end + _CONTEXT)].split()),
        )


@dataclass
class _Found:
    category: str
    ticked: bool
    where: _Mention
    forms: list[str] = field(default_factory=list)

    def candidate(self) -> Candidate:
        before, shown, after = self.where.context()
        return Candidate(
            self.category,
            self.forms[0],
            tuple(self.forms[1:]),
            0,
            before,
            shown,
            after,
            self.ticked,
        )


def _in_capitals(text: str) -> bool:
    """A heading or a cell all in capitals says nothing of the words in it."""
    words = [w for w in re.findall(r"[^\W\d_]+", text) if len(w) > 1]
    return len(words) > 1 and all(word.isupper() for word in words)


def _study_and_product(texts: Sequence[DocumentText], usual: frozenset[str]) -> list[_Found]:
    """Registration numbers, codes, and words always in capitals."""
    abbreviations = {item.label.strip() for item in texts if item.label and item.text.strip()}
    first: dict[str, _Mention] = {}
    votes: dict[str, Counter[str]] = {}
    counts: Counter[str] = Counter()
    codes: dict[str, None] = {}
    registered: dict[str, None] = {}
    paired: dict[str, str] = {}

    def see(word: str, text: str, start: int, end: int, label: str | None) -> None:
        first.setdefault(word, _Mention(text, start, end))
        counts[word] += 1
        vote = votes.setdefault(word, Counter())
        # What stands just before counts when it is a label of the same line.
        near = f"{label or ''} {text[max(0, start - 30) : start]}"
        if _STUDY_LABEL.search(near):
            vote["STUDY"] += 10
        if label is not None and _PRODUCT_LABEL.search(label):
            vote["PRODUCT"] += 10
        before, after = text[max(0, start - 40) : start], text[end : end + 40]
        vote["STUDY"] += bool(_STUDY_NEAR[0].match(after) or _STUDY_NEAR[1].search(before))
        vote["PRODUCT"] += bool(_PRODUCT_NEAR[0].match(after) or _PRODUCT_NEAR[1].search(before))

    for item in texts:
        text = item.text
        for match in _REGISTRATION.finditer(text):
            registered.setdefault(match.group())
            first.setdefault(match.group(), _Mention(text, *match.span()))
        for match in _CODE.finditer(text):
            word = match.group()
            if not _NOT_A_CODE.fullmatch(word) and not _REGISTRATION.fullmatch(word):
                codes.setdefault(word)
                see(word, text, *match.span(), item.label)
        if not _in_capitals(text):
            for match in _CAPITALS.finditer(text):
                word = match.group()
                if word not in _GENERAL_ACRONYMS and word not in abbreviations:
                    see(word, text, *match.span(), item.label)
        for match in _BRACKETS.finditer(text):
            paired.setdefault(match[1], match[2])
            paired.setdefault(match[2], match[1])
            for group in (1, 2):
                first.setdefault(match[group], _Mention(text, *match.span(group)))

    found: list[_Found] = []

    def keep(word: str, category: str, *, ticked: bool) -> None:
        found.append(_Found(category, ticked, first[word], [word]))

    for word in registered:
        keep(word, "STUDY", ticked=True)
    families = {word.split("-")[0] for word in codes}
    products: set[str] = set()
    for word in codes:
        longer = [other for other in codes if other.startswith(f"{word}-")]
        shorter = [other for other in codes if word.startswith(f"{other}-")]
        if longer:
            keep(word, "PRODUCT", ticked=True)
            products.add(word)
        elif shorter:
            keep(word, "STUDY", ticked=True)
        elif votes[word]["STUDY"] >= 10 or (
            word.count("-") == 2 and word.split("-")[0] in families
        ):
            keep(word, "STUDY", ticked=votes[word]["STUDY"] > 0)
        elif votes[word]["PRODUCT"] >= 10 or (counts[word] > 1 and "-" in word):
            keep(word, "PRODUCT", ticked=votes[word]["PRODUCT"] >= 10)
            products.add(word)
    for word, other in paired.items():  # "ABC-1234-202 (HERON)"
        if word in codes and word not in products and other in votes and other not in codes:
            votes[other]["STUDY"] += 10
    for word in [word for word in votes if word not in codes]:
        vote = votes[word]
        if all_usual(word, usual) or (counts[word] < 2 and not vote["STUDY"]):
            continue
        study, product = vote["STUDY"], vote["PRODUCT"]
        if not study and not product:
            keep(word, "TERM", ticked=False)
        elif study > product:
            keep(word, "STUDY", ticked=True)
        else:
            keep(word, "PRODUCT", ticked=True)
            products.add(word)
    for word in sorted(products & paired.keys()):
        other = paired[word]
        if other not in votes and not is_job(other) and not _KIND_OF_PRODUCT.fullmatch(other):
            keep(other, "PRODUCT", ticked=True)
    found.sort(key=lambda f: FAMILIES.index(f.category))
    return found


# ---------------------------------------------------------------- persons

_TITLED = re.compile(
    rf"(?P<title>(?:(?:{'|'.join(TITLE_WORDS)})\b\.?\s*)*)(?P<name>.*)", re.IGNORECASE | re.DOTALL
)

_TITLE_BEFORE = re.compile(rf"\b(?:{'|'.join(TITLE_WORDS)})\b\.?[ \u00a0]$", re.IGNORECASE)


_PARTICLES = frozenset("le la les de du des d van von der den ter ten del della di da dos".split())
"""Words that start a surname, never a first name."""


@dataclass
class _Person:
    title: str
    names: tuple[str, ...]
    """The words of the name, in the order of the document."""

    @classmethod
    def read(cls, form: str) -> "_Person":
        match = _TITLED.fullmatch(" ".join(form.split()))
        assert match is not None  # noqa: S101 - every part may be empty
        return cls(match["title"].strip(), tuple(match["name"].split()))

    @property
    def full(self) -> bool:
        """A first name and a surname, in any order: "Yann Le Goff", "Le Goff Yann"; but
        "Le Goff" is a surname alone."""
        own = self.names[self.particles :]
        return len(own) >= 2 and not _initial(self.names[0])

    @property
    def particles(self) -> int:
        """How many words of a surname stand before its main word, at the start."""
        words = [normalise_term(name) in _PARTICLES for name in self.names]
        return words.index(False) if False in words else len(words)

    def same(self, other: "_Person") -> bool:
        """Whether *other*, a shorter or reversed form, may be this person."""
        mine = [normalise_term(word) for word in self.names]
        theirs = [normalise_term(word) for word in other.names]
        if sorted(mine) == sorted(theirs):
            return True
        if not theirs:
            return False
        if _initial(other.names[0]):
            return mine[1:] == theirs[1:] and mine[0][0] == theirs[0][0]
        return mine[1:] == theirs

    def equals(self, other: "_Person") -> bool:
        """The same words, in any order: "Petitjean Anne" is "Anne Petitjean"."""
        return sorted(map(normalise_term, self.names)) == sorted(map(normalise_term, other.names))

    def could_be(self, other: "_Person") -> bool:
        """Whether *other*, with a title or an initial, could also name this person. Wider
        than :meth:`same`: it only serves to see that a short form has several readings."""
        mine = {normalise_term(word) for word in self.names}
        theirs = {normalise_term(word) for word in other.names if not _initial(word)}
        initials = {normalise_term(word)[0] for word in other.names if _initial(word)}
        firsts = {word[0] for word in mine - theirs}
        return bool(theirs) and theirs <= mine and initials <= firsts


def _initial(word: str) -> bool:
    letters = word.replace(".", "").replace("-", "")
    return ("." in word and len(letters) <= 2) or len(letters) == 1


@dataclass
class _Line:
    """A person: the line made for them, and how they were written until now."""

    found: _Found
    names: list[_Person]
    proposed: bool
    """False for a person that the list or the document only makes known."""
    joins: bool = True

    def is_full(self, person: _Person) -> bool:
        return any(name.full and name.equals(person) for name in self.names)

    def takes(self, person: _Person) -> bool:
        return self.joins and any(len(n.names) > 1 and n.same(person) for n in self.names)


def _listed(*lists: Denylist | None) -> list[_Line]:
    """The people that the lists already hold."""
    entries = [entry for one in lists if one is not None for entry in one.entries]
    return [
        _Line(
            _Found(entry.category, False, _Mention("", 0, 0), list(entry.forms)),
            [_Person.read(form) for form in entry.forms],
            proposed=False,
        )
        for entry in entries
        if entry.category in ("INVESTIGATOR", "PERSON")
    ]


def _group_persons(
    found: Sequence[_Found], listed: Sequence[_Line] = (), others: Sequence[str] = ()
) -> list[_Found]:
    """One line per person, with the forms that hold a title or a first name.

    A surname alone is never a spelling: "Page" or "Petit" would be replaced as a word.
    A title and a surname, or an initial, join a line only when one person can bear them,
    among those found, those *listed* and the *others* that the document names: two people
    must never share a code (R-09).
    """
    people = [(item, _Person.read(item.forms[0])) for item in found]
    lines = list(listed)

    def propose(line: _Line, item: _Found, form: str | None) -> None:
        if form is not None and not line.proposed:
            line.proposed = True
            line.found.where = item.where
        _join(line.found, item, form)

    titled: list[tuple[_Line, _Person]] = []
    for item, person in people:
        if not person.full:
            continue
        name = " ".join(person.names)
        line = next((line for line in lines if line.is_full(person)), None)
        if line is None:
            line = _Line(_Found(item.category, item.ticked, item.where, [name]), [person], True)
            lines.append(line)
        else:
            propose(line, item, name)
        if person.title:
            titled.append((line, person))
    for name in others:
        person = _Person.read(name)
        if person.names and not any(line.is_full(person) for line in lines):
            unused = _Found("PERSON", False, _Mention("", 0, 0), [name])
            lines.append(_Line(unused, [person], proposed=False, joins=False))

    def bearers(person: _Person) -> list[_Line]:
        return [line for line in lines if any(name.could_be(person) for name in line.names)]

    for line, person in titled:
        # "Le Goff Yann" does not say where the surname ends.
        full = next((n for n in line.names if n.full and not n.particles), None)
        short = _Person(person.title, full.names[1:] if full else ())
        if full and bearers(short) == [line]:
            _add_form(line.found, " ".join((short.title, *short.names)))
    rest: list[_Found] = []
    for item, person in people:
        if person.full or not person.names:
            continue
        matches = bearers(person)
        written = " ".join((person.title, *person.names)).strip()
        if len(matches) == 1 and matches[0].takes(person):
            keep = person.title or _initial(person.names[0])
            propose(matches[0], item, written if keep else None)
        elif not matches or person.title or len(person.names) > 1:
            rest.append(_Found(item.category, False, item.where, [written]))
    return [line.found for line in lines if line.proposed] + rest


def _add_form(line: _Found, form: str) -> None:
    if normalise_term(form) not in {normalise_term(known) for known in line.forms}:
        line.forms.append(form)


def _join(line: _Found, item: _Found, form: str | None) -> None:
    line.ticked = line.ticked or item.ticked
    if item.category == "INVESTIGATOR":
        line.category = "INVESTIGATOR"
    if form is not None:
        _add_form(line, form)


# ---------------------------------------------------------------- sites, organisations

_KIND_WORDS = frozenset(
    "centre centres hospitalier hospitaliers universitaire regional groupe hopital hopitaux"
    " clinique polyclinique institut prive privee ch chu chr chru gh hp de du des la le les l d"
    " hospital infirmary the of university".split()
)


def _own_words(site: str) -> tuple[str, ...]:
    """The words of a site that tell it from another ("CH des Trois-Balmes")."""
    words = re.findall(r"[^\W_]+", normalise_term(site))
    return tuple(word for word in words if word not in _KIND_WORDS)


def _group_sites(found: Sequence[_Found]) -> list[_Found]:
    lines: dict[tuple[str, ...], _Found] = {}
    for item in sorted(found, key=lambda f: -len(f.forms[0])):  # the full name first
        key = _own_words(item.forms[0]) or (item.forms[0],)
        if key in lines:
            _join(lines[key], item, item.forms[0])
        else:
            lines[key] = _Found(item.category, item.ticked, item.where, [item.forms[0]])
    order = {id(item.where): index for index, item in enumerate(found)}
    return sorted(lines.values(), key=lambda line: order[id(line.where)])


_KINDS = {
    "ch": "centre hospitalier",
    "chr": "centre hospitalier regional",
    "chu": "centre hospitalier universitaire",
    "chru": "centre hospitalier regional universitaire",
    "gh": "groupe hospitalier",
    "hp": "hopital prive",
    "centres": "centre",
    "hospitaliers": "hospitalier",
    "hopitaux": "hopital",
    "hospital": "hopital",
    "privee": "prive",
}
_LITTLE_WORDS = frozenset("de du des la le les l d the of".split())


def _kind(site: str) -> frozenset[str]:
    """The kind of a site: "CHU de Rennes" and "Centre Hospitalier Universitaire de Rennes"
    have the same, "Clinique du Lac" and "Hopital du Lac" do not."""
    words = [w for w in re.findall(r"[^\W_]+", normalise_term(site)) if w in _KIND_WORDS]
    long = " ".join(_KINDS.get(word, word) for word in words).split()
    return frozenset(long) - _LITTLE_WORDS


def _same_site(name: str, short: str) -> bool:
    return _own_words(name) == _own_words(short) and _kind(short) in (_kind(name), frozenset())


def _same_company(name: str, short: str) -> bool:
    shorter = {normalise_term(form) for form in (name, *short_forms(name))}
    return normalise_term(short) in shorter


def _group_certain(
    found: Sequence[_Found], others: Sequence[str], same: Callable[[str, str], bool]
) -> list[_Found]:
    """The forms of one site or company on one line, the longest first, when nothing says
    that they could be two: a short form that fits several names, among those found and the
    *others* already listed or left as they are, has its own line, not ticked."""
    lines: list[_Found] = []
    for item in sorted(found, key=lambda f: -len(f.forms[0])):
        name = item.forms[0]
        fits = [line for line in lines if same(line.forms[0], name)]
        apart = [o for o in others if same(o, name) and not any(same(f.forms[0], o) for f in fits)]
        if len(fits) == 1 and not apart:
            _join(fits[0], item, name)
        else:
            ticked = item.ticked and len(fits) + len(apart) < 2
            lines.append(_Found(item.category, ticked, item.where, [name]))
    return lines


# ---------------------------------------------------------------- participant numbers

_NUMBER = re.compile(r"(?<![\w./-])(?:[A-Z]{1,3}-?)?\d{2,4}(?:-\d{2,4}){1,2}(?![\w/-])")


def _participants(texts: Sequence[DocumentText]) -> tuple[str | None, str]:
    """The format shared by the participant numbers, and an example.

    Numbers of one shape that start alike ("301-14-001", "301-02-007") are participant
    numbers when the document has two of them, or says "participant" beside one.
    """
    groups: dict[tuple[str, str], dict[str, bool]] = {}
    for item in texts:
        text = item.text
        others = [*detect_dates(text), *detect_phones(text)]
        foreign = [(d.start, d.end) for d in detect_foreign_formats(text)]
        others_at = [(d.start, d.end) for d in others]
        others_at += [match.span() for match in _REGISTRATION.finditer(text)]
        for match in _NUMBER.finditer(text):
            if any(start < match.end() and match.start() < end for start, end in others_at):
                continue
            head, _, tail = match.group().partition("-")
            around = text[max(0, match.start() - 60) : match.end() + 30]
            near = f"{item.label or ''} {item.column or ''} {around}"
            named = re.search(r"participant|patient|subject|sujet", near, re.IGNORECASE)
            # "01-003-0045" also has the shape of a telephone number: the words beside it say
            # which one it is.
            if named is None and any(s < match.end() and match.start() < e for s, e in foreign):
                continue
            group = groups.setdefault((head, re.sub(r"\d", "N", tail)), {})
            group[match.group()] = group.get(match.group(), False) or named is not None
    likely = [
        (sum(named.values()), len(named), head, tail, next(iter(named)))
        for (head, tail), named in groups.items()
        if any(named.values()) and tail.count("N") >= 3
    ]
    if not likely:
        return None, ""
    _, _, head, tail, example = max(likely, key=lambda item: item[:2])
    return f"{head}-{tail}", example


# ---------------------------------------------------------------- all


def _mentions(
    detector: Detector, data: bytes, file_format: FileFormat
) -> list[tuple[str, str, _Mention]]:
    """(category, method, place) of what a run would replace, with empty lists."""
    book = CodeBook(Denylist(()), record=True)
    NEUTRALISERS[file_format](data, detector, book)
    return [(o.category, o.method, _Mention(o.text, o.start, o.end)) for o in book.occurrences]


def _certain(category: str, method: str, value: str) -> bool:
    if method.startswith("presidio:"):
        # A title and a name, or a first name and a surname.
        return category == "PERSON" and len(value.split()) >= 2
    return method.startswith((RULE_METHODS, TOWN_METHOD, "list:", "pattern:name")) and (
        "unsure" not in method
    )


def propose_terms(
    documents: Sequence[tuple[bytes, FileFormat]],
    ner: NerBackend | None,
    *,
    french_places: bool = True,
    known: Denylist | None = None,
    common: Denylist | None = None,
    allowlist: Allowlist | None = None,
) -> Proposal:
    """The terms of the study denylist proposed for *documents* (FR-84).

    What the denylist *known* already holds is not proposed again; a new spelling of
    one of its terms is proposed with that term. A term of the *common* denylist is not
    proposed either; another spelling of it is proposed as a term of the study, because a
    study never changes the common list.
    """
    languages = tuple(file_language(data, file_format) for data, file_format in documents)
    read = [document_texts(data, file_format) for data, file_format in documents]
    texts = [item for document in read for item in document]
    usual = lower_case_words(item.text for item in texts)
    base = Detector(Denylist(()), allowlist or Allowlist(()), ner=ner, french_places=french_places)

    found = _study_and_product(texts, usual)
    taken = {normalise_term(form) for item in found for form in item.forms}
    organisations: dict[str, _Found] = {}
    sites: list[_Found] = []
    persons: list[_Found] = []
    towns: dict[str, _Found] = {}
    for (data, file_format), language in zip(documents, languages, strict=True):
        # The labels of one document serve for all of them.
        detector = base.for_language(language).for_document(texts)
        roles = {normalise_term(t.term): t for t in detector.labelled}
        for category, method, where in _mentions(detector, data, file_format):
            value = " ".join(where.text[where.start : where.end].split())
            key = normalise_term(value)
            term = roles.get(key)
            category = category if term is None else term.category
            ticked = _certain(category, method, value)
            if key in taken:
                continue
            if category in ("SPONSOR", "CRO", "VENDOR"):
                main = term.main if term is not None and term.main else value
                # "Laboratoires X" and "X Pharma SAS" are one company, on one line.
                own = normalise_term((short_forms(main) or [main])[-1])
                line = organisations.setdefault(own, _Found(category, True, where, [main]))
                _add_form(line, main)
                _add_form(line, value)
            elif category == "SITE":
                sites.append(_Found("SITE", ticked, where, [value]))
            elif category == "PERSON":
                bare = " ".join(_Person.read(value).names)
                term = roles.get(normalise_term(bare))
                role = term.role if term is not None else "PERSON"
                title = _TITLE_BEFORE.search(where.text[: where.start])
                if title is not None:  # the rules of a label leave the title out
                    value = f"{title.group().strip()} {value}"
                persons.append(_Found(role, ticked, where, [value]))
            elif category == "LOCATION":
                line = towns.setdefault(key, _Found("LOCATION", ticked, where, [value]))
                line.ticked = line.ticked or ticked
    found += [
        *organisations.values(),
        *_group_sites(sites),
        *_group_persons(persons, _listed(known, common)),
    ]
    found += towns.values()
    pattern, example = _participants(texts)
    candidates = _counted([item.candidate() for item in found], texts)
    return Proposal(_without_known(candidates, known, common), languages, pattern, example)


def terms_of_review(
    values: Sequence[tuple[str, str, bool]],
    *,
    known: Denylist,
    common: Denylist,
    others: Sequence[tuple[str, str]] = (),
) -> tuple[Candidate, ...]:
    """The terms that a finished review can add to the study denylist (FR-14).

    *values* holds the category and the text of each value that a person chose to
    neutralise, and False when the value is also a usual word ("Tours"): in a denylist it
    would be replaced everywhere, so its line is not ticked. Nor is a surname alone. The
    forms of one person, site or company are on one line. Terms already listed are left out.

    The person decided on each value apart, and cannot split a line afterwards: forms share
    a line only when they can name one person, site or company. *others* holds the category
    and the text of the values of the document that are not proposed.
    """
    lines: dict[str, list[_Found]] = {family: [] for family in FAMILIES}
    for category, value, own in values:
        text = " ".join(value.split())
        # A list has one line per term, with these marks between its forms.
        if category in lines and not text.startswith("#") and not re.search(r"[;|]", text):
            lines[category].append(_Found(category, own, _Mention(text, 0, len(text)), [text]))
    beside: dict[str, list[str]] = {family: [] for family in FAMILIES}
    for category, value in others:
        if category in beside:
            beside[category].append(" ".join(value.split()))
    people = [*beside["INVESTIGATOR"], *beside["PERSON"]]
    persons = [*lines.pop("INVESTIGATOR"), *lines.pop("PERSON")]
    for entry in (*known.entries, *common.entries):
        beside.setdefault(entry.category, []).extend(entry.forms)
    found = _group_certain(lines.pop("SITE"), beside["SITE"], _same_site)
    found += _group_persons(persons, _listed(known, common), people)
    for family in ("SPONSOR", "CRO", "VENDOR"):
        found += _group_certain(lines.pop(family), beside[family], _same_company)
    found += [item for family in lines.values() for item in family]
    candidates = sorted(
        (item.candidate() for item in found), key=lambda item: FAMILIES.index(item.category)
    )
    return _without_known(candidates, known, common)


def _counted(candidates: Sequence[Candidate], texts: Sequence[DocumentText]) -> list[Candidate]:
    """The candidates with the number of places where one of their forms stands, by family,
    the ticked ones first."""
    forms = TermMatcher((form, i) for i, item in enumerate(candidates) for form in item.forms)
    counts: Counter[int] = Counter()
    for item in texts:
        counts.update(key for _, _, key in forms.find(normalise(item.text)))
    counted = [replace(item, occurrences=counts[i]) for i, item in enumerate(candidates)]
    return sorted(
        (item for item in counted if item.occurrences),
        key=lambda item: (FAMILIES.index(item.category), not item.ticked),
    )


def _without_known(
    candidates: Sequence[Candidate], known: Denylist | None, common: Denylist | None
) -> tuple[Candidate, ...]:
    shared = {normalise_term(f) for e in (common.entries if common else ()) for f in e.forms}
    listed = {
        normalise_term(form): entry
        for entry in (known.entries if known else ())
        for form in entry.forms
    }
    left: list[Candidate] = []
    for item in candidates:
        entries = {id(e): e for f in item.forms if (e := listed.get(normalise_term(f)))}
        new = tuple(f for f in item.forms if normalise_term(f) not in listed.keys() | shared)
        if not entries:
            if new:
                left.append(replace(item, term=new[0], variants=new[1:]))
        elif new and len(entries) == 1:
            (entry,) = entries.values()
            left.append(replace(item, term=new[0], variants=new[1:], category=entry.category,
                                known=entry.term))  # fmt: skip
    return tuple(left)
