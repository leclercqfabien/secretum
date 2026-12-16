# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Tolerant list matching (FR-06), allowlist after detection (FR-05), stable codes (FR-17)."""

import pytest

from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.matching import Detection, apply_allowlist, detect_denylist
from secretum.detect.normalise import normalise
from tests.support.study99 import FIXTURE_ROOT, load_all

LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [
        parse_allowlist((LISTS / "common-allowlist.txt").read_bytes(), "common/allowlist.txt"),
        parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt"),
    ],
)


def found(text: str) -> list[tuple[str, str | None]]:
    return [(text[d.start : d.end], d.code) for d in detect_denylist(text, DENYLIST)]


@pytest.mark.req("FR-06")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Promoteur : VELMORANCE PHARMA.", ("VELMORANCE PHARMA", "{SPONSOR}")),
        ("au Hopital Saint-Aurele", ("Hopital Saint-Aurele", "{SITE_02}")),
        ("Velmorance Pharma", ("Velmorance Pharma", "{SPONSOR}")),
        ("Velmorance Pharma", ("Velmorance Pharma", "{SPONSOR}")),
        ("Velmorance\nPharma", ("Velmorance\nPharma", "{SPONSOR}")),
        ("Velmorance  \t Pharma", ("Velmorance  \t Pharma", "{SPONSOR}")),
        ("Velmo­rance Pharma", ("Velmo­rance Pharma", "{SPONSOR}")),
        ("Hôpital Saint-\nAurèle", ("Hôpital Saint-\nAurèle", "{SITE_02}")),
        ("Hôpital Saint‑Aurèle", ("Hôpital Saint‑Aurèle", "{SITE_02}")),
        ("(Velmorance)", ("Velmorance", "{SPONSOR}")),
        ("« PERSÉE »", ("PERSÉE", "{STUDY_0002}")),
        ("l'étude PERSEE,", ("PERSEE", "{STUDY_0002}")),
        ("“VLM2817”", ("VLM2817", "{PRODUCT_0001}")),
        ("le Pr J.-B. Petit", ("Pr J.-B. Petit", "{INVESTIGATOR_03}")),
        ("CC Val-Fleuri;", ("CC Val-Fleuri", "{SITE_03}")),
    ],
)
def test_tolerant_matching(text: str, expected: tuple[str, str]) -> None:
    assert found(text) == [expected]


@pytest.mark.req("FR-06")
def test_typographic_apostrophe() -> None:
    denylist, _, _ = combine(
        [parse_denylist("Institut d'Aurèle ; SITE ; {SITE_09}\n".encode(), "d")], []
    )
    text = "à l’Institut d’Aurele."
    detections = detect_denylist(text, denylist)
    assert [text[d.start : d.end] for d in detections] == ["Institut d’Aurele"]


@pytest.mark.req("FR-06")
@pytest.mark.parametrize(
    "text",
    [
        "Velmorances",
        "SuperVelmorance",
        "tirvoplatides",
        "VLM-28170",
        "Le docteur Blanchard",
        "un drap blanc",
        "Petit déjeuner",
    ],
)
def test_word_boundaries(text: str) -> None:
    assert found(text) == []


@pytest.mark.req("FR-06")
def test_longest_form_wins() -> None:
    assert found("VLM-2817-202 et VLM-2817") == [
        ("VLM-2817-202", "{STUDY_0001}"),
        ("VLM-2817", "{PRODUCT_0001}"),
    ]
    assert found("Velmorance Pharma SAS") == [("Velmorance Pharma SAS", "{SPONSOR}")]
    assert found("le Dr M. Blanc") == [("Dr M. Blanc", "{INVESTIGATOR_01}")]


@pytest.mark.req("FR-06")
def test_positions_map_back_to_the_original() -> None:
    text = "ß Straße ­ Œuvre, Velmorance"
    normalised = normalise(text)
    assert normalised.text == "ss strasse œuvre, velmorance"
    (detection,) = detect_denylist(text, DENYLIST)
    assert text[detection.start : detection.end] == "Velmorance"


