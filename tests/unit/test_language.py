# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Language of a document and of a line (FR-04, FR-08)."""

import pytest

from secretum.check import file_language
from secretum.detect.language import ENGLISH, FRENCH, document_language, line_language
from secretum.io.formats import FileFormat, identify
from tests.support.new_study import CASES
from tests.unit.test_word import W_NS, package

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
    assert found == {
        "calanque": ENGLISH,
        "ortolan": ENGLISH,
        "study99": FRENCH,
        "marjolaine": ENGLISH,
    }


@pytest.mark.req("FR-04")
def test_the_names_of_word_styles_do_not_count() -> None:
    """A short French form made from an English template ("No List", "No Spacing")."""
    names = ("No List", "No Spacing", "Body Text First Indent", "List", "Table of Figures")
    styles = "".join(
        f'<w:style w:type="paragraph" w:styleId="S{n}"><w:name w:val="{name}"/></w:style>'
        for n, name in enumerate(names)
    )
    types = (
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.styles+xml"/>'
    )
    data = package(
        "<w:p><w:r><w:t>Nom : Martin Dupont</w:t></w:r></w:p>",
        extra_types=types,
        members={"word/styles.xml": f'<w:styles xmlns:w="{W_NS}">{styles}</w:styles>'.encode()},
    )
    assert document_language(names) == ENGLISH
    assert file_language(data, FileFormat.DOCX) == FRENCH
