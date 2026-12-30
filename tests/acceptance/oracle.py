# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Test oracle of the acceptance tests, written from the SRS and the ground truth only.

- ``truth()`` reads the STUDY-99 ground truth (``tests/fixtures/study99/expected/``).
- ``searchable_texts()`` extracts, independently of Secretum, every text that a
  transformed file exposes: the text of each paragraph, cell or property of every
  part of a Word or Excel package (runs joined, tags removed), every attribute value
  (link targets, alternative text, names), decoded, and the file name.
- ``occurrences()`` counts a value in those texts, as written in the ground truth,
  with the spacing tolerance of FR-06 and word boundaries.
- ``read_review()`` and ``decide()`` read and fill in the review file, as a person
  does in Numbers or Excel (user guide, review file): a yellow decision cell must be
  filled in before the review is applied (FR-40, decision of 30/12/2026).
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import urllib.parse
import zipfile
from dataclasses import dataclass
from pathlib import Path

import openpyxl

from tests.acceptance.host import CIP_FIXTURES, FIXTURES, needs_decision

CODE = re.compile(r"\{[A-Z]+(?:_\d+)?\}")
TWO_DIGIT_CATEGORIES = {"SITE", "INVESTIGATOR"}
V10_CATEGORIES = {
    "SPONSOR", "PRODUCT", "STUDY", "SITE", "INVESTIGATOR", "PERSON", "PATIENT", "DATE",
    "EMAIL", "PHONE", "NIR", "ADDRESS", "POSTCODE", "LOCATION", "ID", "INITIALS", "TERM",
}  # fmt: skip

# VMP section 7.1: known-format identifiers (FR-01 a, FR-67, FR-68) at 100 %; names,
# places and dates in free text at 90 % or more in v1.0.
KNOWN_FORMAT = {"EMAIL", "PHONE", "NIR", "POSTCODE", "ID", "PATIENT"}
NAMES_AND_DATES = {"PERSON", "LOCATION", "DATE", "ADDRESS", "INITIALS"}
THRESHOLD_V10 = 0.90

STUDY99_SOURCES = sorted(path.name for path in (FIXTURES / "source").iterdir() if path.is_file())
CIP_SOURCE = CIP_FIXTURES / "source" / "protocol-cip.docx"


# Ground truth ----------------------------------------------------------------------


@dataclass(frozen=True)
class Entity:
    part: str
    category: str
    value: str
    occurrences: int
    method: str
    expected_code: str | None


def truth(name: str, cip: bool = False) -> dict[str, object]:
    folder = CIP_FIXTURES / "expected" if cip else FIXTURES / "expected"
    data = json.loads((folder / f"{name}.json").read_text("utf-8"))
    assert data.get("fictitious", True) is True
    assert isinstance(data, dict)
    return data


def entities(name: str, cip: bool = False, release: str = "v1.0") -> list[Entity]:
    data = truth(name, cip)
    raw = data["entities"]
    assert isinstance(raw, list)
    return [
        Entity(
            e["part"],
            e["category"],
            e["value"],
            e["occurrences"],
            e["method"],
            e.get("expected_code"),
        )
        for e in raw
        if e.get("release", "v1.0") == release
    ]


def must_keep(name: str, cip: bool = False) -> list[tuple[str, str, int]]:
    raw = truth(name, cip).get("must_keep", [])
    assert isinstance(raw, list)
    return [(k["part"], k["value"], k["occurrences"]) for k in raw]


# Independent text extraction -------------------------------------------------------

# Elements that hold a piece of a paragraph (WordprocessingML) or of a cell text
# (SpreadsheetML): their tags are removed without a break, so a value split over
# several runs is read whole.
_INLINE = {
    "r", "t", "rPr", "delText", "instrText", "ins", "del", "moveFrom", "moveTo",
    "hyperlink", "fldSimple", "proofErr", "bookmarkStart", "bookmarkEnd", "smartTag",
    "smartTagPr", "sdt", "sdtContent", "customXml", "dir", "bdo", "fldChar",
    "lastRenderedPageBreak",
    "rFont", "charset", "family", "b", "i", "u", "sz", "color", "scheme", "vertAlign",
    "strike", "rStyle", "commentRangeStart", "commentRangeEnd", "permStart", "permEnd",
}  # fmt: skip
_SPACE = {"tab", "br", "cr"}
_TAG = re.compile(r"<(/?)([A-Za-z_][\w.-]*:)?([A-Za-z_][\w.-]*)((?:\s[^>]*?)?)(/?)>", re.S)
_ATTRIBUTE = re.compile(r"""[\w:.-]+\s*=\s*("([^"]*)"|'([^']*)')""")


