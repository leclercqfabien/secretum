# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Property-based tests of the deterministic core (VMP section 6.2, control 6).

Hypothesis generates texts and detections, and each test checks an invariant that
must hold for every input, not only for the STUDY-99 examples. The examples are
derandomised (``tests/conftest.py``), so that a run can be replayed exactly.
"""

import unicodedata

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from secretum.detect.lists import Denylist, parse_denylist
from secretum.detect.matching import Detection, detect_denylist
from secretum.detect.normalise import normalise, normalise_term
from secretum.replace.codes import is_valid_code
from secretum.replace.engine import replace_text
from secretum.replace.mapping import CodeBook, clean_value
from secretum.restore import restore_text

EMPTY = Denylist(entries=())
CATEGORIES = ("SPONSOR", "SITE", "INVESTIGATOR", "PERSON", "PATIENT", "DATE", "EMAIL")

# Letters, digits, punctuation and spaces of any script, without braces: a source
# that holds code-like strings is refused before replacement (FR-25).
TEXT = st.text(
    st.characters(categories=("L", "N", "P", "Zs", "Cc"), exclude_characters="{}"),
    max_size=120,
)


@st.composite
def text_and_detections(draw: st.DrawFn) -> tuple[str, list[Detection]]:
    text = draw(TEXT)
    bounds = sorted(draw(st.sets(st.integers(0, len(text)), max_size=12)))
    detections = []
    for start, end in zip(bounds[::2], bounds[1::2], strict=False):
        if start < end and normalise_term(text[start:end]):
            detections.append(Detection(start, end, draw(st.sampled_from(CATEGORIES)), "test"))
    return text, detections


def _first_spellings(text: str, detections: list[Detection]) -> str:
    """The source text in which each value is written as the mapping table stores it:
    the first spelling met, cleaned by :func:`clean_value` (FR-23)."""
    first: dict[str, str] = {}
    pieces = []
    position = 0
    for detection in detections:
        value = text[detection.start : detection.end]
        pieces.append(text[position : detection.start])
        pieces.append(first.setdefault(normalise_term(value), clean_value(value)))
        position = detection.end
    pieces.append(text[position:])
    return "".join(pieces)


@pytest.mark.req("FR-23")
@given(text_and_detections())
def test_restore_of_a_neutralised_text_gives_back_the_source(
    case: tuple[str, list[Detection]],
) -> None:
    text, detections = case
    book = CodeBook(EMPTY)
    neutralised = replace_text(text, detections, book)
    mapping = book.table("R0001", "STUDY-99").codes

    result = restore_text(neutralised, mapping, set(mapping))

    assert result.text == _first_spellings(text, detections)
    assert sum(result.restored.values()) == len(detections)
    assert not [a for a in result.anomalies if a.kind == "missing"]


@pytest.mark.req("FR-20")
@given(st.lists(st.tuples(TEXT, st.sampled_from(CATEGORIES)), max_size=30))
def test_one_value_one_code_and_codes_are_well_formed(values: list[tuple[str, str]]) -> None:
    book = CodeBook(EMPTY)
    seen: dict[str, str] = {}
    for value, category in values:
        key = normalise_term(value)
        if not key:
            continue
        code = book.code_for(value, category)
        assert is_valid_code(code)
        assert book.code_for(value, category) == code
        if key in seen:
            assert seen[key] == code
        else:
            assert code not in seen.values()
            seen[key] = code


@pytest.mark.req("FR-49")
@given(text_and_detections())
def test_replacement_is_deterministic(case: tuple[str, list[Detection]]) -> None:
    text, detections = case
    first = replace_text(text, detections, CodeBook(EMPTY))
    second = replace_text(text, list(reversed(detections)), CodeBook(EMPTY))
    assert first == second


@pytest.mark.req("FR-06")
@given(st.text(max_size=200))
def test_normalised_positions_map_back_into_the_source(text: str) -> None:
    normalised = normalise(text)
    assert len(normalised.origin) == len(normalised.text)
    assert list(normalised.origin) == sorted(normalised.origin)
    assert all(0 <= index < len(text) for index in normalised.origin)


@pytest.mark.req("FR-06")
@pytest.mark.xfail(strict=True, reason="anomaly #8: a folded character can leave two spaces")
@given(st.text(max_size=200))
@example("0 \u00b80")
def test_normalise_term_is_idempotent(text: str) -> None:
    assert normalise_term(normalise_term(text)) == normalise_term(text)


LETTERS = "abcdefghijklmnopqrstuvwxyzéèêëàâîïôûùüç"
WORD = st.text(st.sampled_from(LETTERS), min_size=3, max_size=10)
SPACES = st.sampled_from([" ", " ", " ", "\n", "  ", "\t"])


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


@st.composite
def term_in_context(draw: st.DrawFn) -> tuple[str, str, int, int]:
    words = draw(st.lists(WORD, min_size=1, max_size=3))
    term = " ".join(words)
    written = ""
    for index, word in enumerate(words):
        if index:
            written += draw(SPACES)
        word = "".join(c.upper() if draw(st.booleans()) else c for c in word)
        written += _strip_accents(word) if draw(st.booleans()) else word
    # Context words are digits, so that they never repeat the term.
    before = draw(st.lists(st.from_regex(r"[0-9]{1,4}", fullmatch=True), max_size=4))
    after = draw(st.lists(st.from_regex(r"[0-9]{1,4}", fullmatch=True), max_size=4))
    opening = draw(st.sampled_from(["", "(", "« ", "'", "’", '"']))
    closing = draw(st.sampled_from(["", ")", " »", ".", ",", ";", "’s"]))
    prefix = " ".join(before) + (" " if before else "") + opening
    text = prefix + written + closing + (" " if after else "") + " ".join(after)
    return term, text, len(prefix), len(prefix) + len(written)


@pytest.mark.req("FR-06")
@given(term_in_context())
def test_denylist_term_is_found_whatever_its_spelling(case: tuple[str, str, int, int]) -> None:
    term, text, start, end = case
    denylist = parse_denylist(f"{term} ; SPONSOR ; {{SPONSOR}}\n".encode(), "test")
    spans = {(d.start, d.end) for d in detect_denylist(text, denylist)}
    assert (start, end) in spans


DENYLIST_CODES = st.sampled_from(
    [("SPONSOR", "{SPONSOR}"), ("SITE", "{SITE_04}"), ("INVESTIGATOR", "{INVESTIGATOR_07}")]
)


@pytest.mark.req("FR-17")
@pytest.mark.req("FR-23")
@given(term_in_context(), DENYLIST_CODES)
def test_any_spelling_of_a_denylist_term_takes_its_list_code_and_restores_to_the_term(
    case: tuple[str, str, int, int], line: tuple[str, str]
) -> None:
    term, text, start, end = case
    category, code = line
    denylist = parse_denylist(f"{term} ; {category} ; {code}\n".encode(), "test")
    detections = [d for d in detect_denylist(text, denylist) if (d.start, d.end) == (start, end)]
    book = CodeBook(denylist)

    neutralised = replace_text(text, detections, book)
    mapping = book.table("R0001", "STUDY-99").codes

    assert neutralised == text[:start] + code + text[end:]
    assert mapping == {code: term}
    restored = restore_text(neutralised, mapping, set(mapping))
    assert restored.text == text[:start] + term + text[end:]
