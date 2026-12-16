# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Excel (.xlsx) files (FR-53, SR-11)."""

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
from secretum.io.formats import FileFormat, identify
from secretum.io.ooxml import UnsupportedContent
from secretum.io.xlsx import formula_tokens, is_date_format
from secretum.neutralise import neutralise_xlsx
from secretum.replace.engine import SourceHasCodes
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT, load_all

SOURCE = FIXTURE_ROOT / "source"
LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
)
SITE_LIST = "site-list.xlsx"
S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS = {"s": S_NS}

PART_FILES = {
    "sheet-name": "xl/workbook.xml",
    "defined-names": "xl/workbook.xml",
    "cells": "xl/worksheets/sheet1.xml",
    "formulas": "xl/worksheets/sheet1.xml",
    "header": "xl/worksheets/sheet1.xml",
    "footer": "xl/worksheets/sheet1.xml",
    "hidden-sheet": "xl/worksheets/sheet2.xml",
    "comments": "xl/comments/",
    "comment-author": "xl/comments/",
    "properties": "docProps/",
}


def detector() -> Detector:
    """Denylist and patterns only: the Excel mechanics do not depend on NER."""
    return Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")


def neutralise_bytes(data: bytes) -> bytes:
    return neutralise_xlsx(data, detector(), CodeBook(DENYLIST)).data


def site_list() -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(neutralise_bytes((SOURCE / SITE_LIST).read_bytes())))


def all_strings(data: bytes) -> str:
    root = etree.fromstring(data)
    texts = "\n".join(root.itertext())
    attributes = "\n".join(value for element in root.iter() for value in element.attrib.values())
    return texts + "\n" + attributes


def xml_parts(archive: zipfile.ZipFile, prefix: str = "") -> dict[str, bytes]:
    return {
        name: archive.read(name)
        for name in archive.namelist()
        if name.startswith(prefix) and name.endswith((".xml", ".rels"))
    }


# --- Minimal workbooks -----------------------------------------------------------------

CONTENT_TYPES = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.styles+xml"/>'
    '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.sharedStrings+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.'
    'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>{extra}</Types>'
)
WORKBOOK_RELS = (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/worksheet" Target="worksheets/sheet1.xml"/>{extra}</Relationships>'
)
STYLES = (
    f'<styleSheet xmlns="{S_NS}"><numFmts count="2">'
    '<numFmt numFmtId="164" formatCode="dd/mm/yyyy"/>'
    '<numFmt numFmtId="165" formatCode="[h]:mm:ss"/></numFmts>'
    '<cellXfs count="4"><xf numFmtId="0"/><xf numFmtId="164"/><xf numFmtId="165"/>'
    '<xf numFmtId="4"/></cellXfs></styleSheet>'
)


def workbook(
    cells: str,
    *,
    shared: str = "",
    sheet_name: str = "Feuil1",
    defined_names: str = "",
    sheet_extra: str = "",
    extra_types: str = "",
    extra_rels: str = "",
    members: dict[str, str | bytes] | None = None,
    book_extra: str = "",
) -> bytes:
    workbook_xml = (
        f'<workbook xmlns="{S_NS}" xmlns:r="http://schemas.openxmlformats.org/'
        f'officeDocument/2006/relationships">{book_extra}<sheets>'
        f'<sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets>'
        f"{defined_names}</workbook>"
    )
    sheet = f'<worksheet xmlns="{S_NS}"><sheetData>{cells}</sheetData>{sheet_extra}</worksheet>'
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES.format(extra=extra_types))
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", WORKBOOK_RELS.format(extra=extra_rels))
        archive.writestr("xl/styles.xml", STYLES)
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{S_NS}">{shared}</sst>')
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
        for name, data in (members or {}).items():
            archive.writestr(name, data)
    return output.getvalue()


def read(data: bytes, name: str) -> etree._Element:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return etree.fromstring(archive.read(name))


def inline(text: str) -> str:
    return f'<is><t xml:space="preserve">{text}</t></is>'


# --- Cells and rich text ---------------------------------------------------------------