def _element_text(xml: str) -> str:
    out: list[str] = []
    position = 0
    for match in _TAG.finditer(xml):
        out.append(xml[position : match.start()])
        position = match.end()
        closing, name, self_closing = match.group(1), match.group(3), match.group(5)
        if name in _SPACE:
            out.append(" ")
        elif name == "softHyphen":
            out.append("­")
        elif name == "noBreakHyphen":
            out.append("-")
        elif name in _INLINE:
            continue
        elif closing or self_closing:
            out.append("\n")
    out.append(xml[position:])
    return html.unescape("".join(out))


def _attribute_values(xml: str) -> list[str]:
    values: list[str] = []
    for match in _ATTRIBUTE.finditer(xml):
        raw = html.unescape(match.group(2) if match.group(2) is not None else match.group(3))
        decoded = urllib.parse.unquote(raw)
        values.extend({raw, decoded, decoded.replace("_", " ")})
    return values


def searchable_texts(path: Path) -> list[str]:
    """Every text a reader of the file can see, part by part, and its name."""
    name = path.name
    texts = [name, re.sub(r"[_.]", " ", name)]
    if path.suffix in {".docx", ".xlsx"}:
        with zipfile.ZipFile(path) as package:
            for member in package.namelist():
                data = package.read(member)
                if not member.endswith((".xml", ".rels", ".vml")):
                    continue
                xml = data.decode("utf-8", "replace")
                texts.append(_element_text(xml))
                texts.extend(_attribute_values(xml))
    else:
        data = path.read_bytes()
        try:
            texts.append(data.decode("utf-8-sig"))
        except UnicodeDecodeError:
            texts.append(data.decode("cp1252"))
    return texts


def normalise(text: str) -> str:
    """FR-06 spacing tolerance: no-break spaces, line breaks, soft hyphens, apostrophes."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("­", "").replace("​", "")
    text = re.sub(r"-\s*\n\s*", "-", text)
    text = re.sub(r"[\s  ]+", " ", text)
    return text.replace("’", "'").replace("‑", "-").replace("‐", "-")


def occurrences(value: str, texts: list[str], fold_case: bool = False) -> int:
    """Occurrences of ``value`` as a whole word or phrase (letters and digits bound it)."""
    pattern = re.escape(normalise(value)).replace(r"\ ", " ")
    flags = re.IGNORECASE if fold_case else 0
    regex = re.compile(rf"(?<![^\W_]){pattern}(?![^\W_])", flags)
    return sum(len(regex.findall(normalise(text))) for text in texts)


def codes_in(texts: list[str]) -> set[str]:
    return {code for text in texts for code in CODE.findall(text)}


def well_formed(code: str) -> bool:
    """FR-21 and Appendix A, written from the SRS."""
    match = re.fullmatch(r"\{([A-Z]+)(?:_(\d+))?\}", code)
    if not match or match.group(1) not in V10_CATEGORIES:
        return False
    category, number = match.groups()
    if number is None:
        return category not in TWO_DIGIT_CATEGORIES  # unnumbered: denylist only
    return len(number) == (2 if category in TWO_DIGIT_CATEGORIES else 4)


# Review file -----------------------------------------------------------------------

REVIEW_COLUMNS = [
    "ID", "Category", "Methods", "Proposed code", "Value", "Occurrences", "Context",
    "Decision",
]  # fmt: skip


def read_review(path: Path) -> list[dict[str, object]]:
    """Rows of the review file; ``Needs decision`` says whether the Decision cell is
    coloured, that is, whether the row must be decided before the review is applied."""
    book = openpyxl.load_workbook(path)
    sheet = book["Review"]
    rows = list(sheet.iter_rows())
    assert [cell.value for cell in rows[0]] == REVIEW_COLUMNS
    decision = REVIEW_COLUMNS.index("Decision")
    return [
        {
            **dict(zip(REVIEW_COLUMNS, (cell.value for cell in row), strict=True)),
            "Needs decision": needs_decision(row[decision]),
        }
        for row in rows[1:]
    ]


def decide(
    path: Path,
    decisions: dict[str, str],
    additions: tuple[tuple[str, str], ...] = (),
    rest: str | None = "accept",
) -> None:
    """Fill in the Decision column by value, and the Add sheet, then save. A coloured
    decision cell left empty by ``decisions`` gets ``rest`` (by default ``accept``, as a
    person who accepts what they must decide); ``rest=None`` leaves it empty."""
    book = openpyxl.load_workbook(path)
    sheet = book["Review"]
    header = [cell.value for cell in sheet[1]]
    value_column = header.index("Value") + 1
    decision_column = header.index("Decision") + 1
    found = set()
    for row in range(2, sheet.max_row + 1):
        value = sheet.cell(row, value_column).value
        cell = sheet.cell(row, decision_column)
        if value in decisions:
            cell.value = decisions[value]
            found.add(value)
        elif rest is not None and cell.value is None and needs_decision(cell):
            cell.value = rest
    assert found == set(decisions), "a value to decide is not in the review file"
    add = book["Add"]
    for term, category in additions:
        add.append([term, category])
    book.save(path)
