# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""False names and places of the language model (FR-74, anomalies #46 and #59)."""

import io
import zipfile
from typing import Self

import pytest

from secretum.detect.common_words import is_common_word
from secretum.detect.labels import DocumentText
from secretum.detect.lists import combine, parse_denylist
from secretum.detect.matching import Detection
from secretum.detect.pipeline import Detector
from secretum.io.docx import WordPackage
from secretum.neutralise import neutralise_docx
from secretum.replace.mapping import CodeBook
from tests.unit.test_word import W_NS, document_xml, package

DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist(b"Champ ; SITE ; {SITE_01}\n", "STUDY-99/denylist.txt")], []
)
EMPTY_DENYLIST, _, _ = combine([], [])
STYLES_TYPE = (
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.styles+xml"/>'
)


class EverythingIsAName:
    """A model that takes every whole text for a person."""

    model_version = "fake"

    def for_language(self, language: str) -> "Self":
        return self

    def detect(self, text: str) -> list[Detection]:
        return [Detection(0, len(text), "PERSON", "presidio:PERSON")]


def _common(text: str, span: str) -> bool:
    start = text.rindex(span)
    return is_common_word(text, start, start + len(span))


@pytest.mark.req("FR-74")
@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("Centres", "Centres"),
        ("CRITÈRE principal", "CRITÈRE"),
        ("Signatures :", "Signatures"),
        ("Président du comité", "Président"),
        ("Visite S12 et S24", "S24"),
        ("essai de phase I", "I"),
        ("essai de phases IIb", "IIb"),
        ("Rédigé pour Dr", "Dr"),
        ("Rédigé pour M. le Dr", "M. le Dr"),
        ("Visite V100", "V100"),
        ("Annex B", "Annex B"),
        ("Table 3.1 Schedule", "Table 3.1"),
        ("Background and rationale", "Background"),
        ("Item", "Item"),
        ("Phase III", "Phase III"),
        ("Urologist", "Urologist"),
        ("Lead statistician", "Lead statistician"),
        ("Infirmière de recherche", "Infirmière"),
    ],
)
def test_common_words_are_set_aside(text: str, span: str) -> None:
    assert _common(text, span)


@pytest.mark.req("FR-74")
@pytest.mark.parametrize(
    ("text", "span"),
    [
        ("M. Champ", "Champ"),  # a surname after a title
        ("vu par Mme Centre", "Centre"),
        ("M. le Pr Montant", "Montant"),
        ("M. Champ", "M. Champ"),
        ("vu par Mme Le", "Mme Le"),  # "Le" and "La" are surnames too
        ("vu par M. Le", "M. Le"),
        ("vu par Dr La", "Dr La"),
        ("vu par Mme Le", "Le"),
        ("patient S001", "S001"),  # the usual shape of a subject number
        ("Centre Val-Fleuri", "Centre Val-Fleuri"),  # not the whole span
        ("Jean Champ", "Jean Champ"),
        ("patient I", "I"),  # no "phase" before it
        ("S1234", "S1234"),
        ("Drancy", "Drancy"),
        ("vu par Dr Nurse", "Nurse"),  # after a title
        ("Clinical", "Clinical"),  # no trade in it
    ],
)
def test_other_proposals_are_kept(text: str, span: str) -> None:
    assert not _common(text, span)


@pytest.mark.req("FR-74")
@pytest.mark.req("FR-03")
def test_only_the_model_is_filtered() -> None:
    ner = EverythingIsAName()
    assert not Detector(EMPTY_DENYLIST, ALLOWLIST, ner=ner).detect("Champ").detections
    (found,) = Detector(DENYLIST, ALLOWLIST, ner=ner).detect("Champ").detections
    assert found.from_denylist
    (found,) = (
        Detector(EMPTY_DENYLIST, ALLOWLIST, ner=ner, added=[("Champ", "PERSON")])
        .detect("Champ")
        .detections
    )
    assert found.method == "review:added"