@pytest.mark.req("FR-53")
def test_rich_text_is_rebuilt_over_its_runs() -> None:
    shared = (
        '<si><r><rPr><b/></rPr><t xml:space="preserve">Promoteur Vel</t></r>'
        "<r><t>mor</t></r><r><rPr><i/></rPr><t>ance Pharma.</t></r></si>"
    )
    out = neutralise_bytes(workbook('<row r="1"><c r="A1" t="s"><v>0</v></c></row>', shared=shared))
    runs = read(out, "xl/sharedStrings.xml").findall(".//s:r", NS)
    assert [r.findtext("s:t", namespaces=NS) for r in runs] == ["Promoteur {SPONSOR}", "", "."]
    assert runs[0].find("s:rPr/s:b", NS) is not None
    assert runs[2].find("s:rPr/s:i", NS) is not None


@pytest.mark.req("FR-53")
def test_dates_stored_as_numbers_are_replaced_and_keep_their_style() -> None:
    cells = (
        '<row r="1"><c r="A1" s="1"><v>46405</v></c><c r="B1" s="2"><v>0.5</v></c>'
        '<c r="C1" s="3"><v>46405</v></c><c r="D1" s="1"><f>TODAY()</f><v>46405</v></c></row>'
    )
    root = read(neutralise_bytes(workbook(cells)), "xl/worksheets/sheet1.xml")
    a1, b1, c1, d1 = root.findall(".//s:c", NS)
    assert a1.get("t") == "inlineStr" and a1.get("s") == "1"
    assert a1.findtext("s:is/s:t", namespaces=NS) == "{DATE_0001}"
    assert b1.findtext("s:v", namespaces=NS) == "0.5"  # a duration, not a date
    assert c1.findtext("s:v", namespaces=NS) == "46405"  # a number format
    assert d1.findtext("s:f", namespaces=NS) == "TODAY()"  # a formula is kept


@pytest.mark.req("FR-53")
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("dd/mm/yyyy", True),
        ("d mmm yy", True),
        ("[$-40C]dddd d mmmm yyyy;@", True),
        ("mmm-yy", True),
        ("[h]:mm:ss", False),
        ("[h]:mm", False),
        ("[mm]:ss", False),
        ("[Red][$-40C]dd/mm/yyyy", True),
        ("hh:mm", False),
        ("0.00", False),
        ('0.0 "jours"', False),
        ("General", False),
    ],
)
def test_date_formats(code: str, expected: bool) -> None:
    assert is_date_format(code) is expected


@pytest.mark.req("FR-69")
@pytest.mark.req("FR-53")
def test_initials_column_with_shared_strings() -> None:
    shared = "<si><t>Initiales</t></si><si><t>MDB</t></si>"
    cells = (
        '<row r="1"><c r="A1" t="s"><v>0</v></c></row><row r="2"><c r="A2" t="s"><v>1</v></c></row>'
    )
    root = read(neutralise_bytes(workbook(cells, shared=shared)), "xl/worksheets/sheet1.xml")
    assert root.findtext(".//s:c[@r='A2']/s:is/s:t", namespaces=NS) == "{INITIALS_0001}"
    assert root.findtext(".//s:c[@r='A1']/s:v", namespaces=NS) == "0"
    with zipfile.ZipFile(io.BytesIO(neutralise_bytes(workbook(cells, shared=shared)))) as out:
        assert b"MDB" not in out.read("xl/sharedStrings.xml")  # no cell uses it any more


# --- Formulas, sheet names and defined names --------------------------------------------


@pytest.mark.req("FR-53")
def test_formula_tokens() -> None:
    formula = 'IF(\'Centres A\'\'B\'!A1="x ""y""",Feuil2!B2,Liste_A)&SUM(A1:A3)'
    tokens = [(t.kind, t.value) for t in formula_tokens(formula)]
    assert tokens == [
        ("sheet", "Centres A'B"),
        ("name", "A1"),
        ("string", 'x ""y""'),
        ("sheet", "Feuil2"),
        ("name", "B2"),
        ("name", "Liste_A"),
        ("name", "A1"),
        ("name", "A3"),
    ]


