# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Excel (.xlsx) packages (FR-53, SR-11).

:class:`ExcelPackage` turns the parts of a workbook that can hold text into
units: shared and inline strings (rich text is rebuilt over its runs, as in
Word), cached formula results, text inside formulas, dates stored as numbers,
sheet names, defined names, comments and their authors, headers and footers,
hyperlinks, data validation messages, table column names and document
properties. Hidden sheets, rows and columns are processed like the others.

Names that Excel uses as references are kept consistent: when a sheet or a
defined name is replaced, every formula, defined name and hyperlink that refers
to it is rewritten. Defined names and table names cannot hold braces, so they
take the code without its braces (``Liste_SPONSOR``).

Content that cannot be processed stops the run before any replacement (SR-11).
Messages never quote a value of the workbook.
"""

import datetime as dt
import posixpath
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

from lxml import etree
from openpyxl.utils import column_index_from_string, get_column_letter

from secretum.detect.columns import has_known_header
from secretum.io.ooxml import (
    PR,
    Package,
    Part,
    Span,
    Unit,
    UnsupportedContent,
    attribute_unit,
    remove_keeping_tail,
    segment_writer,
    segments_of,
    splice,
    text_unit,
)

__all__ = ["ExcelPackage", "UnsupportedContent", "formula_tokens", "is_date_format"]

S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
X14 = "http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"
TC = "http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
XM = "http://schemas.microsoft.com/office/excel/2006/main"
XDR = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"

_PREFIX = "application/vnd.openxmlformats-officedocument.spreadsheetml."
_WORKBOOK_TYPES = {"sheet.main+xml", "template.main+xml"}

_REFUSED_FOLDERS = {
    "xl/embeddings/": "an embedded object",
    "xl/charts/": "a chart",
    "xl/chartsheets/": "a chart sheet",
    "xl/dialogsheets/": "a dialog sheet",
    "xl/macrosheets/": "a macro sheet",
    "xl/pivotCache/": "a pivot table cache",
    "xl/pivotTables/": "a pivot table",
    "xl/externalLinks/": "a link to another workbook",
    "xl/connections.xml": "a data connection",
    "xl/queryTables/": "a query table",
    "xl/slicers/": "a slicer",
    "xl/slicerCaches/": "a slicer",
    "xl/timelines/": "a timeline",
    "xl/timelineCaches/": "a timeline",
    "xl/richData/": "rich data types",
    "xl/model/": "a data model",
    "xl/diagrams/": "a SmartArt graphic",
    "xl/ink/": "ink",
    "xl/activeX/": "an ActiveX control",
    "xl/ctrlProps/": "a form control",
}
_REFUSED_CONTENT_TYPES = {
    "application/inkml+xml": "ink",
    "application/vnd.ms-office.vbaProject": "macros",
    "application/vnd.openxmlformats-officedocument.oleObject": "an embedded object",
}
_REFUSED_RELATIONSHIPS = {
    "oleObject": "an embedded object",
    "package": "an embedded object",
    "chart": "a chart",
    "diagramData": "a SmartArt graphic",
    "externalLink": "a link to another workbook",
    "pivotCacheDefinition": "a pivot table cache",
    "pivotTable": "a pivot table",
    "connections": "a data connection",
    "queryTable": "a query table",
    "control": "an ActiveX control",
    "vbaProject": "macros",
}

_BUILTIN_DATE_FORMATS = frozenset({14, 15, 16, 17, 22, 27, 28, 29, 30, 31, 36, *range(50, 59)})
_IDENTIFIER_START = re.compile(r"[A-Za-z_\\À-￿]")
_IDENTIFIER = re.compile(r"[\w.\\À-￿]*")
_SHEET_NAME_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")
_CODE_BRACES = re.compile(r"[{}]")
_HEADER_FOOTER = {
    "oddHeader": "header",
    "evenHeader": "header",
    "firstHeader": "header",
    "oddFooter": "footer",
    "evenFooter": "footer",
    "firstFooter": "footer",
}
_FORMULA_TAGS = {
    f"{{{S}}}f",
    f"{{{S}}}formula",
    f"{{{S}}}formula1",
    f"{{{S}}}formula2",
    f"{{{XM}}}f",  # x14 extensions: conditional formats, data validation, sparklines
}
_FILTER_ATTRIBUTES = {"filter": "val", "customFilter": "val"}
_VALIDATION_ATTRIBUTES = ("prompt", "promptTitle", "error", "errorTitle")


def is_date_format(code: str) -> bool:
    """True if an Excel number format code displays a date.

    Elapsed times in brackets (``[h]:mm``, ``[mm]:ss``) are durations, not dates;
    other bracketed codes (locale, colour, condition) are ignored.
    """
    lowered = code.lower()
    duration = re.search(r"\[(?:h+|m+|s+)\]", re.sub(r'"[^"]*"', "", lowered)) is not None
    stripped = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', "", lowered)
    if "general" in stripped:
        return False
    has_time = duration or "h" in stripped or "s" in stripped
    return "d" in stripped or "y" in stripped or ("m" in stripped and not has_time)


@dataclass(frozen=True)
class Token:
    """A piece of a formula: a string literal, a sheet prefix or a name."""

    kind: str  # "string", "sheet" or "name"
    start: int
    end: int
    value: str


def formula_tokens(formula: str) -> Iterator[Token]:
    """String literals (content only), sheet prefixes (with ``!``) and names."""
    position = 0
    length = len(formula)
    while position < length:
        char = formula[position]
        if char == '"':
            end = position + 1
            while end < length and not (formula[end] == '"' and formula[end + 1 : end + 2] != '"'):
                end += 2 if formula[end] == '"' else 1
            yield Token("string", position + 1, end, formula[position + 1 : end])
            position = end + 1
        elif char == "'":
            end = position + 1
            while end < length and not (formula[end] == "'" and formula[end + 1 : end + 2] != "'"):
                end += 2 if formula[end] == "'" else 1
            name = formula[position + 1 : end].replace("''", "'")
            if formula[end + 1 : end + 2] == "!":
                yield Token("sheet", position, end + 2, name)
                position = end + 2
            else:
                position = end + 1
        elif _IDENTIFIER_START.match(char) and (
            position == 0 or not re.match(r"[\w.\\]", formula[position - 1])
        ):
            match = _IDENTIFIER.match(formula, position + 1)
            end = match.end() if match else position + 1
            name = formula[position:end]
            if formula[end : end + 1] == "!":
                yield Token("sheet", position, end + 1, name)
                position = end + 1
            else:
                if formula[end : end + 1] != "(":
                    yield Token("name", position, end, name)
                position = end
        else:
            position += 1


def _quote_sheet(name: str) -> str:
    return "'" + name.replace("'", "''") + "'!"


@dataclass
class _Formula:
    """A formula whose literals and references are rewritten when the package is written."""

    part: Part
    element: etree._Element
    attribute: str | None
    original: str
    literal_spans: dict[int, list[Span]] = field(default_factory=dict)


class ExcelPackage:
    """A .xlsx package read from bytes, its text units, and its rewritten bytes."""

    def __init__(self, data: bytes) -> None:
        self._package = Package(data, "Excel")
        self._package.refuse(
            _REFUSED_FOLDERS, _REFUSED_CONTENT_TYPES, _REFUSED_RELATIONSHIPS, "SR-11"
        )
        for name, content_type in self._package.content_types.items():
            if content_type.endswith("drawing+xml") and name.startswith("xl/drawings/"):
                if next(self._package.part(name).root.iter(f"{{{A}}}t"), None) is not None:
                    raise UnsupportedContent(
                        f"{self._package.refusal('text in a drawing shape', 'xl/drawings')} (SR-11)"
                    )
        self._package.drop_thumbnail()
        self._workbook = self._find("workbook", _WORKBOOK_TYPES)
        self._sheet_renames: dict[str, str] = {}
        self._name_renames: dict[str, str] = {}
        self._column_renamed = False
        self._formulas: list[_Formula] = []
        self._date_styles = self._read_date_styles()
        self._date1904 = self._read_date1904()

    # ----------------------------------------------------------------- reading

    def _find(self, what: str, suffixes: set[str]) -> str:
        for name, content_type in self._package.content_types.items():
            if content_type.startswith(_PREFIX) and content_type[len(_PREFIX) :] in suffixes:
                return name
        raise UnsupportedContent(f"the Excel package has no {what} part")

    def _parts_of_type(self, *suffixes: str) -> list[str]:
        return [
            name
            for name, content_type in self._package.content_types.items()
            if any(content_type.endswith(suffix) for suffix in suffixes)
        ]

    def _read_date1904(self) -> bool:
        root = self._package.part(self._workbook).root
        properties = root.find(f"{{{S}}}workbookPr")
        value = properties.get("date1904", "") if properties is not None else ""
        return value.lower() in ("1", "true")

    def _read_date_styles(self) -> set[int]:
        styles = self._parts_of_type("spreadsheetml.styles+xml")
        if not styles:
            return set()
        root = self._package.part(styles[0]).root
        custom = {
            int(element.get("numFmtId", "-1")): element.get("formatCode", "")
            for element in root.iter(f"{{{S}}}numFmt")
        }
        dates: set[int] = set()
        cell_xfs = root.find(f"{{{S}}}cellXfs")
        if cell_xfs is None:
            return dates
        for index, xf in enumerate(cell_xfs.iterfind(f"{{{S}}}xf")):
            format_id = int(xf.get("numFmtId", "0"))
            if format_id in _BUILTIN_DATE_FORMATS or (
                format_id in custom and is_date_format(custom[format_id])
            ):
                dates.add(index)
        return dates

    def _worksheets(self) -> list[tuple[str, etree._Element]]:
        """(part name, sheet element of the workbook) of each worksheet."""
        rels_name = self._workbook.rsplit("/", 1)[0] + "/_rels/workbook.xml.rels"
        targets: dict[str, str] = {}
        if rels_name in self._package.data:
            folder = self._workbook.rsplit("/", 1)[0]
            for relationship in self._package.part(rels_name).root.iter(f"{{{PR}}}Relationship"):
                target = relationship.get("Target", "")
                if target.startswith("/"):
                    path = target.lstrip("/")
                else:
                    path = posixpath.normpath(posixpath.join(folder, target))
                targets[relationship.get("Id", "")] = path
        sheets = []
        root = self._package.part(self._workbook).root
        for sheet in root.iter(f"{{{S}}}sheet"):
            path = targets.get(sheet.get(f"{{{R}}}id", ""), "")
            if path not in self._package.data:
                raise UnsupportedContent("a sheet of the workbook cannot be found (SR-11)")
            sheets.append((path, sheet))
        listed = {path for path, _ in sheets}
        if any(name not in listed for name in self._parts_of_type("spreadsheetml.worksheet+xml")):
            raise UnsupportedContent("the workbook holds a sheet that it does not list (SR-11)")
        return sheets

    # ------------------------------------------------------------------- units

    def units(self) -> list[Unit]:
        """Every piece of text of FR-53, in a fixed order."""
        package = self._package
        units: list[Unit] = []
        workbook = package.part(self._workbook)
        shared = self._parts_of_type("spreadsheetml.sharedStrings+xml")
        shared_texts: list[str] = []
        if shared:
            for item in package.part(shared[0]).root.iterfind(f"{{{S}}}si"):
                units.extend(_rich_units(package.part(shared[0]), item, "cells"))
                shared_texts.append(_plain(item))
        for _, sheet in self._worksheets():
            units.extend(self._sheet_name_unit(workbook, sheet))
        for defined in workbook.root.iter(f"{{{S}}}definedName"):
            units.extend(self._identifier_unit(workbook, defined, "name", "defined-names"))
            units.extend(self._formula_units(workbook, defined, None, "defined-names"))
        for path, _ in self._worksheets():
            units.extend(self._sheet_units(package.part(path), shared_texts))
        units.extend(_units_of(workbook, f"{{{S}}}fileSharing", "userName", "comment-author"))
        for name in package.data:
            if name in package.removed:
                continue
            content_type = package.content_types.get(name, "")
            common = package.common_units(name)
            if common is not None:
                units.extend(common)
            elif content_type == _PREFIX + "comments+xml":
                units.extend(_comment_units(package.part(name)))
            elif content_type.endswith("threadedcomments+xml"):
                part = package.part(name)
                for text in part.root.iter(f"{{{TC}}}text"):
                    units.extend(
                        _mention_safe(unit, text) for unit in text_unit(part, "comments", text)
                    )
            elif content_type.endswith("person+xml"):
                part = package.part(name)
                for person in part.root.iter(f"{{{TC}}}person"):
                    units.extend(attribute_unit(part, "comment-author", person, "displayName"))
                    units.extend(attribute_unit(part, "comment-author", person, "userId"))
            elif content_type == _PREFIX + "table+xml":
                units.extend(self._table_units(package.part(name)))
            elif content_type.endswith("drawing+xml") and name.startswith("xl/drawings/"):
                part = package.part(name)
                for element in part.root.iter(f"{{{XDR}}}cNvPr"):
                    for attribute in ("name", "descr", "title"):
                        units.extend(attribute_unit(part, "alt-text", element, attribute))
        return units

    def _sheet_name_unit(self, part: Part, sheet: etree._Element) -> list[Unit]:
        """The sheet name. A name that would be invalid once replaced stops the run;
        the transformed workbook is then never written."""
        old = sheet.get("name", "")

        def apply(spans: Sequence[Span]) -> None:
            new = splice(old, spans)
            if len(new) > 31:
                raise UnsupportedContent(
                    "a sheet name would be longer than 31 characters once replaced; "
                    "shorten the sheet name and run again (SR-11)"
                )
            if _SHEET_NAME_FORBIDDEN.search(new):
                raise UnsupportedContent(
                    "a sheet name would hold a character that Excel forbids once replaced (SR-11)"
                )
            sheet.set("name", new)
            self._sheet_renames[old] = new
            part.dirty = True

        return [Unit("sheet-name", old, apply)] if old.strip() else []

    def _identifier_unit(
        self, part: Part, element: etree._Element, attribute: str, label: str
    ) -> list[Unit]:
        old = element.get(attribute, "")

        def apply(spans: Sequence[Span]) -> None:
            new = splice(old, [(s, e, _CODE_BRACES.sub("", code)) for s, e, code in spans])
            element.set(attribute, new)
            self._name_renames[old.casefold()] = new
            part.dirty = True

        # Underscores often join words in names: read as spaces (same length).
        return [Unit(label, old.replace("_", " "), apply)] if old.strip() else []

    def _formula_units(
        self, part: Part, element: etree._Element, attribute: str | None, label: str
    ) -> list[Unit]:
        original = element.get(attribute, "") if attribute else (element.text or "")
        if not original:
            return []
        formula = _Formula(part, element, attribute, original)
        self._formulas.append(formula)
        units: list[Unit] = []
        for index, token in enumerate(formula_tokens(original)):
            if token.kind == "string" and token.value.strip():
                units.append(Unit(label, token.value, _literal_writer(formula, index)))
        return units

    def _sheet_units(self, part: Part, shared_texts: list[str]) -> list[Unit]:
        units: list[Unit] = []
        root = part.root
        headers: dict[str, str] = {}
        merged = _merged_headers(root)
        value_tag, formula_tag = f"{{{S}}}v", f"{{{S}}}f"
        for cell in root.iter(f"{{{S}}}c"):
            reference = cell.get("r", "")
            column = reference.rstrip("0123456789")
            row = reference[len(column) :]
            if not column.isalpha():  # not a plain reference
                column, row = re.sub(r"\d", "", reference), re.sub(r"\D", "", reference)
            header = headers.get(column) if row != "1" else None
            cell_type = cell.get("t", "n")
            value = formula = None
            for child in cell:  # one pass: a table has millions of cells (TR-03)
                if child.tag == value_tag and value is None:
                    value = child
                elif child.tag == formula_tag and formula is None:
                    formula = child
            if row == "1":
                text = _cell_text(cell, shared_texts)
                headers[column] = headers.get(column, "") if not text.strip() else text
                if column in merged and has_known_header(text):  # it covers them all
                    headers |= dict.fromkeys(merged[column], text)
            if cell_type == "inlineStr":
                inline = cell.find(f"{{{S}}}is")
                if inline is not None:
                    units.extend(_rich_units(part, inline, "cells", header))
            elif cell_type == "s":
                if has_known_header(header):
                    text = _cell_text(cell, shared_texts)
                    if text.strip():
                        units.append(
                            Unit("cells", text, _to_inline_writer(part, cell, text), header)
                        )
            elif cell_type in ("str", "d") and value is not None and value.text:
                if formula is not None:  # cached result: the formula stays
                    units.extend(_unit_with_column(text_unit(part, "formulas", value), header))
                else:
                    units.append(
                        Unit("cells", value.text, _to_inline_writer(part, cell, value.text), header)
                    )
            elif cell_type == "n" and value is not None and value.text and formula is None:
                shown = self._number_text(cell, value.text)
                if shown is not None:
                    units.append(Unit("cells", shown, _to_inline_writer(part, cell, shown), header))
            if formula is not None:
                units.extend(self._formula_units(part, formula, None, "formulas"))
        for element in root.iter(*_FORMULA_TAGS):
            if element.tag != f"{{{S}}}f":
                units.extend(self._formula_units(part, element, None, "formulas"))
        for local, label in _HEADER_FOOTER.items():
            for element in root.iter(f"{{{S}}}{local}"):
                units.extend(_header_footer_unit(part, label, element))
        for link in root.iter(f"{{{S}}}hyperlink"):
            units.extend(attribute_unit(part, "hyperlink", link, "display"))
            units.extend(attribute_unit(part, "hyperlink", link, "tooltip"))
            units.extend(self._formula_location(part, link))
        for validation in root.iter(f"{{{S}}}dataValidation", f"{{{X14}}}dataValidation"):
            for attribute in _VALIDATION_ATTRIBUTES:
                units.extend(attribute_unit(part, "cells", validation, attribute))
        units.extend(_filter_units(part))
        for rule in root.iter(f"{{{S}}}cfRule", f"{{{X14}}}cfRule"):
            units.extend(attribute_unit(part, "cells", rule, "text"))
        return units

    def _formula_location(self, part: Part, link: etree._Element) -> list[Unit]:
        if link.get("location"):
            self._formulas.append(_Formula(part, link, "location", link.get("location", "")))
        return []

    def _number_text(self, cell: etree._Element, raw: str) -> str | None:
        """The text that a number cell shows: a date for date formats, else the number."""
        try:
            number = float(raw)
        except ValueError:
            return None
        style = int(cell.get("s", "0") or "0")
        if style not in self._date_styles:
            return raw
        return _render_date(number, self._date1904)

    def _table_units(self, part: Part) -> list[Unit]:
        units: list[Unit] = []
        root = part.root
        units.extend(self._identifier_unit(part, root, "name", "cells"))
        units.extend(self._identifier_unit(part, root, "displayName", "cells"))
        for column in root.iter(f"{{{S}}}tableColumn"):
            old = column.get("name", "")
            if not old.strip():
                continue

            def apply(spans: Sequence[Span], column: etree._Element = column) -> None:
                column.set("name", splice(column.get("name", ""), spans))
                self._column_renamed = True
                part.dirty = True

            units.append(Unit("cells", old, apply))
            units.extend(attribute_unit(part, "cells", column, "totalsRowLabel"))
            for tag in ("calculatedColumnFormula", "totalsRowFormula"):
                for element in column.iterfind(f"{{{S}}}{tag}"):
                    units.extend(self._formula_units(part, element, None, "formulas"))
        units.extend(_filter_units(part))
        return units

    # ----------------------------------------------------------------- writing

    def _rewrite_formulas(self) -> None:
        sheets = {old.casefold(): new for old, new in self._sheet_renames.items()}
        for formula in self._formulas:
            original = formula.original
            pieces: list[str] = []
            position = 0
            changed = False
            for index, token in enumerate(formula_tokens(original)):
                replacement: str | None = None
                if token.kind == "string" and index in formula.literal_spans:
                    # The token is the raw text between the quotes (inner quotes still
                    # doubled); codes hold no quote, so nothing is escaped again.
                    replacement = splice(token.value, formula.literal_spans[index])
                elif token.kind == "sheet" and token.value.casefold() in sheets:
                    replacement = _quote_sheet(sheets[token.value.casefold()])
                elif token.kind == "name" and token.value.casefold() in self._name_renames:
                    replacement = self._name_renames[token.value.casefold()]
                if replacement is not None:
                    pieces.append(original[position : token.start])
                    pieces.append(replacement)
                    position = token.end
                    changed = True
            if self._column_renamed and "[" in original:
                raise UnsupportedContent(
                    "a table column used in formulas would be renamed; "
                    "Secretum cannot rewrite structured references (SR-11)"
                )
            if not changed:
                continue
            pieces.append(original[position:])
            text = "".join(pieces)
            if formula.attribute is None:
                formula.element.text = text
            else:
                formula.element.set(formula.attribute, text)
            formula.part.dirty = True

    def _clear_unused_shared_strings(self) -> None:
        """A shared string that no cell uses any more keeps no text (rule 4).

        A cell whose value was replaced is written as an inline string; the shared
        string it used may then be used by no cell, and is emptied.
        """
        shared = self._parts_of_type("spreadsheetml.sharedStrings+xml")
        if not shared:
            return
        used: set[int] = set()
        for path, _ in self._worksheets():
            for cell in self._package.part(path).root.iter(f"{{{S}}}c"):
                value = cell.find(f"{{{S}}}v")
                if cell.get("t") == "s" and value is not None and value.text:
                    try:
                        used.add(int(value.text))
                    except ValueError:
                        raise UnsupportedContent(
                            "a cell refers to a shared string that does not exist (SR-11)"
                        ) from None
        part = self._package.part(shared[0])
        for index, item in enumerate(part.root.iterfind(f"{{{S}}}si")):
            if index in used:
                continue
            for element, text, _ in _rich_items(item):
                if text:
                    element.text = ""
                    part.dirty = True
            for phonetic in item.iterfind(f"{{{S}}}rPh"):
                item.remove(phonetic)
                part.dirty = True

    def to_bytes(self) -> bytes:
        """The package with changed parts rewritten and the others copied unchanged."""
        self._rewrite_formulas()
        self._clear_unused_shared_strings()
        return self._package.to_bytes()


# ---------------------------------------------------------------- helpers


_MERGED_HEADER = re.compile(r"([A-Z]+)1:([A-Z]+)\d+")


def _merged_headers(root: etree._Element) -> dict[str, list[str]]:
    """The other columns covered by each merged cell of the first row, by its first column."""
    merged: dict[str, list[str]] = {}
    for element in root.iterfind(f"{{{S}}}mergeCells/{{{S}}}mergeCell"):
        match = _MERGED_HEADER.fullmatch(element.get("ref", "").replace("$", ""))
        if match is not None:
            first, last = (column_index_from_string(name) for name in match.groups())
            merged[match[1]] = [get_column_letter(n) for n in range(first + 1, last + 1)]
    return merged


def _unit_with_column(units: list[Unit], column: str | None) -> list[Unit]:
    for unit in units:
        unit.column = column
    return units


def _literal_writer(formula: _Formula, index: int) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        formula.literal_spans[index] = list(spans)

    return apply


def _rich_items(item: etree._Element) -> list[tuple[etree._Element, str, bool]]:
    """Text elements of a shared or inline string, phonetic runs excluded."""
    items: list[tuple[etree._Element, str, bool]] = []
    for child in item:
        if child.tag == f"{{{S}}}t":
            items.append((child, child.text or "", False))
        elif child.tag == f"{{{S}}}r":
            for text in child.iterfind(f"{{{S}}}t"):
                items.append((text, text.text or "", False))
    return items


def _plain(item: etree._Element) -> str:
    return "".join(text for _, text, _ in _rich_items(item))


def _rich_units(
    part: Part, item: etree._Element, label: str, column: str | None = None
) -> list[Unit]:
    units: list[Unit] = []
    text, segments = segments_of(_rich_items(item))
    if text.strip():
        units.append(Unit(label, text, segment_writer(part, segments), column))
    for phonetic in item.iterfind(f"{{{S}}}rPh"):
        for element in phonetic.iterfind(f"{{{S}}}t"):
            units.extend(text_unit(part, label, element))
    return units


def _cell_text(cell: etree._Element, shared_texts: list[str]) -> str:
    cell_type = cell.get("t", "n")
    if cell_type == "inlineStr":
        inline = cell.find(f"{{{S}}}is")
        return _plain(inline) if inline is not None else ""
    value = cell.find(f"{{{S}}}v")
    if value is None or value.text is None:
        return ""
    if cell_type == "s":
        try:
            return shared_texts[int(value.text)]
        except (ValueError, IndexError):
            raise UnsupportedContent("a cell refers to a missing shared string (SR-11)") from None
    return value.text


def _to_inline_writer(
    part: Part, cell: etree._Element, text: str
) -> Callable[[Sequence[Span]], None]:
    """Write a replaced value as an inline string; the cell keeps its style."""

    def apply(spans: Sequence[Span]) -> None:
        for child in list(cell):
            if child.tag in (f"{{{S}}}v", f"{{{S}}}is", f"{{{S}}}f"):
                remove_keeping_tail(child)
        cell.set("t", "inlineStr")
        inline = etree.Element(f"{{{S}}}is")
        extension = cell.find(f"{{{S}}}extLst")
        if extension is not None:
            extension.addprevious(inline)  # schema order: f, v, is, extLst
        else:
            cell.append(inline)
        element = etree.SubElement(inline, f"{{{S}}}t")
        element.text = splice(text, spans)
        element.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        part.dirty = True

    return apply


def _render_date(serial: float, date1904: bool) -> str | None:
    """DD/MM/YYYY (and HH:MM if the time is not midnight) of an Excel date serial."""
    if serial < 0 or serial > 2_958_465:
        return None
    if date1904:
        base = dt.datetime(1904, 1, 1)
    elif serial < 61:
        base = dt.datetime(1899, 12, 31)  # before Excel's 29 February 1900
    else:
        base = dt.datetime(1899, 12, 30)
    moment = base + dt.timedelta(days=serial)
    minutes = round((serial - int(serial)) * 24 * 60)
    if minutes == 0 or minutes == 24 * 60:
        return moment.strftime("%d/%m/%Y")
    return moment.strftime("%d/%m/%Y %H:%M")


# Codes of Excel headers and footers: font ("&\"Arial,Bold\""), size ("&12"),
# colour ("&KFF0000" or theme "&K01+000") and one-letter codes ("&C", "&P").
_HEADER_FOOTER_CODE = re.compile(r'&(?:"[^"]*"|K(?:[0-9A-Fa-f]{6}|\d{2}[+-]\d{3})|\d+|[A-Za-z])')


def _header_footer_unit(part: Part, label: str, element: etree._Element) -> list[Unit]:
    """Header or footer text, with its formatting codes (``&C``, ``&"Arial,Bold"``,
    ``&12``) read as spaces so that they do not stick to the next word."""
    original = element.text or ""
    if not original.strip():
        return []
    shown = _HEADER_FOOTER_CODE.sub(lambda match: " " * len(match.group()), original)

    def apply(spans: Sequence[Span]) -> None:
        element.text = splice(element.text or "", spans)
        part.dirty = True

    return [Unit(label, shown, apply)]


def _comment_units(part: Part) -> list[Unit]:
    units: list[Unit] = []
    for author in part.root.iter(f"{{{S}}}author"):
        units.extend(text_unit(part, "comment-author", author))
    for text in part.root.iter(f"{{{S}}}text"):
        units.extend(_rich_units(part, text, "comments"))
    return units


def _filter_units(part: Part) -> list[Unit]:
    """Values of AutoFilter criteria, which Excel keeps in the sheet or table."""
    units: list[Unit] = []
    for local, attribute in _FILTER_ATTRIBUTES.items():
        for element in part.root.iter(f"{{{S}}}{local}"):
            units.extend(attribute_unit(part, "cells", element, attribute))
    return units


def _units_of(part: Part, tag: str, attribute: str, label: str) -> list[Unit]:
    units: list[Unit] = []
    for element in part.root.iter(tag):
        units.extend(attribute_unit(part, label, element, attribute))
    return units


def _mention_safe(unit: Unit, text: etree._Element) -> Unit:
    """A threaded comment's mentions give positions in its text; once the text is
    replaced they would point at the wrong characters, so they are removed (the
    mentioned person stays in the person list, itself replaced)."""
    apply_text = unit.apply

    def apply(spans: Sequence[Span]) -> None:
        apply_text(spans)
        comment = text.getparent()
        if comment is not None:
            for mentions in comment.iterfind(f"{{{TC}}}mentions"):
                comment.remove(mentions)

    return Unit(unit.part, unit.text, apply, unit.column)
