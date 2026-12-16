# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Word and Excel files with Presidio and the French spaCy model, offline (FR-50, FR-53, SR-08)."""

import io
import zipfile

import pytest

from secretum import netguard
from secretum.detect.normalise import normalise
from secretum.detect.pipeline import Detector
from secretum.detect.presidio import PresidioNer
from secretum.neutralise import neutralise_docx, neutralise_xlsx
from secretum.replace.mapping import CodeBook
from tests.integration.test_presidio import ALLOWLIST, DENYLIST
from tests.support.study99 import FIXTURE_ROOT, load_all

TRAPS = "word-fragmentation-traps.docx"
SITE_LIST = "site-list.xlsx"


@pytest.fixture(scope="module")
def detector() -> Detector:
    return Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN", ner=PresidioNer())


@pytest.mark.req("FR-50")
@pytest.mark.req("SR-08")
def test_document_properties_people_are_replaced_offline(detector: Detector) -> None:
    before = netguard.violation_count()
    data = (FIXTURE_ROOT / "source" / TRAPS).read_bytes()
    result = neutralise_docx(data, detector, CodeBook(DENYLIST))
    with zipfile.ZipFile(io.BytesIO(result.data)) as archive:
        core = archive.read("docProps/core.xml").decode()
    people = [
        e for e in load_all()[TRAPS].entities if e.part == "properties" and e.category == "PERSON"
    ]
    assert people
    for entity in people:
        assert normalise(entity.value).text not in normalise(core).text
    assert "{PERSON_" in core
    assert netguard.violation_count() == before


@pytest.mark.req("FR-53")
@pytest.mark.req("SR-08")
def test_workbook_people_are_replaced_offline(detector: Detector) -> None:
    before = netguard.violation_count()
    data = (FIXTURE_ROOT / "source" / SITE_LIST).read_bytes()
    result = neutralise_xlsx(data, detector, CodeBook(DENYLIST))
    with zipfile.ZipFile(io.BytesIO(result.data)) as archive:
        parts = {
            "hidden-sheet": archive.read("xl/worksheets/sheet2.xml").decode(),
            "properties": archive.read("docProps/core.xml").decode(),
            "comments": archive.read("xl/comments/comment1.xml").decode(),
            "comment-author": archive.read("xl/comments/comment1.xml").decode(),
        }
    people = [e for e in load_all()[SITE_LIST].entities if e.category == "PERSON"]
    assert {e.part for e in people} == set(parts)
    for entity in people:
        assert normalise(entity.value).text not in normalise(parts[entity.part]).text
    assert netguard.violation_count() == before