@pytest.mark.req("FR-53")
def test_renamed_sheets_and_names_are_rewritten_in_formulas() -> None:
    cells = (
        '<row r="1"><c r="A1"><f>CONCATENATE("Étude ","VLM-2817-202")</f><v></v></c>'
        "<c r=\"B1\"><f>SUM('VLM-2817-202 sites'!H2:H7)+COUNTA(Liste_Velmorance)</f><v>3</v></c>"
        '<c r="C1"><f>SUM(H2:H7)</f><v>3</v></c></row>'
    )
    data = workbook(
        cells,
        sheet_name="VLM-2817-202 sites",
        defined_names='<definedNames><definedName name="Liste_Velmorance">'
        "'VLM-2817-202 sites'!$A$1:$H$7</definedName></definedNames>",
        sheet_extra='<hyperlinks><hyperlink ref="D1" location="\'VLM-2817-202 sites\'!A1" '
        'display="Voir VLM-2817-202"/></hyperlinks>',
    )
    out = neutralise_bytes(data)
    book = read(out, "xl/workbook.xml")
    assert book.find(".//s:sheet", NS).get("name") == "{STUDY_0001} sites"  # type: ignore[union-attr]
    defined = book.find(".//s:definedName", NS)
    assert defined is not None
    assert defined.get("name") == "Liste_SPONSOR"
    assert defined.text == "'{STUDY_0001} sites'!$A$1:$H$7"
    sheet = read(out, "xl/worksheets/sheet1.xml")
    formulas = [f.text for f in sheet.iter(f"{{{S_NS}}}f")]
    assert formulas == [
        'CONCATENATE("Étude ","{STUDY_0001}")',
        "SUM('{STUDY_0001} sites'!H2:H7)+COUNTA(Liste_SPONSOR)",
        "SUM(H2:H7)",
    ]
    link = sheet.find(".//s:hyperlink", NS)
    assert link is not None
    assert link.get("location") == "'{STUDY_0001} sites'!A1"
    assert link.get("display") == "Voir {STUDY_0001}"


@pytest.mark.req("FR-53")
@pytest.mark.req("SR-11")
def test_sheet_name_too_long_once_replaced_is_refused() -> None:
    data = workbook("", sheet_name="VLM-2817 PERSÉE tirvoplatide")
    with pytest.raises(UnsupportedContent, match="31 characters") as error:
        neutralise_bytes(data)
    assert "PERS" not in str(error.value)


@pytest.mark.req("FR-53")
def test_header_and_footer_codes_do_not_hide_values() -> None:
    extra = (
        '<headerFooter><oddHeader>&amp;CVelmorance Pharma &amp;"Arial,Bold"&amp;12PERSÉE'
        "</oddHeader><oddFooter>&amp;LPage &amp;P</oddFooter></headerFooter>"
    )
    root = read(neutralise_bytes(workbook("", sheet_extra=extra)), "xl/worksheets/sheet1.xml")
    assert root.findtext(".//s:oddHeader", namespaces=NS) == (
        '&C{SPONSOR} &"Arial,Bold"&12{STUDY_0002}'
    )
    assert root.findtext(".//s:oddFooter", namespaces=NS) == "&LPage &P"


@pytest.mark.req("FR-53")
def test_header_colour_codes_do_not_hide_values() -> None:
    extra = (
        "<headerFooter><oddHeader>&amp;K000000Velmorance Pharma"
        " &amp;K01+000PERSÉE</oddHeader></headerFooter>"
    )
    root = read(neutralise_bytes(workbook("", sheet_extra=extra)), "xl/worksheets/sheet1.xml")
    assert (
        root.findtext(".//s:oddHeader", namespaces=NS) == "&K000000{SPONSOR} &K01+000{STUDY_0002}"
    )


@pytest.mark.req("SR-11")
def test_shared_string_index_that_is_not_a_number_is_refused() -> None:
    cells = '<row r="1"><c r="A1" t="s"><v>x</v></c></row>'
    with pytest.raises(UnsupportedContent):
        neutralise_bytes(workbook(cells, shared="<si><t>Velmorance</t></si>"))


CODE = inline("{SITE_01}")
VALUE = f'<row r="1"><c r="A1" t="inlineStr">{inline("Velmorance")}</c></row>'


