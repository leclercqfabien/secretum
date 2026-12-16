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
def test_thumbnail_content_type_override_is_removed() -> None:
    source = zipfile.ZipFile(SOURCE / TRAPS)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "[Content_Types].xml":
                data = data.replace(
                    b"</Types>",
                    b'<Override PartName="/docProps/thumbnail.jpeg"'
                    b' ContentType="image/jpeg"/></Types>',
                )
            target.writestr(info, data)
    result = neutralise_docx(buffer.getvalue(), detector(), CodeBook(DENYLIST))
    archive = zipfile.ZipFile(io.BytesIO(result.data))
    assert b"thumbnail" not in archive.read("[Content_Types].xml")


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


# --- Review findings: text outside paragraphs, unknown parts, paths ------------------

STRICT_W = "http://purl.oclc.org/ooxml/wordprocessingml/main"
HEADER_REL = REL.format(kind="header", target="header1.xml")


def document_xml(archive: zipfile.ZipFile, name: str = "word/document.xml") -> str:
    return archive.read(name).decode()


def neutralised_package(data: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(neutralise_bytes(data)))


@pytest.mark.req("FR-50")
def test_strict_open_xml_is_refused() -> None:
    data = package("<w:p><w:r><w:t>Velmorance Pharma</w:t></w:r></w:p>")
    strict = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(strict, "w") as target:
        for info in source.infolist():
            content = source.read(info)
            if info.filename == "word/document.xml":
                content = content.replace(W_NS.encode(), STRICT_W.encode())
            target.writestr(info.filename, content)
    with pytest.raises(UnsupportedContent, match="Strict"):
        neutralise_bytes(strict.getvalue())


@pytest.mark.req("FR-50")
def test_unrecognised_main_document_or_header_is_refused() -> None:
    no_type = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package("<w:p/>")), "r") as source:
        with zipfile.ZipFile(no_type, "w") as target:
            for info in source.infolist():
                content = source.read(info)
                if info.filename == "[Content_Types].xml":
                    content = content.replace(b"document.main+xml", b"unknown+xml")
                target.writestr(info.filename, content)
    with pytest.raises(UnsupportedContent, match="not recognised"):
        neutralise_bytes(no_type.getvalue())
    header = f'<w:hdr xmlns:w="{W_NS}"><w:p><w:r><w:t>Velmorance Pharma</w:t></w:r></w:p></w:hdr>'
    data = package(
        "<w:p/>", document_rels=HEADER_REL, members={"word/header1.xml": header.encode()}
    )
    with pytest.raises(UnsupportedContent, match="not recognised") as error:
        neutralise_bytes(data)
    assert "Velmorance" not in str(error.value)


@pytest.mark.req("FR-50")
def test_watermark_smart_tags_content_controls_and_form_fields() -> None:
    header = (
        f'<w:hdr xmlns:w="{W_NS}" xmlns:v="urn:schemas-microsoft-com:vml"><w:p><w:r><w:pict>'
        '<v:shape><v:textpath string="CONFIDENTIEL Velmorance Pharma"/></v:shape>'
        "</w:pict></w:r></w:p></w:hdr>"
    )
    body = (
        '<w:p><w:smartTag w:uri="urn:x" w:element="PersonName"><w:smartTagPr>'
        '<w:attr w:name="ProductID" w:val="Marie Blanc"/></w:smartTagPr>'
        "<w:r><w:t>M. B.</w:t></w:r></w:smartTag></w:p>"
        '<w:sdt><w:sdtPr><w:alias w:val="Site Clinique des Tilleuls"/>'
        '<w:tag w:val="Hugo Lemarchal"/><w:dropDownList>'
        '<w:listItem w:displayText="Hôpital Saint-Aurèle" w:value="Polyclinique de la Brède"/>'
        "</w:dropDownList></w:sdtPr><w:sdtContent><w:p/></w:sdtContent></w:sdt>"
        '<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:name w:val="Site"/>'
        '<w:helpText w:type="text" w:val="Velmorance Pharma"/>'
        '<w:statusText w:type="text" w:val="tirvoplatide"/>'
        '<w:textInput><w:default w:val="Mathieu Grandval"/></w:textInput>'
        '<w:ddList><w:listEntry w:val="Agathe Ronsard"/></w:ddList>'
        "</w:ffData></w:fldChar></w:r></w:p>"
    )
    content_types = (
        '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.header+xml"/>'
    )
    archive = neutralised_package(
        package(
            body,
            extra_types=content_types,
            document_rels=HEADER_REL,
            members={"word/header1.xml": header.encode()},
        )
    )
    text = document_xml(archive) + document_xml(archive, "word/header1.xml")
    for value in (
        "Velmorance",
        "Marie Blanc",
        "Tilleuls",
        "Lemarchal",
        "Saint-Aurèle",
        "Brède",
        "tirvoplatide",
        "Grandval",
        "Ronsard",
    ):
        assert value not in text
    assert 'w:name w:val="Site"' in text  # bookmark names are not text


