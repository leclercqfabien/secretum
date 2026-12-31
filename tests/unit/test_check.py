# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independent check (FR-41, FR-45)."""

import ast
import io
import re
import zipfile
from pathlib import Path
from typing import Self

import pytest

from secretum import check as check_module
from secretum.check import RunValue, check_file, fold, render_check
from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.matching import Detection
from secretum.detect.pipeline import DetectionResult, Detector
from secretum.io.document import document_texts
from secretum.io.formats import FileFormat, identify
from secretum.neutralise import (
    neutralise_csv,
    neutralise_docx,
    neutralise_name,
    neutralise_text,
    neutralise_xlsx,
)
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT

SOURCE = FIXTURE_ROOT / "source"
LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
)
FILES = sorted(p.name for p in SOURCE.iterdir() if p.is_file())
NEUTRALISE = {
    FileFormat.TEXT: neutralise_text,
    FileFormat.MARKDOWN: neutralise_text,
    FileFormat.CSV: neutralise_csv,
    FileFormat.DOCX: neutralise_docx,
    FileFormat.XLSX: neutralise_xlsx,
}


def detector() -> Detector:
    return Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")


def check_bytes(data: bytes, name: str, file_format: FileFormat) -> check_module.CheckResult:
    return check_file(data, name, file_format, DENYLIST, detector())


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
@pytest.mark.parametrize("file", FILES)
def test_sources_fail_and_neutralised_files_pass(file: str) -> None:
    path = SOURCE / file
    file_format = identify(path)
    source = check_bytes(path.read_bytes(), file, file_format)
    assert not source.passed and source.denylist_hits
    book = CodeBook(DENYLIST)
    data = path.read_bytes()
    reader = detector().for_document(document_texts(data, file_format))  # as in a run
    out = NEUTRALISE[file_format](data, reader, book)
    result = check_bytes(out.data, neutralise_name(file, reader, book), file_format)
    assert result.passed, render_check(result)
    assert result.residual_codes > 0


@pytest.mark.req("FR-41")
@pytest.mark.parametrize(
    "text",
    [
        "VELMORANCE PHARMA",
        "Velmorance Pharma",
        "Velmo­rance Pharma",
        "tirvo-\nplatide",
        "l’étude PERSEE",
        "tirvo​platide",
    ],
)
def test_denylist_search_folds_spellings(text: str) -> None:
    result = check_bytes(text.encode(), "note.txt", FileFormat.TEXT)
    assert result.denylist_hits


@pytest.mark.req("FR-41")
def test_denylist_search_respects_word_boundaries() -> None:
    assert check_bytes(b"un fond blanc, un petit nombre", "n.txt", FileFormat.TEXT).passed