@pytest.mark.req("FR-25")
def test_source_with_codes_is_refused() -> None:
    with pytest.raises(SourceHasCodes):
        neutralise_bytes(
            workbook(f'<row r="1"><c r="A1" t="inlineStr">{inline("{SITE_01}")}</c></row>')
        )


# --- SR-11: content that cannot be processed --------------------------------------------

REL = (
    '<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
    'relationships/{kind}" Target="{target}"/>'
)


@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    ("kwargs", "what"),
    [
        ({"members": {"xl/pivotCache/pivotCacheDefinition1.xml": "<p/>"}}, "pivot table"),
        ({"members": {"xl/charts/chart1.xml": "<c/>"}}, "chart"),
        ({"members": {"xl/externalLinks/externalLink1.xml": "<e/>"}}, "another workbook"),
        ({"members": {"xl/embeddings/oleObject1.bin": b"\xd0\xcf"}}, "embedded object"),
        ({"members": {"xl/connections.xml": "<c/>"}}, "data connection"),
        ({"members": {"xl/vbaProject.bin": b"\x00"}}, "macros"),
        ({"extra_rels": REL.format(kind="externalLink", target="x.xml")}, "another workbook"),
        (
            {
                "members": {
                    "xl/drawings/drawing1.xml": '<xdr:wsDr xmlns:xdr="http://schemas.'
                    'openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://'
                    'schemas.openxmlformats.org/drawingml/2006/main"><a:t>Velmorance</a:t>'
                    "</xdr:wsDr>"
                },
                "extra_types": '<Override PartName="/xl/drawings/drawing1.xml" ContentType='
                '"application/vnd.openxmlformats-officedocument.drawing+xml"/>',
            },
            "drawing shape",
        ),
    ],
)
def test_unsupported_content_stops_the_run(kwargs: dict[str, object], what: str) -> None:
    data = workbook(
        f'<row r="1"><c r="A1" t="inlineStr">{inline("Velmorance")}</c></row>', **kwargs
    )  # type: ignore[arg-type]
    with pytest.raises(UnsupportedContent) as error:
        neutralise_bytes(data)
    message = str(error.value)
    assert what in message and "SR-11" in message
    assert "Velmorance" not in message


# --- STUDY-99 site list -------------------------------------------------------------------


@pytest.mark.req("FR-53")
def test_site_list_values_are_gone_from_every_part() -> None:
    truth = load_all()[SITE_LIST]
    archive = site_list()
    everything = "\n".join(normalise(all_strings(d)).text for d in xml_parts(archive).values())
    for entity in truth.entities:
        if entity.method == "denylist" or entity.category in ("EMAIL", "PHONE", "DATE"):
            assert normalise(entity.value).text not in everything, entity.part
    for serial in ("46405", "46414", "46423", "46432", "46441", "46450"):
        assert serial not in everything


@pytest.mark.req("FR-53")
def test_site_list_codes_are_written_in_each_part() -> None:
    truth = load_all()[SITE_LIST]
    archive = site_list()
    expected: dict[tuple[str, str], int] = {}
    for entity in truth.entities:
        if entity.expected_code is None:
            continue
        code = entity.expected_code
        if entity.part == "defined-names":
            code = code.strip("{}")  # names cannot hold braces
        key = (PART_FILES[entity.part], code)
        expected[key] = expected.get(key, 0) + entity.occurrences
    for (prefix, code), occurrences in expected.items():
        found = sum(all_strings(data).count(code) for data in xml_parts(archive, prefix).values())
        assert found >= occurrences, (prefix, code)


