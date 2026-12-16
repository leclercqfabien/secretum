# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Word (.docx) files (FR-50, FR-51, FR-52)."""

import io
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from lxml import etree

from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.normalise import normalise
from secretum.detect.pipeline import Detector
from secretum.io.docx import UnsupportedContent, WordPackage
from secretum.io.formats import FileFormat, identify
from secretum.neutralise import neutralise_docx
from secretum.replace.engine import CODE_LIKE, SourceHasCodes
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT, load_all

SOURCE = FIXTURE_ROOT / "source"
LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
)
TRAPS = "word-fragmentation-traps.docx"
WORD_FILES = sorted(path.name for path in SOURCE.glob("*.docx"))

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W_NS}

# Ground-truth part -> package parts where its codes are written.
PART_FILES = {
    "body": "word/document.xml",
    "hyperlink": "word/document.xml",
    "field": "word/document.xml",
    "tracked-deletion": "word/document.xml",
    "tracked-insertion": "word/document.xml",
    "revision-author": "word/document.xml",
    "textbox": "word/document.xml",
    "alt-text": "word/document.xml",
    "header": "word/header1.xml",
    "footer": "word/footer1.xml",
    "comments": "word/comments.xml",
    "comment-author": "word/comments.xml",
    "footnotes": "word/footnotes.xml",
    "hyperlink-target": "word/_rels/document.xml.rels",
    "properties": "docProps/",
}


def detector() -> Detector:
    """Denylist and patterns only: the Word mechanics do not depend on NER."""
    return Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")


def neutralised(file: str) -> zipfile.ZipFile:
    data = (SOURCE / file).read_bytes()
    result = neutralise_docx(data, detector(), CodeBook(DENYLIST))
    return zipfile.ZipFile(io.BytesIO(result.data))


def xml_parts(archive: zipfile.ZipFile, prefix: str = "") -> dict[str, bytes]:
    return {
        name: archive.read(name)
        for name in archive.namelist()
        if name.startswith(prefix) and name.endswith((".xml", ".rels"))
    }


def all_strings(data: bytes) -> str:
    """Every text node (joined, as Word splits words) and every attribute value."""
    root = etree.fromstring(data)
    texts = "".join(root.itertext())
    attributes = "\n".join(value for element in root.iter() for value in element.attrib.values())
    return texts + "\n" + attributes


def normalised_strings(archive: zipfile.ZipFile) -> str:
    return "\n".join(normalise(all_strings(data)).text for data in xml_parts(archive).values())


# --- Minimal packages for focused cases ---------------------------------------------

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.document.main+xml"/>{extra}</Types>'
)
ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/officeDocument" Target="word/document.xml"/>{extra}</Relationships>'
)


def package(
    body: str,
    *,
    extra_types: str = "",
    extra_root_rels: str = "",
    document_rels: str | None = None,
    members: dict[str, bytes] | None = None,
) -> bytes:
    document = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:v="urn:schemas-microsoft-com:vml">'
        f"<w:body>{body}</w:body></w:document>"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES.format(extra=extra_types))
        archive.writestr("_rels/.rels", ROOT_RELS.format(extra=extra_root_rels))
        archive.writestr("word/document.xml", document)
        if document_rels is not None:
            archive.writestr(
                "word/_rels/document.xml.rels",
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                f'relationships">{document_rels}</Relationships>',
            )
        for name, data in (members or {}).items():
            archive.writestr(name, data)
    return output.getvalue()


