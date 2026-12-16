# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Text, Markdown and CSV files (FR-54, FR-55, FR-61, FR-62)."""

import zipfile
from pathlib import Path

import pytest

from secretum.detect.lists import combine, parse_allowlist, parse_denylist
from secretum.detect.pipeline import Detector
from secretum.io.csvfile import CsvError, parse_csv, sniff_delimiter
from secretum.io.formats import FileFormat, UnsupportedFile, identify
from secretum.io.textfile import EncodingError, decode, encode
from secretum.neutralise import neutralise_csv, neutralise_name, neutralise_text
from secretum.replace.engine import SourceHasCodes
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT, load_all

SOURCE = FIXTURE_ROOT / "source"
LISTS = FIXTURE_ROOT / "lists"
DENYLIST, ALLOWLIST, _ = combine(
    [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
    [parse_allowlist((LISTS / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt")],
)


def detector() -> Detector:
    return Detector(DENYLIST, ALLOWLIST, participant_pattern="202-NN-NNN")


# --- Encodings (FR-54, FR-55) --------------------------------------------------------


@pytest.mark.req("FR-54")
@pytest.mark.req("FR-55")
@pytest.mark.parametrize(
    ("data", "encoding", "bom"),
    [
        ("Hôpital\r\n".encode(), "utf-8", False),
        (b"\xef\xbb\xbf" + "Hôpital\n".encode(), "utf-8", True),
        ("Hôpital ; Saint-Aurèle\r\n".encode("cp1252"), "cp1252", False),
        (b"plain ascii\n", "utf-8", False),
    ],
)
def test_encoding_round_trip(data: bytes, encoding: str, bom: bool) -> None:
    decoded = decode(data)
    assert (decoded.encoding, decoded.bom) == (encoding, bom)
    assert encode(decoded.text, decoded) == data


@pytest.mark.req("FR-54")
@pytest.mark.parametrize(
    "data",
    [
        b"\xff\xfeH\x00i\x00",
        b"\xef\xbb\xbf\xff\xfe",
        b"caf\x81",  # undefined in Windows-1252
        b"ctrl \x01 char",
        "café".encode()[:-1] + b"\x07",
        "Hôpital Léon, Hôtel-Dieu".encode("mac_roman"),
        "Clinique Sainte-Aurèle à Évry".encode("mac_roman"),
    ],
    ids=[
        "utf16",
        "bad-bom",
        "undefined-cp1252",
        "control-utf8",
        "control-cp1252",
        "mac-roman",
        "mac-roman-2",
    ],
)
def test_undeterminable_encoding_is_refused(data: bytes) -> None:
    with pytest.raises(EncodingError):
        decode(data)


@pytest.mark.req("FR-54")
@pytest.mark.parametrize(
    "text",
    [
        "page 1\fpage 2\n",  # form feed from pdftotext
        "Apple \uf8ff logo\n",  # private use
        "emoji \U0001faea\n",  # may be unassigned in this Python's Unicode data
    ],
)
def test_valid_utf8_is_accepted(text: str) -> None:
    decoded = decode(text.encode())
    assert (decoded.text, decoded.encoding) == (text, "utf-8")


@pytest.mark.req("FR-54")
def test_windows_1252_french_text_is_accepted() -> None:
    text = "Œdème ; cœur « 12 € » – l’hôpital…\r\n"
    assert decode(text.encode("cp1252")).text == text


# --- CSV parsing (FR-54) ----------------------------------------------------------------


@pytest.mark.req("FR-54")
@pytest.mark.parametrize(
    ("text", "delimiter"),
    [("a,b,c;d\n", ","), ("a;b;c\r\n", ";"), ("a\tb\tc\n", "\t"), ('"a;x",b,c\n', ",")],
)
def test_delimiter(text: str, delimiter: str) -> None:
    assert sniff_delimiter(text) == delimiter


@pytest.mark.req("FR-54")
@pytest.mark.parametrize("text", ["abc\n", "a,b;c\n"])
def test_undeterminable_delimiter_is_refused(text: str) -> None:
    with pytest.raises(CsvError):
        sniff_delimiter(text)


@pytest.mark.req("FR-54")
def test_quoted_fields_and_multiline_values() -> None:
    text = 'a,b,c\r\n1,"x, ""y""\r\nz",\r\n2,,"q"\r\n'
    table = parse_csv(text)
    assert [(f.row, f.column, f.value, f.quoted) for f in table.fields] == [
        (0, 0, "a", False), (0, 1, "b", False), (0, 2, "c", False),
        (1, 0, "1", False), (1, 1, 'x, "y"\r\nz', True), (1, 2, "", False),
        (2, 0, "2", False), (2, 1, "", False), (2, 2, "q", True),
    ]  # fmt: skip
    assert table.rebuild([f.value for f in table.fields]) == text
    values = [f.value for f in table.fields]
    values[4] = 'X "Y"'
    assert table.rebuild(values) == 'a,b,c\r\n1,"X ""Y""",\r\n2,,"q"\r\n'


@pytest.mark.req("FR-54")
@pytest.mark.parametrize("text", ['a,"b\n', 'a,"b"c\n', 'a,b"c\n'])
def test_malformed_csv_is_refused(text: str) -> None:
    with pytest.raises(CsvError):
        parse_csv(text, ",")


@pytest.mark.req("FR-54")
@pytest.mark.parametrize("file", ["subject-listing-utf8.csv", "subject-listing-cp1252.csv"])
def test_study99_csv_round_trip_is_byte_identical(file: str) -> None:
    data = (SOURCE / file).read_bytes()
    decoded = decode(data)
    table = parse_csv(decoded.text)
    assert encode(table.rebuild([f.value for f in table.fields]), decoded) == data


# --- Neutralisation (FR-54, FR-55, FR-62) -----------------------------------------------


def _denylist_values(file: str) -> set[str]:
    truth = load_all()[file]
    return {e.value for e in truth.entities if e.method == "denylist"}


@pytest.mark.req("FR-55")
@pytest.mark.parametrize("file", ["ae-narrative.txt", "ae-narrative.md"])
def test_text_and_markdown(file: str) -> None:
    data = (SOURCE / file).read_bytes()
    result = neutralise_text(data, detector(), CodeBook(DENYLIST))
    text = result.data.decode("utf-8")
    for value in _denylist_values(file):
        assert value not in text
    assert "{STUDY_0001}" in text and "{SPONSOR}" in text
    assert text.count("\r\n") == data.count(b"\r\n")
    assert text.count("\n") == data.count(b"\n")
    if file.endswith(".md"):
        assert text.startswith("# ")
    assert result.counts[("STUDY", "denylist")] >= 1
    assert result.participant_pattern_defined


@pytest.mark.req("FR-54")
@pytest.mark.parametrize(
    ("file", "encoding", "delimiter"),
    [("subject-listing-utf8.csv", "utf-8", ","), ("subject-listing-cp1252.csv", "cp1252", ";")],
)
def test_csv_keeps_encoding_delimiter_quoting_and_structure(
    file: str, encoding: str, delimiter: str
) -> None:
    data = (SOURCE / file).read_bytes()
    result = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    text = result.data.decode(encoding)
    original = parse_csv(data.decode(encoding))
    output = parse_csv(text)
    assert output.delimiter == delimiter
    assert [(f.row, f.column, f.quoted) for f in output.fields] == [
        (f.row, f.column, f.quoted) for f in original.fields
    ]
    assert text.count("\r\n") == data.count(b"\r\n")
    for value in _denylist_values(file):
        assert value not in text
    assert all(
        not v.startswith("202-")
        for v in output.header() + [f.value for f in output.fields if f.column == 0]
    )


@pytest.mark.req("FR-69")
def test_initials_column() -> None:
    data = b"SUBJID,Initiales,Commentaire\n202-01-001,HF,RAS\n202-01-002,J.R.,HF\n"
    result = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    assert result.data.decode() == (
        "SUBJID,Initiales,Commentaire\n"
        "{PATIENT_0001},{INITIALS_0001},RAS\n"
        "{PATIENT_0002},{INITIALS_0002},HF\n"
    )


@pytest.mark.req("FR-69")
@pytest.mark.parametrize(
    "header", ["Initial response", "Initialisation", "Subinitials", "Preinitials"]
)
def test_initials_header_is_a_whole_word(header: str) -> None:
    data = f"SUBJID,Site,{header},Patient_Initials\n202-01-001,01,PR,AB\n".encode()
    result = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    assert result.data.decode().endswith(",01,PR,{INITIALS_0001}\n")


@pytest.mark.req("FR-05")
@pytest.mark.req("FR-69")
def test_allowlist_applies_to_initials_cells() -> None:
    denylist, allowlist, _ = combine(
        [parse_denylist((LISTS / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
        [parse_allowlist(b"NA\n", "STUDY-99/allowlist.txt")],
    )
    det = Detector(denylist, allowlist, participant_pattern="202-NN-NNN")
    data = b"Initiales,Note\nNA,x\nHF,y\n"
    result = neutralise_csv(data, det, CodeBook(denylist))
    assert result.data.decode() == "Initiales,Note\nNA,x\n{INITIALS_0001},y\n"


@pytest.mark.req("FR-69")
def test_initials_beside_a_participant_number() -> None:
    data = b"SUBJID,INIT,SITE,Resp\n202-01-001,HF,01,ECG\nECG,202-01-002,JR,PR\n"
    result = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    assert result.data.decode() == (
        "SUBJID,INIT,SITE,Resp\n"
        "{PATIENT_0001},{INITIALS_0001},01,ECG\n"
        "ECG,{PATIENT_0002},{INITIALS_0002},PR\n"
    )


@pytest.mark.req("FR-54")
def test_other_delimiters_inside_unquoted_cells_are_kept() -> None:
    data = b"SUBJID;Commentaire\n202-01-001;Vu, suivi au Velmorance Pharma\tok\n"
    result = neutralise_csv(data, detector(), CodeBook(DENYLIST))
    assert result.data.decode() == (
        "SUBJID;Commentaire\n{PATIENT_0001};Vu, suivi au {SPONSOR}\tok\n"
    )


@pytest.mark.req("FR-25")
def test_source_with_codes_is_refused() -> None:
    with pytest.raises(SourceHasCodes):
        neutralise_text("Déjà traité : {SPONSOR}.".encode(), detector(), CodeBook(DENYLIST))


@pytest.mark.req("FR-62")
def test_file_name_is_neutralised_like_the_content() -> None:
    book = CodeBook(DENYLIST)
    name = neutralise_name("VLM-2817-202_monitoring-visit-report_site03.docx", detector(), book)
    assert name == "{STUDY_0001}_monitoring-visit-report_site03.docx"
    assert neutralise_name("Velmorance_Pharma_synopsis.txt", detector(), book) == (
        "{SPONSOR}_synopsis.txt"
    )
    assert neutralise_name("Dr.Marie.Blanc_CRV.docx", detector(), book) == (
        "Dr.{INVESTIGATOR_01}_CRV.docx"
    )
    assert neutralise_name("visite_12.01.2027.txt", detector(), book).startswith("visite_{DATE_")


# --- Formats (FR-61) ------------------------------------------------------------------


@pytest.mark.req("FR-61")
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ae-narrative.txt", FileFormat.TEXT),
        ("ae-narrative.md", FileFormat.MARKDOWN),
        ("subject-listing-utf8.csv", FileFormat.CSV),
    ],
)
def test_supported_formats(name: str, expected: FileFormat) -> None:
    assert identify(SOURCE / name) is expected


@pytest.mark.req("FR-61")
def test_word_and_excel_are_recognised_but_not_yet_available() -> None:
    with pytest.raises(UnsupportedFile, match="not available"):
        identify(SOURCE / "protocol-synopsis.docx")
    with pytest.raises(UnsupportedFile, match="not available"):
        identify(SOURCE / "site-list.xlsx")
    assert identify(SOURCE / "site-list.xlsx", frozenset(FileFormat)) is FileFormat.XLSX


@pytest.mark.req("FR-61")
@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("notes.pdf", b"%PDF-1.7"),
        ("notes.doc", b"\xd0\xcf\x11\xe0"),
        ("notes", b"text"),
        ("fake.txt", b"PK\x03\x04rest"),
        ("fake.csv", b"%PDF-1.7"),
        ("fake.md", b"a\x00b"),
        ("fake.docx", b"plain text"),
        ("fake.xlsx", "zip-docx"),
    ],
)
def test_unsupported_or_mismatched_files_are_refused(
    name: str, content: bytes | str, tmp_path: Path
) -> None:
    path = tmp_path / name
    if content == "zip-docx":
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<w:document/>")
    else:
        assert isinstance(content, bytes)
        path.write_bytes(content)
    with pytest.raises(UnsupportedFile) as error:
        identify(path, frozenset(FileFormat))
    assert name.split(".")[0] not in str(error.value)