@pytest.mark.req("FR-53")
def test_site_list_keeps_hidden_items_styles_and_formulas() -> None:
    archive = site_list()
    book = etree.fromstring(archive.read("xl/workbook.xml"))
    states = [sheet.get("state") for sheet in book.iterfind(".//s:sheet", NS)]
    assert states == ["visible", "hidden"]
    sheet = etree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    column = sheet.find(".//s:col", NS)
    assert column is not None and column.get("hidden") == "1"
    dates = sheet.findall(".//s:c[@s='1']", NS)
    assert len(dates) == 6 and all(c.get("t") == "inlineStr" for c in dates)
    assert sheet.findtext(".//s:c[@r='H9']/s:f", namespaces=NS) == "SUM(H2:H7)"
    assert sheet.findtext(".//s:c[@r='H2']/s:v", namespaces=NS) == "7"
    with zipfile.ZipFile(SOURCE / SITE_LIST) as before:
        assert archive.read("xl/styles.xml") == before.read("xl/styles.xml")
        assert archive.namelist() == before.namelist()


@pytest.mark.req("FR-53")
def test_site_list_is_deterministic() -> None:
    data = (SOURCE / SITE_LIST).read_bytes()
    assert neutralise_bytes(data) == neutralise_bytes(data)


@pytest.mark.req("FR-53")
@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice is not installed")
def test_output_opens_in_an_office_suite(tmp_path: Path) -> None:
    out = tmp_path / "sites.xlsx"
    out.write_bytes(neutralise_bytes((SOURCE / SITE_LIST).read_bytes()))
    command = ["soffice", "--headless", "--convert-to", "csv", str(out)]
    subprocess.run(
        [*command, "--outdir", str(tmp_path)], check=True, capture_output=True, timeout=180
    )
    text = (tmp_path / "sites.csv").read_text(encoding="utf-8", errors="replace")
    assert "{SITE_01}" in text and "Tilleuls" not in text
    assert "Total,Étude {STUDY_0001}" in text  # the formula was recalculated


@pytest.mark.req("FR-61")
def test_excel_files_are_available() -> None:
    assert identify(SOURCE / SITE_LIST) is FileFormat.XLSX


# --- Review findings ---------------------------------------------------------------------

TABLE_TYPE = (
    '<Override PartName="/xl/tables/table1.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.table+xml"/>'
)


def table_xml(columns: str, extra: str = "") -> str:
    return (
        f'<table xmlns="{S_NS}" id="1" name="Tableau1" displayName="Tableau1" ref="A1:B3">'
        f'{extra}<tableColumns count="2">{columns}</tableColumns></table>'
    )


@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    ("rels", "members"),
    [
        (WORKBOOK_RELS.replace("worksheets/sheet1.xml", "../xl/worksheets/sheet1.xml"), {}),
        (WORKBOOK_RELS.replace('Id="rId1"', 'Id="rId7"'), {}),
    ],
    ids=["dot-dot-target", "missing-id"],
)
def test_sheets_are_found_or_the_run_stops(rels: str, members: dict[str, str]) -> None:
    data = workbook('<row r="1"><c r="A1" t="inlineStr">' + inline("Velmorance") + "</c></row>")
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(output, "w") as target:
        for info in source.infolist():
            content = source.read(info)
            if info.filename == "xl/_rels/workbook.xml.rels":
                content = rels.format(extra="").encode()
            target.writestr(info.filename, content)
    if "../xl" in rels:
        out = neutralise_bytes(output.getvalue())
        assert b"Velmorance" not in out and b"Velmorance" not in _sheet(out)
    else:
        with pytest.raises(UnsupportedContent, match="cannot be found"):
            neutralise_bytes(output.getvalue())


