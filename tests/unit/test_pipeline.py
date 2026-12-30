# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection pipeline without the language model (FR-05, FR-08, FR-70)."""

from typing import Self

import pytest

from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.matching import Detection
from secretum.detect.normalise import normalise_term
from secretum.detect.patterns import luhn_is_valid
from secretum.detect.pipeline import Detector, resolve_overlaps
from secretum.replace.engine import replace_text
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT

LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
)


class FakeNer:
    """Stands in for Presidio: returns fixed spans."""

    def __init__(self, *items: tuple[str, str]) -> None:
        self.items = items
        self.model_version = "fake"

    def for_language(self, language: str) -> "Self":
        return self

    def detect(self, text: str) -> list[Detection]:
        found = []
        for value, category in self.items:
            start = text.find(value)
            while start != -1:
                found.append(Detection(start, start + len(value), category, f"presidio:{category}"))
                start = text.find(value, start + 1)
        return found


@pytest.mark.req("FR-70")
def test_email_containing_a_denylist_term_is_one_email() -> None:
    text = "Écrire à e.strasser@velmorance.example (Velmorance)."
    detector = Detector(DENYLIST, ALLOWLIST)
    result = detector.detect(text)
    assert [(text[d.start : d.end], d.category) for d in result.detections] == [
        ("e.strasser@velmorance.example", "EMAIL"),
        ("Velmorance", "SPONSOR"),
    ]
    replaced = replace_text(text, result.detections, CodeBook(DENYLIST))
    assert replaced == "Écrire à {EMAIL_0001} ({SPONSOR})."
    assert "velmorance" not in replaced.lower()


@pytest.mark.req("FR-70")
def test_equal_length_denylist_wins() -> None:
    text = "Le promoteur Velmorance Pharma."
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer(("Velmorance Pharma", "PERSON")))
    result = detector.detect(text)
    assert [(d.category, d.method) for d in result.detections] == [("SPONSOR", "denylist")]
    assert [d.method for d in result.overlapped + result.yielded] == ["presidio:PERSON"]


@pytest.mark.req("FR-70")
def test_longest_span_wins() -> None:
    text = "Centre cardiologique du Val-Fleuri"
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer(("Val-Fleuri", "LOCATION")))
    (detection,) = detector.detect(text).detections
    assert (detection.start, detection.end, detection.category) == (0, len(text), "SITE")


@pytest.mark.req("FR-70")
def test_resolution_order_is_stable() -> None:
    a = Detection(0, 5, "PERSON", "presidio:PERSON")
    b = Detection(2, 7, "LOCATION", "presidio:LOCATION")
    c = Detection(6, 9, "DATE", "pattern:x")
    for ordering in ([a, b, c], [c, b, a], [b, a, c]):
        kept, dropped = resolve_overlaps(ordering)
        assert kept == (a, c)
        assert dropped == (b,)


@pytest.mark.req("FR-05")
def test_allowlist_applies_to_ner_not_to_denylist() -> None:
    text = "Le signe de Babinski est absent ; le Dr Babinski n'est pas venu."
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer(("Babinski", "PERSON")))
    result = detector.detect(text)
    assert [text[d.start : d.end] for d in result.detections] == ["Babinski"]
    assert result.detections[0].start == text.rindex("Babinski")
    assert len(result.excluded_by_allowlist) == 1


@pytest.mark.req("FR-67")
def test_participant_pattern_is_reported_when_missing() -> None:
    assert not Detector(DENYLIST, ALLOWLIST).participant_pattern_defined
    detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")
    assert detector.participant_pattern_defined
    text = "Participant 202-03-001 (ML)"
    assert [text[d.start : d.end] for d in detector.detect(text).detections] == [
        "202-03-001",
        "ML",
    ]


@pytest.mark.req("FR-08")
def test_same_input_same_result() -> None:
    text = (FIXTURE_ROOT / "source" / "ae-narrative.txt").read_text(encoding="utf-8")
    detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")
    first = detector.detect(text)
    for _ in range(3):
        assert Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN").detect(text) == first


@pytest.mark.req("FR-70")
@pytest.mark.parametrize(
    "text",
    [
        "Dr Sofiane Belkadi",
        "le Pr. Sofiane Belkadi,",
        "M. Sofiane Belkadi",
        "M. le Dr Sofiane Belkadi",
        "Mme la Pr Sofiane Belkadi",
    ],
)
def test_a_title_does_not_take_the_denylist_code_away(text: str) -> None:
    span = text.strip("le ,")
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer((span, "PERSON")))
    result = detector.detect(text)
    assert [(d.category, d.code) for d in result.detections] == [
        ("INVESTIGATOR", "{INVESTIGATOR_04}")
    ]
    assert [d.method for d in result.yielded] == ["presidio:PERSON"]
    assert not result.overlapped  # set aside for a title, not a conflict


@pytest.mark.req("FR-70")
def test_a_letter_after_the_term_is_not_a_title() -> None:
    text = "Sofiane Belkadi M"
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer((text, "PERSON")))
    result = detector.detect(text)
    assert not result.yielded
    assert [(d.start, d.end) for d in result.detections] == [(0, len(text))]


@pytest.mark.req("FR-70")
def test_a_longer_name_still_wins() -> None:
    text = "Sofiane Belkadi-Morel"
    detector = Detector(DENYLIST, ALLOWLIST, ner=FakeNer((text, "PERSON")))
    assert [d.category for d in detector.detect(text).detections] == ["PERSON"]


