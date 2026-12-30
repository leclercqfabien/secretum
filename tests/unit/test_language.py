# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Language of a document and of a line (FR-04, FR-08)."""

import pytest

from secretum.check import file_language
from secretum.detect.language import ENGLISH, FRENCH, document_language, line_language
from secretum.io.formats import identify
from tests.support.new_study import CASES

IN_ENGLISH = "The investigator will report all of the events that are serious to the sponsor."
IN_FRENCH = "Le médecin déclare au promoteur les événements qui sont graves dans les délais."


@pytest.mark.req("FR-04")
@pytest.mark.parametrize(
    ("texts", "language"),
    [
        ([IN_ENGLISH], ENGLISH),
        ([IN_FRENCH], FRENCH),
        ([IN_ENGLISH, IN_ENGLISH, IN_FRENCH], ENGLISH),
        ([IN_FRENCH, "Case report form", IN_FRENCH, IN_ENGLISH], FRENCH),
        ([IN_ENGLISH.upper()], ENGLISH),
        ([], FRENCH),
        (["12/01/2027", "Velmorance"], FRENCH),
        (["the le"], FRENCH),  # as many of each
    ],
)
def test_the_main_language_comes_from_the_small_words(texts: list[str], language: str) -> None:
    assert document_language(texts) == language


@pytest.mark.req("FR-04")
def test_a_line_keeps_the_language_of_the_document_unless_it_is_clearly_in_the_other() -> None:
    assert line_language(IN_FRENCH, ENGLISH) == FRENCH
    assert line_language(IN_ENGLISH, FRENCH) == ENGLISH
    assert line_language(IN_ENGLISH, ENGLISH) == ENGLISH
    # Too few words to tell, or a mixture: the language of the document.
    assert line_language("Le Dr Martin et la patiente", ENGLISH) == ENGLISH
    assert line_language("The end of the day", FRENCH) == FRENCH
    assert line_language("of the and for: le la les des", FRENCH) == FRENCH


@pytest.mark.req("FR-04")
def test_language_of_the_test_documents() -> None:
    found = {case.study: file_language(case.source.read_bytes(), identify(case.source))
             for case in CASES}  # fmt: skip
    assert found == {"calanque": ENGLISH, "ortolan": ENGLISH, "study99": FRENCH}