@pytest.mark.req("FR-50")
def test_encoded_and_underscored_link_targets() -> None:
    targets = (
        "https://x.test/sites/Velmorance%20Pharma/Clinique%20des%20Tilleuls.docx",
        "file:///C:/H%C3%B4pital%20Saint-Aur%C3%A8le/VLM-2817-202_logo.png",
        "file:///C:/Velmorance_Pharma_SOP_Template.dotx",
    )
    rels = "".join(
        f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/'
        f'2006/relationships/hyperlink" Target="{t}" TargetMode="External"/>'
        for n, t in enumerate(targets, 10)
    )
    field = (
        '<w:p><w:r><w:instrText xml:space="preserve"> HYPERLINK "https://x.test/'
        'Velmorance%20Pharma/a" </w:instrText></w:r></w:p>'
    )
    archive = neutralised_package(package(field, document_rels=rels))
    written = document_xml(archive, "word/_rels/document.xml.rels") + document_xml(archive)
    assert "Velmorance" not in written and "Tilleuls" not in written
    assert "H%C3%B4pital" not in written and "VLM-2817-202" not in written
    assert "https://x.test/sites/{SPONSOR}/{SITE_01}.docx" in written
    assert "file:///C:/{SITE_02}/{STUDY_0001}_logo.png" in written
    assert "file:///C:/{SPONSOR}_SOP_Template.dotx" in written


@pytest.mark.req("FR-50")
def test_hyperlink_copies_in_app_properties_and_style_names() -> None:
    app = (
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
        'extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/'
        '2006/docPropsVTypes"><HLinks><vt:vector size="1" baseType="variant"><vt:variant>'
        "<vt:lpwstr>https://x.test/Velmorance%20Pharma/</vt:lpwstr></vt:variant></vt:vector>"
        "</HLinks></Properties>"
    )
    styles = (
        f'<w:styles xmlns:w="{W_NS}"><w:style w:type="paragraph" w:styleId="VelmoH1">'
        '<w:name w:val="Velmorance Heading 1"/><w:aliases w:val="Titre tirvoplatide"/>'
        "</w:style></w:styles>"
    )
    types = (
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.styles+xml"/>'
    )
    archive = neutralised_package(
        package(
            "<w:p/>",
            extra_types=types,
            members={"docProps/app.xml": app.encode(), "word/styles.xml": styles.encode()},
        )
    )
    assert "Velmorance" not in document_xml(archive, "docProps/app.xml")
    written_styles = document_xml(archive, "word/styles.xml")
    assert "tirvoplatide" not in written_styles and "Velmorance Heading" not in written_styles
    assert 'w:styleId="VelmoH1"' in written_styles  # ids are kept so references hold