def run_texts(data: bytes) -> list[tuple[str, bool]]:
    """(text, bold) of each run with text of the first paragraph."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
    runs = []
    for run in root.iterfind(".//w:p//w:r", NS):
        text = "".join(t.text or "" for t in run.iterfind("w:t", NS))
        runs.append((text, run.find("w:rPr/w:b", NS) is not None))
    return runs


def neutralise_bytes(data: bytes) -> bytes:
    return neutralise_docx(data, detector(), CodeBook(DENYLIST)).data


# --- FR-51: runs ----------------------------------------------------------------------


@pytest.mark.req("FR-51")
def test_replacement_spread_over_runs_keeps_first_run_formatting() -> None:
    body = (
        '<w:p><w:r><w:t xml:space="preserve">Promoteur : </w:t></w:r>'
        "<w:r><w:rPr><w:b/></w:rPr><w:t>Vel</w:t></w:r>"
        "<w:r><w:t>mor</w:t></w:r>"
        "<w:r><w:t>ance Pharma et suite</w:t></w:r></w:p>"
    )
    runs = run_texts(neutralise_bytes(package(body)))
    assert runs == [
        ("Promoteur : ", False),
        ("{SPONSOR}", True),
        ("", False),
        (" et suite", False),
    ]


@pytest.mark.req("FR-51")
def test_paragraph_structure_is_kept() -> None:
    body = (
        '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
        "<w:r><w:t>Clinique des</w:t><w:br/></w:r>"
        '<w:r><w:t xml:space="preserve">Tilleuls</w:t><w:tab/><w:t>fin</w:t></w:r></w:p>'
        "<w:p><w:r><w:t>Autre paragraphe sans valeur.</w:t></w:r></w:p>"
    )
    out = neutralise_bytes(package(body))
    with zipfile.ZipFile(io.BytesIO(out)) as archive:
        root = etree.fromstring(archive.read("word/document.xml"))
    paragraphs = root.findall(".//w:p", NS)
    assert len(paragraphs) == 2
    assert paragraphs[0].find("w:pPr/w:jc", NS) is not None
    first = "".join(paragraphs[0].itertext())
    assert first == "{SITE_01}fin"
    # The line break inside the value is removed; the tab after it is kept.
    assert paragraphs[0].find(".//w:br", NS) is None
    assert paragraphs[0].find(".//w:tab", NS) is not None
    assert "".join(paragraphs[1].itertext()) == "Autre paragraphe sans valeur."


@pytest.mark.req("FR-51")
def test_untouched_parts_are_copied_byte_for_byte() -> None:
    source = (SOURCE / TRAPS).read_bytes()
    out = neutralise_bytes(source)
    with zipfile.ZipFile(io.BytesIO(source)) as before, zipfile.ZipFile(io.BytesIO(out)) as after:
        for name in ("word/styles.xml", "word/numbering.xml", "word/media/image1.png"):
            assert after.read(name) == before.read(name)
        kept = [n for n in before.namelist() if not n.startswith("docProps/thumbnail")]
        assert after.namelist() == kept


# --- FR-50: every part of the STUDY-99 traps file ----------------------------------


@pytest.mark.req("FR-50")
@pytest.mark.req("FR-51")
def test_traps_file_denylist_values_are_gone_from_every_part() -> None:
    truth = load_all()[TRAPS]
    archive = neutralised(TRAPS)
    everything = normalised_strings(archive)
    for entity in truth.entities:
        if entity.method == "denylist" or entity.category in ("EMAIL", "DATE"):
            assert normalise(entity.value).text not in everything, entity.part
    for keep in truth.must_keep:
        assert normalise(keep.value).text in everything


@pytest.mark.req("FR-50")
def test_traps_file_codes_are_written_in_each_part() -> None:
    truth = load_all()[TRAPS]
    archive = neutralised(TRAPS)
    expected: dict[tuple[str, str], int] = {}
    for entity in truth.entities:
        if entity.expected_code is None:
            continue
        for prefix in {PART_FILES[part] for part in entity.parts}:
            key = (prefix, entity.expected_code)
            expected[key] = expected.get(key, 0) + entity.occurrences
    for (prefix, code), occurrences in expected.items():
        found = sum(all_strings(data).count(code) for data in xml_parts(archive, prefix).values())
        assert found >= occurrences, (prefix, code)


@pytest.mark.req("FR-50")
def test_traps_file_revisions_comments_links_and_properties() -> None:
    archive = neutralised(TRAPS)
    document = etree.fromstring(archive.read("word/document.xml"))
    deleted = "".join(t.text or "" for t in document.iterfind(".//w:delText", NS))
    assert deleted == "{SITE_01}"
    inserted = "".join(t.text or "" for t in document.iterfind(".//w:ins//w:t", NS))
    assert "{SITE_02}" in inserted and "chal" not in inserted
    authors = {e.get(f"{{{W_NS}}}author") for e in document.iter() if e.get(f"{{{W_NS}}}author")}
    assert authors == {"{INVESTIGATOR_01}", "{INVESTIGATOR_02}"}
    textbox = "".join(document.find(".//w:txbxContent", NS).itertext())  # type: ignore[union-attr]
    assert textbox == "Centre : {SITE_06}"
    comment = etree.fromstring(archive.read("word/comments.xml")).find("w:comment", NS)
    assert comment is not None
    assert comment.get(f"{{{W_NS}}}author") == "{INVESTIGATOR_01}"
    assert comment.get(f"{{{W_NS}}}initials") == "{INVESTIGATOR_01}"
    rels = archive.read("word/_rels/document.xml.rels").decode()
    assert 'Target="mailto:{EMAIL_0001}"' in rels
    assert "{STUDY_0001}" in archive.read("docProps/custom.xml").decode()
    assert "{SPONSOR}" in archive.read("docProps/app.xml").decode()
    assert "Note interne {STUDY_0001}" in archive.read("docProps/core.xml").decode()


@pytest.mark.req("FR-50")
def test_thumbnail_is_removed() -> None:
    archive = neutralised(TRAPS)
    assert not any(name.startswith("docProps/thumbnail") for name in archive.namelist())
    assert b"thumbnail" not in archive.read("_rels/.rels")


@pytest.mark.req("FR-50")
@pytest.mark.parametrize("file", WORD_FILES)
def test_study99_word_files(file: str) -> None:
    truth = load_all()[file]
    archive = neutralised(file)
    assert archive.testzip() is None
    everything = normalised_strings(archive)
    for entity in truth.entities:
        if entity.method == "denylist":
            assert normalise(entity.value).text not in everything, entity.part
    for data in xml_parts(archive).values():
        etree.fromstring(data)  # well-formed
    assert CODE_LIKE.search(everything.upper()) is not None


@pytest.mark.req("FR-50")
def test_same_value_same_code_across_parts_and_runs_are_deterministic() -> None:
    data = (SOURCE / TRAPS).read_bytes()
    first = neutralise_docx(data, detector(), CodeBook(DENYLIST))
    second = neutralise_docx(data, detector(), CodeBook(DENYLIST))
    assert first.data == second.data
    assert first.counts == second.counts


@pytest.mark.req("FR-50")
@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice is not installed")
def test_output_opens_in_an_office_suite(tmp_path: Path) -> None:
    out = tmp_path / "traps.docx"
    out.write_bytes(neutralised_bytes_of(TRAPS))
    command = ["soffice", "--headless", "--convert-to", "txt:Text", str(out)]
    subprocess.run(
        [*command, "--outdir", str(tmp_path)], check=True, capture_output=True, timeout=180
    )
    text = (tmp_path / "traps.txt").read_bytes().decode("utf-8", errors="replace")
    assert "{SPONSOR}" in text and "Velmorance" not in text


def neutralised_bytes_of(file: str) -> bytes:
    return neutralise_bytes((SOURCE / file).read_bytes())


# --- FR-25 and errors ----------------------------------------------------------------


@pytest.mark.req("FR-50")
def test_source_with_codes_is_refused() -> None:
    body = "<w:p><w:r><w:t>{SITE_01}</w:t></w:r></w:p>"
    with pytest.raises(SourceHasCodes):
        neutralise_bytes(package(body))


@pytest.mark.req("FR-50")
def test_invalid_packages_are_refused() -> None:
    with pytest.raises(UnsupportedContent):
        WordPackage(b"not a zip")
    malformed_header = package(
        "<w:p/>",
        extra_types='<Override PartName="/word/header1.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>',
        members={"word/header1.xml": b"<w:hdr"},
    )
    with pytest.raises(UnsupportedContent, match="not well-formed"):
        WordPackage(malformed_header).units()


@pytest.mark.req("FR-50")
def test_document_type_declarations_are_refused() -> None:
    data = package("<w:p/>")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    members["word/document.xml"] = (
        b'<?xml version="1.0"?><!DOCTYPE d [<!ENTITY e "x">]>'
        + members["word/document.xml"].split(b"?>", 1)[1]
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    with pytest.raises(UnsupportedContent, match="document type"):
        WordPackage(output.getvalue()).units()


# --- FR-52: content that cannot be processed ----------------------------------------

REL = (
    '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/{kind}" Target="{target}"/>'
)


@pytest.mark.req("FR-52")
@pytest.mark.parametrize(
    ("kwargs", "kind"),
    [
        ({"members": {"word/embeddings/oleObject1.bin": b"\xd0\xcf"}}, "embedded object"),
        ({"members": {"word/charts/chart1.xml": b"<c/>"}}, "chart"),
        ({"members": {"word/diagrams/data1.xml": b"<d/>"}}, "SmartArt"),
        ({"members": {"word/fonts/font1.odttf": b"\x00"}}, "embedded font"),
        ({"members": {"word/ink/ink1.xml": b"<ink/>"}}, "ink"),
        (
            {
                "members": {"word/media/ink2.xml": b"<ink/>"},
                "extra_types": '<Override PartName="/word/media/ink2.xml" '
                'ContentType="application/inkml+xml"/>',
            },
            "ink",
        ),
        ({"document_rels": REL.format(kind="chart", target="x/chart9.xml")}, "chart"),
        ({"document_rels": REL.format(kind="aFChunk", target="afchunk.mht")}, "imported content"),
        ({"document_rels": REL.format(kind="package", target="e/a.xlsx")}, "embedded object"),
    ],
)
def test_unsupported_content_stops_the_run(kwargs: dict[str, object], kind: str) -> None:
    data = package("<w:p><w:r><w:t>Velmorance Pharma</w:t></w:r></w:p>", **kwargs)  # type: ignore[arg-type]
    with pytest.raises(UnsupportedContent) as error:
        neutralise_bytes(data)
    message = str(error.value)
    assert kind in message and "FR-52" in message
    assert "Velmorance" not in message


@pytest.mark.req("FR-52")
@pytest.mark.parametrize(
    "element",
    [
        '<w:object><o:OLEObject ProgID="Excel.Sheet.12"/></w:object>',
        '<w:altChunk r:id="rId5"/>',
    ],
)
def test_unsupported_elements_stop_the_run(element: str) -> None:
    body = element if "altChunk" in element else f"<w:p><w:r>{element}</w:r></w:p>"
    with pytest.raises(UnsupportedContent, match="FR-52"):
        neutralise_bytes(package(body))


# --- FR-61: Word is available --------------------------------------------------------


@pytest.mark.req("FR-61")
def test_word_files_are_available() -> None:
    assert identify(SOURCE / TRAPS) is FileFormat.DOCX


MONITORING = "VLM-2817-202_monitoring-visit-report_site03.docx"


@pytest.mark.req("FR-69")
def test_initials_in_a_word_table_column_headed_initiales() -> None:
    detector = Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")
    result = neutralise_docx((SOURCE / MONITORING).read_bytes(), detector, CodeBook(DENYLIST))
    units = WordPackage(result.data).units()
    texts = [normalise(unit.text).text for unit in units]
    initials = [e for e in load_all()[MONITORING].entities if e.category == "INITIALS"]
    assert initials
    for entity in initials:
        value = normalise(entity.value).text
        assert not any(text == value for text in texts)
    headed = [unit for unit in WordPackage((SOURCE / MONITORING).read_bytes()).units()]
    assert {unit.column for unit in headed} >= {"Initiales", "N° participant"}
    assert sum("{INITIALS_" in unit.text for unit in units) == len(initials)