@pytest.mark.req("FR-70")
def test_partial_overlap_leaves_no_fragment() -> None:
    text = "3 place Saint Pierre Centre hospitalier Val-Fleuri"
    a = Detection(0, len("3 place Saint Pierre Centre"), "ADDRESS", "pattern:address")
    b = Detection(len("3 place Saint Pierre "), len(text), "SITE", "denylist", "{SITE_03}")
    kept, dropped = resolve_overlaps([a, b], text)
    assert [(text[d.start : d.end], d.category) for d in kept] == [
        ("3 place Saint Pierre", "ADDRESS"),
        ("Centre hospitalier Val-Fleuri", "SITE"),
    ]
    assert kept[0].method == "pattern:address:remainder"
    assert dropped == (a,)


@pytest.mark.req("FR-70")
def test_remainder_is_trimmed_of_punctuation_at_both_ends() -> None:
    text = "Jean Martin, Centre hospitalier Val-Fleuri"
    site = text.index("Centre")
    a = Detection(0, site + len("Centre"), "PERSON", "presidio")
    b = Detection(site, len(text), "SITE", "denylist", "{SITE_03}")
    kept, dropped = resolve_overlaps([a, b], text)
    assert [(text[d.start : d.end], d.category) for d in kept] == [
        ("Jean Martin", "PERSON"),
        ("Centre hospitalier Val-Fleuri", "SITE"),
    ]
    assert dropped == (a,)


@pytest.mark.req("FR-70")
def test_remainder_without_letter_or_digit_is_dropped() -> None:
    text = "Martin, Centre hospitalier Val-Fleuri"
    site = text.index("Centre")
    a = Detection(len("Martin"), site + len("Centre"), "ADDRESS", "pattern:address")
    b = Detection(site, len(text), "SITE", "denylist", "{SITE_03}")
    kept, dropped = resolve_overlaps([a, b], text)
    assert kept == (b,)
    assert dropped == (a,)


@pytest.mark.req("FR-70")
def test_contained_detection_leaves_no_remainder() -> None:
    text = "e.strasser@velmorance.example"
    a = Detection(0, len(text), "EMAIL", "pattern:email")
    b = Detection(11, 21, "SPONSOR", "denylist", "{SPONSOR}")
    kept, _ = resolve_overlaps([a, b], text)
    assert kept == (a,)


@pytest.mark.req("FR-68")
def test_possible_rpps_is_a_signal() -> None:
    key = next(str(k) for k in range(10) if luhn_is_valid(f"1000345678{k}"))
    text = f"praticien 1000345678{key}"
    result = Detector(DENYLIST, ALLOWLIST).detect(text)
    assert result.detections == ()
    assert [d.method for d in result.signals] == ["pattern:rpps-possible"]


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-05")
def test_accepted_values_are_found_everywhere_but_not_inside_the_allowlist() -> None:
    allowlist = parse_allowlist("Université de Toulouse\n".encode(), "STUDY-99/allowlist.txt")
    text = "Née à Toulouse, vit à TOULOUSE, diplômée de l'université de Toulouse."
    detector = Detector(DENYLIST, allowlist, accepted=[("Toulouse", "LOCATION")])
    result = detector.detect(text)
    assert [(text[d.start : d.end], d.method) for d in result.detections] == [
        ("Toulouse", "review:accepted"),
        ("TOULOUSE", "review:accepted"),
    ]
    assert [text[d.start : d.end] for d in result.excluded_by_allowlist] == ["Toulouse"]


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-20")
def test_a_value_detected_under_two_categories_is_one_row_with_one_code() -> None:
    # "Florac" flagged once as a place and once as a surname: one value, one code
    # (FR-20), so one row of the review file; accepting it replaces both.
    text = "Née à Florac. Le Dr Florac la suit."
    ner = _OneSpanNer((6, 12, "LOCATION"), (20, 26, "PERSON"))
    book = CodeBook(DENYLIST, record=True)
    replace_text(text, Detector(DENYLIST, ALLOWLIST, ner=ner).detect(text).detections, book)
    assert {o.code for o in book.occurrences} == {"{LOCATION_0001}"}
    accepted = Detector(DENYLIST, ALLOWLIST, ner=ner, accepted=[("Florac", "LOCATION")])
    seeded = CodeBook(DENYLIST)
    seeded.seed("Florac", "LOCATION", "{LOCATION_0001}")
    replaced = replace_text(text, accepted.detect(text).detections, seeded)
    assert replaced == "Née à {LOCATION_0001}. Le Dr {LOCATION_0001} la suit."


class _OneSpanNer:
    """Stands in for Presidio: returns the given spans only."""

    model_version = "fake"

    def __init__(self, *spans: tuple[int, int, str]) -> None:
        self.spans = spans

    def for_language(self, language: str) -> "Self":
        return self

    def detect(self, text: str) -> list[Detection]:
        return [Detection(s, e, c, f"presidio:{c}") for s, e, c in self.spans]


@pytest.mark.req("FR-40")
def test_rejecting_a_name_leaves_the_names_inside_it_and_replaces_known_formats() -> None:
    text = "Chapelle Sainte-Marie 12 mars 2026, puis Sainte-Marie"
    end = text.index(",")
    town = Detection(9, 21, "LOCATION", "list:french-town")
    date = Detection(22, end, "DATE", "pattern:date-words-fr")
    outside = Detection(len(text) - 12, len(text), "LOCATION", "list:french-town")
    whole = Detection(0, end, "PERSON", "presidio:PERSON")
    detector = Detector(DENYLIST, ALLOWLIST, rejected=[("PERSON", normalise_term(text[:end]))])
    assert detector.reviewed(text, [whole, town, date, outside]) == [date, outside]