@pytest.mark.req("FR-50")
def test_properties_found_through_the_package_relationships() -> None:
    core_name = "package/services/metadata/core-properties/abc.psmdcp"
    core = (
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
        'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<dc:creator>Marie Blanc</dc:creator><dc:title>Velmorance Pharma</dc:title>"
        "</cp:coreProperties>"
    )
    root_rel = (
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/'
        f'relationships/metadata/core-properties" Target="/{core_name}"/>'
    )
    types = (
        '<Default Extension="psmdcp" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    )
    archive = neutralised_package(
        package(
            "<w:p/>",
            extra_types=types,
            extra_root_rels=root_rel,
            members={core_name: core.encode()},
        )
    )
    written = document_xml(archive, core_name)
    assert "Marie Blanc" not in written and "Velmorance" not in written


@pytest.mark.req("FR-52")
def test_refusal_names_no_path_from_the_package() -> None:
    types = (
        '<Override PartName="/word/Velmorance Pharma/oleObject1.bin" '
        'ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>'
    )
    data = package(
        "<w:p/>",
        extra_types=types,
        members={"word/Velmorance Pharma/oleObject1.bin": b"\xd0\xcf"},
    )
    with pytest.raises(UnsupportedContent) as error:
        neutralise_bytes(data)
    assert "Velmorance" not in str(error.value)


# --- FR-69: initials in Word table columns -------------------------------------------

MONITORING = "VLM-2817-202_monitoring-visit-report_site03.docx"


def table(*rows: str) -> str:
    return f"<w:tbl>{''.join(rows)}</w:tbl>"


def row(*cells: str, header: bool = False, before: int = 0) -> str:
    props = ""
    if header or before:
        props = "<w:trPr>"
        props += f'<w:gridBefore w:val="{before}"/>' if before else ""
        props += "<w:tblHeader/>" if header else ""
        props += "</w:trPr>"
    return f"<w:tr>{props}{''.join(cells)}</w:tr>"


def cell(text: str) -> str:
    return f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"


@pytest.mark.req("FR-69")
def test_initials_in_a_word_table_column_headed_initiales() -> None:
    data = (SOURCE / MONITORING).read_bytes()
    result = neutralise_docx(data, detector(), CodeBook(DENYLIST))
    initials = [e for e in load_all()[MONITORING].entities if e.category == "INITIALS"]
    assert initials
    units = WordPackage(result.data).units()
    assert sum("{INITIALS_" in unit.text for unit in units) == len(initials)
    assert {u.column for u in WordPackage(data).units()} >= {"Initiales"}


@pytest.mark.req("FR-69")
def test_word_table_header_row_and_grid_positions() -> None:
    body = table(
        row(cell("Visite"), cell("Date")),
        row(cell("N°"), cell("Initiales"), cell("Statut"), header=True),
        row(cell("202-03-001"), cell("HF"), cell("PR")),
        row(cell("JR"), cell("PR"), before=1),  # starts in the second grid column
    ) + table(row(cell("Initiales"), cell("MB")), row(cell("Nom"), cell("Blanc")))
    units = WordPackage(package(body)).units()
    columns = {u.text: u.column for u in units}
    assert columns["HF"] == "Initiales" and columns["JR"] == "Initiales"
    assert columns["PR"] == "Statut"
    assert columns["Nom"] is None  # key/value table: labels have no header
    written = document_xml(neutralised_package(package(body)))
    assert ">HF<" not in written and ">JR<" not in written and ">PR<" in written


@pytest.mark.req("FR-69")
def test_key_value_word_table_uses_the_label_of_the_row() -> None:
    body = table(row(cell("Nom"), cell("Blanc")), row(cell("Initiales"), cell("MB")))
    units = {u.text: u for u in WordPackage(package(body)).units()}
    assert units["MB"].label == "Initiales" and units["Blanc"].label == "Nom"
    assert units["Nom"].label is None
    written = document_xml(neutralised_package(package(body)))
    assert ">MB<" not in written and ">Initiales<" in written


@pytest.mark.req("FR-69")
def test_header_cell_paragraphs_are_separated() -> None:
    paragraphs = "".join(
        f"<w:p><w:r><w:t>{word}</w:t></w:r></w:p>" for word in ("Patient", "Initials")
    )
    header = f"<w:tc>{paragraphs}</w:tc>"
    body = table(
        row(cell("Visit"), header, cell("Status")), row(cell("V1"), cell("HF"), cell("PR"))
    )
    units = {u.text: u for u in WordPackage(package(body)).units()}
    assert units["HF"].column == "Patient Initials"
    written = document_xml(neutralised_package(package(body)))
    assert ">HF<" not in written