def _sheet(data: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return archive.read("xl/worksheets/sheet1.xml")


@pytest.mark.req("SR-11")
def test_unlisted_worksheet_stops_the_run() -> None:
    extra = (
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    )
    data = workbook(
        "",
        extra_types=extra,
        members={"xl/worksheets/sheet2.xml": f'<worksheet xmlns="{S_NS}"><sheetData/></worksheet>'},
    )
    with pytest.raises(UnsupportedContent, match="does not list"):
        neutralise_bytes(data)


@pytest.mark.req("SR-11")
def test_renamed_table_column_in_any_formula_stops_the_run() -> None:
    columns = '<tableColumn id="1" name="Site"/><tableColumn id="2" name="Velmorance Pharma"/>'
    cells = '<row r="5"><c r="A5"><f>SUM(Tableau1[Velmorance Pharma])</f><v>1</v></c></row>'
    data = workbook(
        cells,
        extra_types=TABLE_TYPE,
        members={"xl/tables/table1.xml": table_xml(columns)},
    )
    with pytest.raises(UnsupportedContent, match="structured references"):
        neutralise_bytes(data)
    calculated = (
        '<tableColumn id="1" name="Site"><calculatedColumnFormula>[@Site]&amp;"Velmorance"'
        '</calculatedColumnFormula></tableColumn><tableColumn id="2" name="Velmorance Pharma"/>'
    )
    data = workbook(
        "", extra_types=TABLE_TYPE, members={"xl/tables/table1.xml": table_xml(calculated)}
    )
    with pytest.raises(UnsupportedContent, match="structured references"):
        neutralise_bytes(data)


@pytest.mark.req("FR-53")
def test_doubled_quotes_in_formula_literals_are_kept() -> None:
    cells = '<row r="1"><c r="A1"><f>IF(B1="Velmorance ""x""",1,0)</f><v>0</v></c></row>'
    sheet = read(neutralise_bytes(workbook(cells)), "xl/worksheets/sheet1.xml")
    assert sheet.findtext(".//s:f", namespaces=NS) == 'IF(B1="{SPONSOR} ""x""",1,0)'


@pytest.mark.req("FR-53")
def test_filters_rules_drawings_sharing_and_table_labels() -> None:
    sheet_extra = (
        '<autoFilter ref="A1:B3"><filterColumn colId="0"><filters>'
        '<filter val="Clinique des Tilleuls"/></filters></filterColumn>'
        '<filterColumn colId="1"><customFilters><customFilter val="*Velmorance*"/>'
        "</customFilters></filterColumn></autoFilter>"
        '<conditionalFormatting sqref="A1:A9"><cfRule type="containsText" priority="1" '
        'text="Marie Blanc"><formula>NOT(ISERROR(SEARCH("Marie Blanc",A1)))</formula>'
        "</cfRule></conditionalFormatting>"
        '<extLst><ext uri="x"><x14:conditionalFormattings xmlns:x14="http://schemas.microsoft.'
        'com/office/spreadsheetml/2009/9/main" xmlns:xm="http://schemas.microsoft.com/office/'
        'excel/2006/main"><x14:conditionalFormatting><x14:cfRule type="expression" priority="2">'
        '<xm:f>A1="tirvoplatide"</xm:f></x14:cfRule></x14:conditionalFormatting>'
        "</x14:conditionalFormattings></ext></extLst>"
    )
    drawing = (
        '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/'
        'spreadsheetDrawing"><xdr:twoCellAnchor><xdr:pic><xdr:nvPicPr>'
        '<xdr:cNvPr id="2" name="Logo Velmorance Pharma" descr="Hugo Lemarchal"/>'
        "</xdr:nvPicPr></xdr:pic></xdr:twoCellAnchor></xdr:wsDr>"
    )
    types = TABLE_TYPE + (
        '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.drawing+xml"/>'
    )
    columns = (
        '<tableColumn id="1" name="Site" totalsRowLabel="Total Velmorance Pharma"/>'
        '<tableColumn id="2" name="N"/>'
    )
    data = workbook(
        "",
        sheet_extra=sheet_extra,
        extra_types=types,
        members={
            "xl/tables/table1.xml": table_xml(columns),
            "xl/drawings/drawing1.xml": drawing,
        },
        book_extra='<fileSharing userName="Agathe Ronsard"/>',
    )
    out = neutralise_bytes(data)
    with zipfile.ZipFile(io.BytesIO(out)) as archive:
        everything = b"".join(archive.read(n) for n in archive.namelist())
    for value in (b"Tilleuls", b"Velmorance", b"Marie Blanc", b"tirvoplatide", b"Lemarchal"):
        assert value not in everything
    assert b"Ronsard" not in everything


@pytest.mark.req("FR-61")
def test_available_formats_are_listed_one_by_one() -> None:
    from secretum.io.formats import AVAILABLE, FileFormat

    assert AVAILABLE == {
        FileFormat.TEXT,
        FileFormat.MARKDOWN,
        FileFormat.CSV,
        FileFormat.DOCX,
        FileFormat.XLSX,
    }