def _package(members: dict[str, str | bytes]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return output.getvalue()


@pytest.mark.req("FR-41")
@pytest.mark.parametrize(
    ("name", "content"),
    [
        (
            "word/document.xml",
            "<w:p><w:r><w:t>Vel</w:t></w:r><w:r><w:t>morance Pharma</w:t></w:r></w:p>",
        ),
        ("word/document.xml", '<wp:docPr descr="Logo Velmorance Pharma"/>'),
        ("word/document.xml", "<w:t>H&#244;pital Saint-Aur&#232;le</w:t>"),
        ("customXml/item1.xml", "<x>PERSÉE</x>"),
        (
            "word/_rels/document.xml.rels",
            '<Relationship Target="mailto:x@velmorance-pharma.example"/>',
        ),
        ("word/media/image1.png", b"\x89PNG....Velmorance Pharma...."),
        (
            "word/_rels/document.xml.rels",
            '<Relationship Target="file:///H%C3%B4pital%20Saint-Aur%C3%A8le/a.docx"/>',
        ),
        ("customXml/item1.xml", "<x>Velmorance%20Pharma</x>"),
    ],
)
def test_denylist_search_covers_raw_parts(name: str, content: str | bytes) -> None:
    data = _package({"[Content_Types].xml": "<Types/>", name: content})
    strings = list(check_module._strings(data, FileFormat.DOCX))
    hits = check_module._denylist_hits(strings, "file.docx", DENYLIST)
    assert hits and hits[0].where == name
    assert "Velmorance" not in render_check(check_module.CheckResult(tuple(hits), (), 0, {}))


@pytest.mark.req("FR-41")
def test_denylist_search_covers_the_file_name() -> None:
    result = check_bytes(b"rien", "VLM-2817-202_notes.txt", FileFormat.TEXT)
    assert {f.where for f in result.denylist_hits} == {"file name"}


@pytest.mark.req("FR-45")
def test_features_are_reported() -> None:
    data = (SOURCE / "site-list.xlsx").read_bytes()
    features = check_bytes(data, "x.xlsx", FileFormat.XLSX).features
    assert features["hidden sheets"] == 1 and features["hidden columns"] == 1
    assert features["comments"] == 2 and features["author property"] == 1
    traps = check_bytes(
        (SOURCE / "word-fragmentation-traps.docx").read_bytes(), "t.docx", FileFormat.DOCX
    )
    assert traps.features["tracked changes"] == 3 and traps.features["company property"] == 1


@pytest.mark.req("FR-45")
def test_detections_fail_the_check_and_codes_are_ignored() -> None:
    result = check_bytes(b"Ecrire a dpo@exemple.fr le 12/03/2026.", "n.txt", FileFormat.TEXT)
    assert {f.category for f in result.detections} == {"EMAIL", "DATE"}
    assert check_bytes(b"Ecrire a {EMAIL_0001} le {DATE_0001}.", "n.txt", FileFormat.TEXT).passed


@pytest.mark.req("FR-41")
def test_check_is_written_independently_of_replacement_and_matching() -> None:
    tree = ast.parse((Path(check_module.__file__).parent / "denylist.py").read_text())
    imported = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    forbidden = ("secretum.replace", "secretum.detect")
    assert not any(module.startswith(forbidden) for module in imported)
    assert fold("Hôpital  SAINT‑Aurèle") == "hopital saint-aurele"


@pytest.mark.req("FR-54")
def test_csv_unquoted_field_with_another_delimiter_is_replaced() -> None:
    data = b"site,note\n01,Velmorance Pharma; suivi\n"
    out = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    assert out.data == b"site,note\n01,{SPONSOR}; suivi\n"


@pytest.mark.req("FR-68")
@pytest.mark.req("FR-45")
def test_possible_rpps_is_reported_without_failing() -> None:
    from secretum.detect.patterns import luhn_is_valid

    number = next(f"1000345678{k}" for k in range(10) if luhn_is_valid(f"1000345678{k}"))
    result = check_bytes(f"praticien {number}\n".encode(), "x.txt", FileFormat.TEXT)
    assert result.passed
    assert result.features["possible RPPS numbers, not replaced"] == 1
    assert number not in render_check(result)


@pytest.mark.req("FR-41")
def test_detection_next_to_a_code_is_kept_when_data_remains() -> None:
    text = "Vu par Jean {INVESTIGATOR_01} et Dr {INVESTIGATOR_02}."
    codes = check_module._code_spans(text)
    jean = text.index("Jean")
    first = text.index("}") + 1
    assert not check_module._only_codes(text, jean, first, codes)  # "Jean" is data
    dr = text.index("Dr")
    assert check_module._only_codes(text, dr, len(text) - 1, codes)  # a title only
    assert not check_module._only_codes(text, 0, 6, codes)  # touches no code
    titled = "Pr {INVESTIGATOR_03}"
    assert check_module._only_codes(titled, 0, 2, check_module._code_spans(titled))


class _FirstWordDetector:
    """Reports the first word of each text as a person: a NER false positive."""

    def for_document(self, texts: object) -> Self:
        return self

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        end = next((i for i, char in enumerate(text) if char.isspace()), -1)
        found = (Detection(0, end, "PERSON", "presidio:PERSON"),) if end > 0 else ()
        return DetectionResult(found, (), (), ())


@pytest.mark.req("FR-41")
@pytest.mark.parametrize(
    ("text", "passed"),
    [
        ("Pr {INVESTIGATOR_03} a signé.", True),
        ("Dr. {INVESTIGATOR_03} a signé.", True),
        ("Prof. {INVESTIGATOR_03} a signé.", True),
        ("Mademoiselle {INVESTIGATOR_03} a signé.", True),
        ("Pr\u202f{INVESTIGATOR_03} a signé.", True),
        ("Pr\n{INVESTIGATOR_03} a signé.", False),  # a title ending another block
        ("Jean {INVESTIGATOR_03} a signé.", False),
        ("Pr Martin a signé.", False),
    ],
)
def test_lone_title_before_a_code_does_not_fail_the_check(text: str, passed: bool) -> None:
    # Decision of 16/12/2026: a title alone, then a code, is not data.
    result = check_file(
        text.encode(),
        "x.txt",
        FileFormat.TEXT,
        DENYLIST,
        _FirstWordDetector(),  # type: ignore[arg-type]
    )
    assert result.passed is passed, render_check(result)


@pytest.mark.req("FR-41")
def test_denylist_term_at_the_end_of_a_block_is_found() -> None:
    content = (
        "<w:p><w:r><w:t>Vel</w:t></w:r><w:r><w:t>morance Pharma</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Dr Martin</w:t></w:r></w:p>"
    )
    data = _package({"[Content_Types].xml": "<Types/>", "word/document.xml": content})
    strings = list(check_module._strings(data, FileFormat.DOCX))
    hits = check_module._denylist_hits(strings, "file.docx", DENYLIST)
    assert [h.category for h in hits] == ["SPONSOR"]


@pytest.mark.req("FR-45")
def test_hidden_features_follow_values_and_prefixes() -> None:
    patterns = check_module._FEATURE_PATTERNS
    assert not patterns["hidden text"].search(b'<w:vanish w:val="0"/>')
    assert not patterns["hidden text"].search(b'<w:vanish w:val="false"/>')
    assert patterns["hidden text"].search(b"<w:vanish/>")
    assert patterns["hidden sheets"].search(b'<x:sheet name="a" state="hidden"/>')
    # Attribute values in single quotes, as some tools write them.
    assert patterns["hidden sheets"].search(b"<sheet name='a' state='veryHidden'/>")
    assert patterns["hidden rows"].search(b"<row r='2' hidden='1'>")
    assert patterns["hidden columns"].search(b"<col min='1' hidden='true'/>")
    assert not patterns["hidden text"].search(b"<w:vanish w:val='off'/>")
    assert not patterns["hidden rows"].search(b"<row r='2' hidden=\"1'>")


class _SpanDetector:
    """Reports *span* as a person wherever it appears: a NER detection."""

    def for_document(self, texts: object) -> Self:
        return self

    def __init__(self, span: str) -> None:
        self.span = span

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        start = text.find(self.span)
        found = (
            ()
            if start < 0
            else (Detection(start, start + len(self.span), "PERSON", "presidio:PERSON"),)
        )
        return DetectionResult(found, (), (), ())


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
@pytest.mark.parametrize(
    ("text", "span", "accepted", "passed"),
    [
        # Before the review (no accepted values given): every detection blocks.
        ("Opening of centres {DATE_0009}", "Opening", None, False),
        # After the review: a detection in a part that holds a code is reported only.
        ("Opening of centres {DATE_0009}", "Opening", [], True),
        ("Opening of centres {DATE_0009}", "Opening", ["Martin"], True),
        ("verified by {TERM_0001} CRAs", "TERM_0001} CRAs", ["Martin"], True),
        # ...unless it holds an accepted value as a whole word: it should be a code.
        ("Martin au centre {SITE_01}", "Martin", ["MARTIN"], False),
        ("Dr Martin au centre {SITE_01}", "Dr Martin", ["Martin"], False),
        ("vu par {SITE_01} Martin", "SITE_01} Martin", ["Martin"], False),
        ("Martine au centre {SITE_01}", "Martine", ["Martin"], True),
        # A part without a code is checked as before.
        ("Opening of centres in May", "Opening", [], False),
    ],
)
def test_after_review_detections_next_to_codes_do_not_block(
    text: str, span: str, accepted: list[str] | None, passed: bool
) -> None:
    # Decision of 17/12/2026 (anomaly #45, option B; risk R-06).
    result = check_file(
        text.encode(),
        "x.txt",
        FileFormat.TEXT,
        DENYLIST,
        _SpanDetector(span),  # type: ignore[arg-type]
        accepted,
    )
    assert result.passed is passed, render_check(result)
    reported = passed and accepted is not None and "{" in text
    assert len(result.near_codes) == (1 if reported else 0)
    if reported:
        (finding,) = result.near_codes
        assert (finding.where, finding.category) == ("text, line 1", "PERSON")
        rendered = render_check(result)
        assert "next to codes, not accepted in the review (not blocking)" in rendered
        assert "PERSON (presidio:PERSON) in text, line 1" in rendered
        assert span not in rendered, "the report never shows the text"


@pytest.mark.req("FR-41")
def test_denylist_terms_still_block_after_review() -> None:
    result = check_file(
        b"Velmorance Pharma {SITE_01}",
        "x.txt",
        FileFormat.TEXT,
        DENYLIST,
        _FirstWordDetector(),  # type: ignore[arg-type]
        [],
    )
    assert not result.passed and result.denylist_hits


@pytest.mark.req("FR-41")
def test_detections_next_to_codes_are_listed_part_by_part() -> None:
    # Independent review of PR #51: the report says where to look, never the text.
    data = neutralise_docx(
        (SOURCE / "investigator-agreement.docx").read_bytes(), detector(), CodeBook(DENYLIST)
    ).data
    paragraphs = [text for _, text, _ in check_module._units(data, FileFormat.DOCX)]
    target = next(i for i, text in enumerate(paragraphs) if "{" in text and len(text) > 20)
    span = paragraphs[target][:5]
    result = check_file(
        data,
        "x.docx",
        FileFormat.DOCX,
        DENYLIST,
        _SpanDetector(span),
        [],  # type: ignore[arg-type]
    )
    wheres = [f.where for f in result.near_codes]
    assert wheres and all(", item " in where for where in wheres)
    assert result.passed


class _DateAsPlaceDetector:
    """Reports every ISO date as a place: the NER false positive of anomaly #57."""

    def for_document(self, texts: object) -> Self:
        return self

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        found = tuple(
            Detection(m.start(), m.end(), "LOCATION", "presidio:LOCATION")
            for m in re.finditer(r"\d{4}-\d{2}-\d{2}", text)
        )
        return DetectionResult(found, (), (), ())


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-62")
@pytest.mark.parametrize(
    ("name", "passed"),
    [
        ("ae-narrative.2026-12-18_R0001.txt", True),  # the run ID that Secretum adds
        ("narrative.2026-12-18_R0012.docx", True),
        ("ae-narrative.txt", True),
        ("visit 2026-12-18.txt", False),  # a date written in the name by a person
        ("visit.2026-12-18.txt", False),  # not a run ID: no run number
        ("visit.2026-12-18_R0001 copy.txt", False),  # not at the end of the name
        ("visit 2026-01-05.2026-12-18_R0001.txt", False),  # rest of the name still checked
    ],
)
def test_run_id_of_a_transformed_name_is_not_data(name: str, passed: bool) -> None:
    # Anomaly #57: the model read the date of the run ID as a place on some days.
    result = check_file(
        b"Narrative with codes only: {SPONSOR}.",
        name,
        FileFormat.TEXT,
        DENYLIST,
        _DateAsPlaceDetector(),  # type: ignore[arg-type]
    )
    assert result.passed is passed, render_check(result)


def _check_values(
    text: str, values: list[check_module.RunValue], *, allowlist: bytes = b""
) -> check_module.CheckResult:
    _, allowed, _ = combine([], [parse_allowlist(allowlist, "STUDY-99/allowlist.txt")])
    return check_file(
        text.encode(),
        "note.txt",
        FileFormat.TEXT,
        DENYLIST,
        Detector(DENYLIST, allowed),
        run_values=values,
    )


@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
def test_a_value_of_the_run_left_in_the_text_fails_whatever_its_case() -> None:
    result = _check_values("Liste des centres {STUDY_0001}", [RunValue("Centres", "LOCATION")])
    assert [(h.kind, h.category, h.where) for h in result.denylist_hits] == [
        ("run value", "LOCATION", "text")
    ]
    assert "centres" not in render_check(result).lower()


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-45")
def test_occurrences_that_the_replacement_leaves_do_not_fail() -> None:
    short = _check_values("Dr {PERSON_0001}, visite du Dr", [RunValue("Dr", "LOCATION", False)])
    assert short.passed
    assert short.features["values replaced only where detected, left elsewhere"] == 1
    allowed = _check_values(
        "signe de Babinski", [RunValue("Babinski", "PERSON")], allowlist=b"Babinski\n"
    )
    assert allowed.passed and not allowed.features
    # Another occurrence, outside the allowlisted term, still fails.
    both = _check_values(
        "signe de Babinski, vu par Babinski",
        [RunValue("Babinski", "PERSON")],
        allowlist=b"signe de Babinski\n",
    )
    assert not both.passed


@pytest.mark.req("FR-05")
@pytest.mark.req("FR-45")
@pytest.mark.parametrize(
    ("text", "value", "passed"),
    [
        ("Vu par Marie Babinski hier", "Marie Babinski", False),  # only overlaps the term
        ("écrire à a.babinski@example.org", "a.babinski@example.org", False),
        ("signe de BABINSKI", "Babinski", True),  # wholly inside
        ("signe de Babinski positif", "signe de Babinski", True),
    ],
)
def test_only_an_occurrence_wholly_inside_an_allowlisted_term_is_ignored(
    text: str, value: str, passed: bool
) -> None:
    allowlist = b"Babinski\nsigne de Babinski\n"
    result = _check_values(text, [RunValue(value, "PERSON")], allowlist=allowlist)
    assert any(h.kind == "run value" for h in result.denylist_hits) is not passed


@pytest.mark.req("FR-45")
def test_run_values_are_searched_in_readable_text_not_in_technical_xml() -> None:
    archive = zipfile.ZipFile(SOURCE / "protocol-synopsis.docx")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as written:
        for info in archive.infolist():
            data = archive.read(info)
            if info.filename == "word/document.xml":
                data = data.replace(
                    b"</w:body>",
                    b"<w:p><w:r><w:t>Zylo</w:t></w:r><w:r><w:t>phane</w:t></w:r></w:p></w:body>",
                )
            written.writestr(info, data)

    def places(value: str) -> set[str]:
        result = check_file(
            out.getvalue(),
            "a.docx",
            FileFormat.DOCX,
            DENYLIST,
            detector(),
            run_values=[RunValue(value, "PERSON")],
        )
        return {h.where for h in result.denylist_hits if h.kind == "run value"}

    # Split over two runs: found by the format reader and by the separate reading.
    assert places("Zylophane") == {"body", "word/document.xml"}
    assert places("schemas.openxmlformats.org") == set()
