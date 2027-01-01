# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection pipeline (FR-04, FR-05, FR-07, FR-08, FR-70).

1. Denylist (FR-03), regular expressions (FR-01, FR-02, FR-67 to FR-69), the list of
   French towns and hospitals (FR-82) and named entity recognition (FR-01) run on the
   same text. Named entities that are only
   a listed common word are set aside (FR-74).
2. The allowlist excludes pattern and NER detections inside allowlisted terms;
   denylist detections are kept and conflicts reported (FR-05).
3. Overlaps are resolved (FR-70): an NER span that adds only a courtesy title
   (Dr, Pr, M., Mme…) to a denylist term gives way to the denylist detection, so
   that the term keeps its denylist code; otherwise the longest span wins; at
   equal length, the denylist wins; then the earliest start, then the method
   name, so that the result is the same at every execution (FR-08).
"""

import copy
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from secretum.detect.common_words import (
    TITLE_ARTICLES,
    TITLE_WORDS,
    heading_title,
    is_common_word,
    only_titles,
)
from secretum.detect.countries import without_countries
from secretum.detect.foreign_addresses import detect_foreign_addresses, without_known_values
from secretum.detect.foreign_formats import detect_foreign_formats
from secretum.detect.french_places import HOSPITAL_METHOD, TOWN_METHOD, detect_french_places
from secretum.detect.labels import (
    EXTENSION_METHOD,
    LABEL_METHOD,
    SHORT_LABEL_METHOD,
    DocumentText,
    LabelledTerm,
    all_usual,
    beside_hospital,
    detect_establishments,
    labelled_terms,
    lower_case_words,
)
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.matching import (
    ACCEPTED_METHOD,
    ADDED_METHOD,
    Detection,
    TermMatcher,
    allowlist_matcher,
    apply_allowlist,
    denylist_matcher,
    detect_denylist,
)
from secretum.detect.normalise import normalise, normalise_term
from secretum.detect.patterns import detect_patterns, detect_possible_rpps, participant_regex

__all__ = [
    "TITLE_ARTICLES",
    "TITLE_WORDS",
    "DetectionResult",
    "Detector",
    "NerBackend",
    "only_titles",
    "resolve_overlaps",
    "yield_to_denylist",
    "yields_to_term",
]


class NerBackend(Protocol):
    """Named entity recognition (Presidio in v1.0).

    :meth:`for_language` gives the backend for a document whose main language is
    ``fr`` or ``en`` (FR-04).

    *model_version* names the model in use, for the run report (FR-42); empty
    when it is not known.
    """

    model_version: str

    def for_language(self, language: str) -> "NerBackend": ...

    def detect(self, text: str) -> list[Detection]: ...


@dataclass(frozen=True)
class DetectionResult:
    """Detections to replace, and what was set aside, for the review file and report."""

    detections: tuple[Detection, ...]
    excluded_by_allowlist: tuple[Detection, ...]
    allowlist_conflicts: tuple[Detection, ...]
    overlapped: tuple[Detection, ...]
    signals: tuple[Detection, ...] = ()
    """Values to check by hand, never replaced (possible RPPS numbers, FR-68)."""
    yielded: tuple[Detection, ...] = ()
    """NER spans set aside because they only add a courtesy title to a denylist term."""


def yields_to_term(text: str, start: int, end: int, terms: Sequence[Detection]) -> bool:
    """True if ``text[start:end]`` is a denylist term with courtesy titles before it
    and nothing after it but spaces (FR-70): the denylist code is then used."""
    return any(
        t.start >= start
        and t.end <= end
        and only_titles(text[start : t.start])
        and not text[t.end : end].strip()
        for t in terms
    )


def yield_to_denylist(
    text: str, detections: Sequence[Detection]
) -> tuple[list[Detection], list[Detection]]:
    """Set aside NER spans that add only a courtesy title around a denylist term (FR-70).

    Returns (kept, set aside).
    """
    terms = [d for d in detections if d.from_denylist]
    kept: list[Detection] = []
    aside: list[Detection] = []
    for detection in detections:
        if not detection.from_denylist and detection.method.startswith("presidio:"):
            if yields_to_term(text, detection.start, detection.end, terms):
                aside.append(detection)
                continue
        kept.append(detection)
    return kept, aside


ALWAYS_KEPT = (
    "Declaration of Helsinki",
    "Helsinki Declaration",
    "Déclaration d'Helsinki",
    "Déclaration de Helsinki",
    "SIRET",
)
"""Names of public texts, and the word SIRET, in clear text in every study as if they were
in its allowlist (FR-05). "Helsinki" alone is still a town, and a SIRET number is still
replaced (FR-68)."""


def _priority(detection: Detection) -> tuple[int, int, bool, int, str]:
    """The longest first, then a denylist term; a rule or a list knows better than the
    model what a span is ("Hôpital Saint-Aurèle": a site, not a place)."""
    return (
        -(detection.end - detection.start),
        0 if detection.from_denylist else 1,
        # An accepted value is no better placed than the model that found it.
        detection.method.startswith(("presidio:", ACCEPTED_METHOD)),
        detection.start,
        detection.method,
    )


def _remainders(detection: Detection, kept: Sequence[Detection], text: str) -> list[Detection]:
    """Parts of *detection* that no kept span covers, trimmed; each needs a letter or digit."""
    pieces = [(detection.start, detection.end)]
    for k in kept:
        cut: list[tuple[int, int]] = []
        for start, end in pieces:
            if start < k.end and k.start < end:
                cut += [(start, min(end, k.start)), (max(start, k.end), end)]
            else:
                cut.append((start, end))
        pieces = [(start, end) for start, end in cut if start < end]
    found: list[Detection] = []
    for start, end in pieces:
        while start < end and not text[start].isalnum():
            start += 1
        while end > start and not text[end - 1].isalnum():
            end -= 1
        if start < end:
            method = f"{detection.method}:remainder"
            found.append(Detection(start, end, detection.category, method))
    return found


def resolve_overlaps(
    detections: Sequence[Detection], text: str | None = None
) -> tuple[tuple[Detection, ...], tuple[Detection, ...]]:
    """Keep non-overlapping detections by FR-70 priority; return (kept, dropped).

    With *text*, the part of a partly overlapped detection that no kept span covers
    is kept as a detection of its own (method ``…:remainder``).
    """
    kept: list[Detection] = []
    dropped: list[Detection] = []
    for detection in sorted(set(detections), key=_priority):
        if any(detection.start < k.end and k.start < detection.end for k in kept):
            dropped.append(detection)
        else:
            kept.append(detection)
    # A partly overlapped detection is not lost: the part that no kept span covers
    # is replaced on its own, so no fragment of it stays in clear text.
    if text is not None:
        for detection in sorted(dropped, key=_priority):
            kept.extend(_remainders(detection, kept, text))
    return (
        tuple(sorted(kept, key=lambda d: (d.start, d.end))),
        tuple(sorted(dropped, key=lambda d: (d.start, d.end, d.method))),
    )


def _words_beside(text: str, beside: Detection, found: Sequence[Detection]) -> list[Detection]:
    """The words beside a hospital, without the listed towns, which are certain, and
    without a person of two words or more that the model names ("CHU Rennes Jean Roe")."""
    if beside.method != EXTENSION_METHOD:
        return [beside]
    towns = [d for d in found if d.method == TOWN_METHOD]
    persons = {
        (d.start, d.end)
        for d in found
        if d.category == "PERSON" and " " in text[d.start : d.end].strip()
    }
    return [
        replace(piece, method=EXTENSION_METHOD)
        for piece in _remainders(beside, towns, text)
        if (piece.start, piece.end) not in persons
    ]


def named_places(
    text: str, found: Sequence[Detection], usual: frozenset[str] = frozenset()
) -> list[Detection]:
    """Establishments named by a usual word (FR-83). When one holds a hospital of the
    French list, the hospital stays certain and the words beside it need a decision."""
    hospitals = [(d.start, d.end) for d in found if d.method == HOSPITAL_METHOD]
    places: list[Detection] = []
    for place in detect_establishments(text):
        held = [h for h in hospitals if place.start <= h[0] and h[1] <= place.end]
        if held:
            start, end = max(held, key=lambda h: h[1] - h[0])
            for beside in beside_hospital(text, place, start, end, usual):
                places += _words_beside(text, beside, found)
        else:
            places.append(place)
    return places


def beside_hospitals(text: str, found: Sequence[Detection]) -> list[Detection]:
    """*found*, with the names of the model cut around the hospitals of the French list:
    in "CHU de Rennes Montclair", the model may join "Rennes Montclair", which is longer
    than the hospital. The hospital stays whole, and "Montclair" is proposed apart (FR-83).
    The same goes for a listed town that follows a hospital.
    """
    hospitals = [d for d in found if d.method == HOSPITAL_METHOD]
    hospitals += [  # "Hôpital Pontchaillou Rennes Montclair"
        d
        for d in found
        if d.method == TOWN_METHOD
        and any(h.end < d.start and not text[h.end : d.start].strip() for h in hospitals)
    ]
    kept: list[Detection] = []
    for d in found:
        near = [h for h in hospitals if d.start < h.end and h.start < d.end]
        if near and d.method.startswith("presidio:"):
            kept += [replace(r, method=d.method) for r in _remainders(d, near, text)]
        else:
            kept.append(d)
    return kept


class Detector:
    """Everything needed to detect values in the texts of one run."""

    def __init__(
        self,
        denylist: Denylist,
        allowlist: Allowlist,
        *,
        participant_pattern: str | None = None,
        ner: NerBackend | None = None,
        rejected: Collection[tuple[str, str]] = (),
        added: Sequence[tuple[str, str]] = (),
        accepted: Sequence[tuple[str, str]] = (),
        french_places: bool = False,
    ) -> None:
        """*french_places* looks for the French towns and hospitals of the list (FR-82).

        *rejected*, *added* and *accepted* come from the review file (FR-40):
        *rejected* holds (category, normalised value) pairs that are never replaced;
        *added* holds (term, category) pairs to replace like denylist terms, with
        codes numbered in the run; *accepted* holds the (value, category) pairs
        accepted in the review file, replaced at every occurrence that the allowlist
        does not cover (decision of 17/12/2026, anomaly #37), with the code shown
        in the review file.
        """
        self.denylist = denylist
        self.allowlist = replace(allowlist, terms=(*allowlist.terms, *ALWAYS_KEPT))
        self._denied = denylist_matcher(denylist)
        self.allowed = allowlist_matcher(self.allowlist)
        self.participant: re.Pattern[str] | None = (
            participant_regex(participant_pattern) if participant_pattern else None
        )
        self.ner = ner
        self.french_places = french_places
        self.rejected = frozenset(rejected)
        self.added = tuple(added)
        self._added = TermMatcher((term, index) for index, (term, _) in enumerate(self.added))
        self.accepted = tuple(accepted)
        self._accepted = TermMatcher(
            (value, index) for index, (value, _) in enumerate(self.accepted)
        )
        self._ner_cache: dict[str, list[Detection]] = {}
        self.labelled: tuple[LabelledTerm, ...] = ()
        self._labelled = TermMatcher(())
        self._usual: frozenset[str] = frozenset()

    def for_document(self, texts: Sequence[DocumentText]) -> "Detector":
        """A copy of this detector that has read the whole document once (FR-83, FR-74).

        It looks everywhere for the terms that the labels of the document point to,
        and knows the words that the document writes in lower case.
        """
        other = copy.copy(self)
        other._usual = lower_case_words(item.text for item in texts)
        other.labelled = labelled_terms(texts, other._usual)
        other._labelled = TermMatcher((t.term, i) for i, t in enumerate(other.labelled))
        return other

    def with_accepted(self, accepted: Sequence[tuple[str, str]]) -> "Detector":
        """A copy of this detector that also finds *accepted* values everywhere.

        The copy shares the cache of named-entity results: the model reads each
        text once (FR-40, number of occurrences that an accept replaces).
        """
        other = copy.copy(self)
        other.accepted = tuple(accepted)
        other._accepted = TermMatcher(
            (value, index) for index, (value, _) in enumerate(other.accepted)
        )
        return other

    def for_language(self, language: str) -> "Detector":
        """A copy of this detector for a document whose main language is *language*."""
        other = copy.copy(self)
        if self.ner is not None:
            other.ner = self.ner.for_language(language)
        other._ner_cache = {}
        return other

    def _ner(self, ner: "NerBackend", text: str) -> list[Detection]:
        if not any(char.isalpha() for char in text):
            return []  # a cell of figures holds no name: the tables have many (TR-03)
        cached = self._ner_cache.get(text)
        if cached is None:
            found = [d for d in ner.detect(text) if not is_common_word(text, d.start, d.end)]
            persons = [(d.start, d.end) for d in found if d.category == "PERSON"]
            towns = detect_french_places(text) if self.french_places else []
            places = [(d.start, d.end) for d in towns if d.method in (TOWN_METHOD, HOSPITAL_METHOD)]
            cached = self._ner_cache[text] = [
                replace(d, start=start, end=end)
                for d in found
                for start, end in (
                    without_countries(text, d.start, d.end, persons, places)
                    if d.category == "LOCATION"
                    else [(d.start, d.end)]
                )
            ]
        return list(cached)

    def reviewed(self, text: str, detections: Sequence[Detection]) -> list[Detection]:
        """*detections* without those of values rejected in the review file (FR-40).

        A denylist match is never rejected (the review file refuses it). A French
        town or hospital (FR-82) that lies inside a rejected value goes with it: the
        review file showed only the longer value, so the person has kept the whole of it
        in clear text. A known format inside a rejected value (a date, a telephone
        number) is still replaced.
        """
        if not self.rejected:
            return list(detections)
        kept: list[Detection] = []
        refused: list[Detection] = []
        for d in detections:
            value = normalise_term(text[d.start : d.end])
            is_rejected = not d.from_denylist and (d.category, value) in self.rejected
            (refused if is_rejected else kept).append(d)
        return [
            d
            for d in kept
            if not d.method.startswith("list:french-")
            or not any(r.start <= d.start and d.end <= r.end for r in refused)
        ]

    def _without_heading(self, text: str, detection: Detection) -> Detection | None:
        """*detection* without the label of a heading, None if the title is made of usual
        words ("Annex B. Example"); a name after a label is kept ("Annex B. Jane Roe")."""
        title = heading_title(text, detection.start, detection.end)
        if title is None:
            return detection
        rest = text[title : detection.end]
        if all_usual(rest, self._usual) or is_common_word(text, title, detection.end):
            return None
        return replace(detection, start=max(title, detection.start))

    def _detect_labelled(self, text: str) -> list[Detection]:
        found: list[Detection] = []
        for start, end, key in self._labelled.find(normalise(text)):
            term = self.labelled[key]
            # A single word may also be a usual one: with a capital letter only.
            if not term.short or not text[start].islower():
                method = SHORT_LABEL_METHOD if term.short else LABEL_METHOD
                found.append(Detection(start, end, term.category, method))
        return found

    def _detect_added(self, text: str) -> list[Detection]:
        return [
            Detection(start, end, self.added[key][1], ADDED_METHOD)
            for start, end, key in self._added.find(normalise(text))
        ]

    def _detect_accepted(self, text: str) -> list[Detection]:
        return [
            Detection(start, end, self.accepted[key][1], ACCEPTED_METHOD)
            for start, end, key in self._accepted.find(normalise(text))
        ]

    @property
    def participant_pattern_defined(self) -> bool:
        """False when the study defines no participant pattern (reported, FR-67)."""
        return self.participant is not None

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        """The values to replace in *text*.

        Without *names*, the language model does not read the text: it is a name
        that Word gives to a built-in style (FR-74). Everything else still applies.
        """
        found = detect_denylist(text, self.denylist, self._denied)
        found += detect_patterns(text, self.participant)
        formats = detect_foreign_formats(text)
        found += formats
        if names and self.french_places:
            found += detect_french_places(text)
        if names and self.ner is not None:
            read = [self._without_heading(text, d) for d in self._ner(self.ner, text)]
            found = beside_hospitals(text, [*found, *(d for d in read if d is not None)])
        if names:
            found += named_places(text, found, self._usual)
            found += self._detect_labelled(text)
        found += without_known_values(detect_foreign_addresses(text, formats), found)
        # A value accepted in the review file is replaced at every occurrence, not
        # only where it was detected; the allowlist still applies (FR-05, FR-40).
        found += self._detect_accepted(text)
        allowed = apply_allowlist(text, self.reviewed(text, found), self.allowlist, self.allowed)
        # Terms added in the review file are replaced like denylist terms: the
        # allowlist does not apply to them (FR-05, FR-40).
        candidates, aside = yield_to_denylist(text, [*allowed.kept, *self._detect_added(text)])
        kept, overlapped = resolve_overlaps(candidates, text)
        signals = tuple(
            d
            for d in detect_possible_rpps(text)
            if not any(d.start < k.end and k.start < d.end for k in kept)
        )
        return DetectionResult(
            kept, allowed.excluded, allowed.conflicts, overlapped, signals, tuple(aside)
        )