@pytest.mark.req("FR-03")
@pytest.mark.req("FR-06")
@pytest.mark.parametrize("file", ["ae-narrative.txt", "ae-narrative.md"])
def test_every_denylist_occurrence_in_study99_text(file: str) -> None:
    truth = load_all()[file]
    text = truth.source.read_text(encoding="utf-8")
    expected: dict[str, int] = {}
    for entity in truth.entities:
        if entity.method == "denylist":
            assert entity.expected_code is not None
            expected[entity.expected_code] = expected.get(entity.expected_code, 0) + (
                entity.occurrences
            )
    actual: dict[str, int] = {}
    for detection in detect_denylist(text, DENYLIST):
        assert detection.code is not None
        actual[detection.code] = actual.get(detection.code, 0) + 1
    assert actual == expected
    for keep in truth.must_keep:
        assert found(keep.value) == []


@pytest.mark.req("FR-17")
def test_codes_are_set_by_the_denylist_in_every_document() -> None:
    first = dict((value.casefold(), code) for value, code in found("Velmorance et PERSÉE"))
    second = dict(
        (value.casefold(), code)
        for value, code in found("Rapport PERSÉE. Hôpital St-Aurèle. Velmorance.")
    )
    assert first["velmorance"] == second["velmorance"] == "{SPONSOR}"
    assert first["persée"] == second["persée"] == "{STUDY_0002}"


@pytest.mark.req("FR-17")
def test_codes_do_not_depend_on_order_of_appearance() -> None:
    a = found("Clinique des Tilleuls puis ICV Belle-Rive")
    b = found("ICV Belle-Rive puis Clinique des Tilleuls")
    assert sorted(code for _, code in a if code) == sorted(code for _, code in b if code)
    assert dict(a)["ICV Belle-Rive"] == "{SITE_05}"


@pytest.mark.req("FR-05")
def test_allowlist_excludes_pattern_and_presidio_detections() -> None:
    text = "Le signe de Babinski était absent. Le Dr Babinski a signé."
    babinski = [i for i in range(len(text)) if text.startswith("Babinski", i)]
    detections = [
        Detection(babinski[0], babinski[0] + 8, "PERSON", "presidio:PERSON"),
        Detection(babinski[1], babinski[1] + 8, "PERSON", "presidio:PERSON"),
    ]
    result = apply_allowlist(text, detections, ALLOWLIST)
    assert result.excluded == (detections[0],)
    assert result.kept == (detections[1],)
    assert result.conflicts == ()


@pytest.mark.req("FR-05")
def test_denylist_detection_is_kept_inside_an_allowlisted_term() -> None:
    denylist, allowlist, warnings = combine(
        [parse_denylist(b"Rankin ; INVESTIGATOR ; {INVESTIGATOR_11}\n", "d")],
        [ALLOWLIST],
    )
    assert warnings == []
    text = "score de Rankin modifié, Dr Rankin"
    detections = detect_denylist(text, denylist)
    result = apply_allowlist(text, detections, allowlist)
    assert result.kept == tuple(detections)
    assert len(result.conflicts) == 1
    assert result.conflicts[0].start == text.index("Rankin")


@pytest.mark.req("FR-05")
def test_presidio_span_overlapping_an_allowlisted_term_is_cut() -> None:
    # Fictitious text; decision of 16/12/2026 (anomaly #20).
    allowlist = parse_allowlist("Pichot\néchelle de Beck\n".encode(), "S/allowlist.txt")
    text = "Pichot P, et l'échelle de Beck Morel."
    pichot = Detection(0, len("Pichot P"), "PERSON", "presidio:PER")
    beck = text.index("Beck")
    joined = Detection(beck, len(text) - 1, "PERSON", "presidio:PER")
    phone = Detection(beck - 3, beck + 8, "PHONE", "pattern:phone")
    result = apply_allowlist(text, [pichot, joined, phone], allowlist)
    # "Pichot P": the remainder "P" holds no word of two letters, so nothing is kept.
    # "Beck Morel": "Beck" is allowlisted, "Morel" is still replaced.
    assert [(text[d.start : d.end], d.method) for d in result.kept] == [
        ("Morel", "presidio:PER:allowlist-cut"),
        (text[beck - 3 : beck + 8], "pattern:phone"),  # an overlapping pattern span stays whole
    ]
    assert result.excluded == (pichot, joined)


@pytest.mark.req("FR-05")
def test_presidio_span_over_two_allowlisted_terms_keeps_every_name() -> None:
    allowlist = parse_allowlist(b"Beck\nBabinski\n", "S/allowlist.txt")
    text = "Morel Beck Durand Babinski Lenoir"
    span = Detection(0, len(text), "PERSON", "presidio:PER")
    result = apply_allowlist(text, [span], allowlist)
    assert [text[d.start : d.end] for d in result.kept] == ["Morel", "Durand", "Lenoir"]