def _style(name: str, style_id: str, *, custom: str = "", link: str = "", alias: str = "") -> str:
    return (
        f'<w:style w:type="paragraph"{custom} w:styleId="{style_id}"><w:name w:val="{name}"/>'
        + (f'<w:aliases w:val="{alias}"/>' if alias else "")
        + (f'<w:link w:val="{link}"/>' if link else "")
        + "</w:style>"
    )


CUSTOM = ' w:customStyle="1"'


@pytest.mark.req("FR-74")
@pytest.mark.req("FR-50")
def test_names_of_word_styles_are_kept_and_names_given_by_users_are_read() -> None:
    kept = [
        _style("Quote", "Quote"),
        _style("Strong", "Strong", custom=' w:customStyle="0"'),
        _style("Quote Char", "QuoteChar", custom=CUSTOM, link="Quote"),
        _style("Titre 1 Car", "Titre1Car", custom=CUSTOM, link="Quote"),
    ]
    read = [
        _style("Jeanne Brévannes", "A", custom=CUSTOM),
        _style("Brévannes Char", "B", custom=CUSTOM),  # not linked to a built-in style
        _style("Brévannes Car", "C", custom=CUSTOM, link="A"),  # linked to a custom style
        _style("Titre Car,Brévannes Car", "D", custom=CUSTOM, link="Quote"),
        _style("heading 1", "E", alias="Style Brévannes"),
        _style("Jeanne Morvan", "F"),  # not marked as custom, but not a name of Word
        _style("Morvan Char", "G", custom=CUSTOM, link="F"),
    ]
    styles = f'<w:styles xmlns:w="{W_NS}">{"".join(kept + read)}</w:styles>'
    data = package("<w:p/>", extra_types=STYLES_TYPE, members={"word/styles.xml": styles.encode()})
    units = [u for u in WordPackage(data).units() if u.part == "styles"]
    assert [u.text for u in units if not u.names] == [
        "Quote",
        "Strong",
        "Quote Char",
        "Titre 1 Car",
        "heading 1",
    ]
    detector = Detector(EMPTY_DENYLIST, ALLOWLIST, ner=EverythingIsAName())
    result = neutralise_docx(data, detector, CodeBook(EMPTY_DENYLIST))
    written = document_xml(zipfile.ZipFile(io.BytesIO(result.data)), "word/styles.xml")
    assert "Brévannes" not in written and "Morvan" not in written
    assert 'w:val="Strong"' in written and 'w:val="Quote Char"' in written


class FirstWordsAreAName(EverythingIsAName):
    """A model that takes the start of a heading for a person."""

    def __init__(self, end: str) -> None:
        self.end = end

    def detect(self, text: str) -> list[Detection]:
        stop = text.find(self.end)
        found = Detection(0, stop + len(self.end), "PERSON", "presidio:PERSON")
        return [found] if stop >= 0 else []


@pytest.mark.req("FR-74")
@pytest.mark.parametrize(
    ("heading", "end", "left"),
    [
        ("Annex E. Committees", "Committees", None),
        ("Annex I. Participant information", "Participant", None),
        ("Annexe B – Exemple de fiche", "Exemple", None),
        ("6.7 Concomitant treatments", "Concomitant", None),
        ("Annex G. Anticipated effects", "Anticipated", None),
        ("Annex B. Jane Roe", "Roe", "Jane Roe"),
        ("Annex B. Anticipated Roe", "Roe", "Anticipated Roe"),
        ("Anticipated effects", "Anticipated", "Anticipated"),  # no label before it
    ],
)
def test_the_title_of_a_numbered_heading_is_not_a_name(
    heading: str, end: str, left: str | None
) -> None:
    """Trial of 30/12/2026. "anticipated" is also written in lower case in the document."""
    detector = Detector(EMPTY_DENYLIST, ALLOWLIST, ner=FirstWordsAreAName(end)).for_document(
        [DocumentText(heading), DocumentText("the list of anticipated effects")]
    )
    found = [heading[d.start : d.end] for d in detector.detect(heading).detections]
    assert found == ([] if left is None else [left])
