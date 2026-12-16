# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Word (.docx) packages (FR-50, FR-51, FR-52).

A Word file is a zip package of XML parts. :class:`WordPackage` turns the parts
that can hold text into units; each unit carries a function that writes its
replacements back in place. Parts that are not changed are copied byte for byte.

Word splits a word or a code into several runs (``w:r``): formatting, spell
checking, revision marks. The text of each paragraph is therefore rebuilt from
its runs with a table of positions; detection runs on the rebuilt text, and each
replacement is spread over the runs it covers: the code goes into the first run,
which keeps its formatting, and the covered text of the other runs is removed
(FR-51). Paragraphs are never rewritten as a whole.

Messages never quote a value of the document.
"""

import io
import posixpath
import re
import zipfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

from lxml import etree

__all__ = ["Span", "UnsupportedContent", "WordPackage", "WordUnit"]

Span = tuple[int, int, str]
"""A replacement: the span ``[start, end)`` of a unit's text, and its code."""

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
V = "urn:schemas-microsoft-com:vml"
O = "urn:schemas-microsoft-com:office:office"  # noqa: E741
XML = "http://www.w3.org/XML/1998/namespace"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DCTERMS = "http://purl.org/dc/terms/"
EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"

STRICT = "http://purl.oclc.org/ooxml/"
"""Namespaces of Strict Open XML start with this; such files are refused."""
REL_TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
_PROPERTY_RELATIONSHIPS = {
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties": "core",
    REL_TYPES + "extended-properties": "app",
    REL_TYPES + "custom-properties": "custom",
}
_STORY_RELATIONSHIPS = {
    "officeDocument",
    "header",
    "footer",
    "footnotes",
    "endnotes",
    "comments",
    "glossaryDocument",
}
"""Relationships whose target must be a recognised story part."""

MAX_MEMBERS = 10_000
MAX_UNCOMPRESSED = 512 * 1024 * 1024
"""Limits against malformed or hostile packages (zip bombs)."""

_STORY_TYPES = {
    "document.main+xml": "body",
    "template.main+xml": "body",
    "header+xml": "header",
    "footer+xml": "footer",
    "footnotes+xml": "footnotes",
    "endnotes+xml": "endnotes",
    "comments+xml": "comments",
    "document.glossary+xml": "glossary",
}
"""WordprocessingML content types (after ``...wordprocessingml.``) holding paragraphs."""

_REFUSED_FOLDERS = {
    "word/embeddings/": "an embedded object",
    "word/charts/": "a chart",
    "word/diagrams/": "a SmartArt graphic",
    "word/ink/": "ink",
    "word/fonts/": "an embedded font",
    "word/activeX/": "an ActiveX control",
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
    "aFChunk": "imported content (alternative format chunk)",
    "font": "an embedded font",
    "control": "an ActiveX control",
    "vbaProject": "macros",
}
_THUMBNAIL_RELATIONSHIP = (
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"
)
_CORE_SKIPPED = {
    f"{{{DCTERMS}}}created",
    f"{{{DCTERMS}}}modified",
    f"{{{CP}}}lastPrinted",
    f"{{{CP}}}revision",
}
_APP_TEXT = {"Company", "Manager", "HyperlinkBase", "Template"}
_VT_STRINGS = {f"{{{VT}}}{name}" for name in ("lpwstr", "lpstr", "bstr")}

_TEXT = {f"{{{W}}}t", f"{{{W}}}delText", f"{{{M}}}t"}
_INSTR = {f"{{{W}}}instrText", f"{{{W}}}delInstrText"}
_VIRTUAL = {
    f"{{{W}}}tab": "\t",
    f"{{{W}}}ptab": "\t",
    f"{{{W}}}br": "\n",
    f"{{{W}}}cr": "\n",
    f"{{{W}}}noBreakHyphen": "‑",
    f"{{{W}}}softHyphen": "­",
}
_DELETED = {f"{{{W}}}del", f"{{{W}}}moveFrom"}
_SKIPPED = {f"{{{W}}}pPr", f"{{{W}}}rPr", f"{{{W}}}txbxContent", f"{{{W}}}p"}
_STYLE_PARTS = {"styles+xml", "stylesWithEffects+xml"}
_SDT_ATTRIBUTES = {
    "listItem": ("displayText", "value"),
    "alias": ("val",),
    "tag": ("val",),
}
_FORM_FIELD_ATTRIBUTES = {"default", "listEntry", "helpText", "statusText"}
_DRAWING_NAMES = {"docPr", "cNvPr"}
_DRAWING_ATTRIBUTES = ("name", "descr", "title")


class UnsupportedContent(Exception):
    """The Word file holds content that Secretum cannot process (FR-52).

    The message names the kind of content and the folder of the package, never a
    value of the document.
    """


@dataclass
class WordUnit:
    """A piece of text of the package and the function that writes it back."""

    part: str
    text: str
    apply: Callable[[Sequence[Span]], None] = field(repr=False)
    column: str | None = None
    label: str | None = None


@dataclass
class _Segment:
    element: etree._Element
    start: int
    end: int
    virtual: bool


def _parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
        remove_blank_text=False,
        strip_cdata=False,
    )


def _splice(text: str, spans: Sequence[Span]) -> str:
    pieces: list[str] = []
    position = 0
    for start, end, code in sorted(spans):
        if start < position or end > len(text):
            raise ValueError("spans must be disjoint and inside the text")
        pieces.append(text[position:start])
        pieces.append(code)
        position = end
    pieces.append(text[position:])
    return "".join(pieces)


def _remove_keeping_tail(element: etree._Element) -> None:
    parent = element.getparent()
    if parent is None:
        return
    if element.tail:
        previous = element.getprevious()
        if previous is not None:
            previous.tail = (previous.tail or "") + element.tail
        else:
            parent.text = (parent.text or "") + element.tail
    parent.remove(element)


class _Part:
    """A parsed XML part of the package."""

    def __init__(self, name: str, data: bytes) -> None:
        self.name = name
        try:
            self.tree = etree.parse(io.BytesIO(data), _parser())
        except etree.XMLSyntaxError:
            raise UnsupportedContent("a part of the Word file is not well-formed XML") from None
        doctype: str = getattr(self.tree.docinfo, "doctype", "")
        if doctype:
            raise UnsupportedContent("a part of the Word file declares a document type")
        self.dirty = False

    def to_bytes(self) -> bytes:
        standalone = self.tree.docinfo.standalone
        if standalone is None:
            data = etree.tostring(self.tree, xml_declaration=True, encoding="UTF-8")
        else:
            data = etree.tostring(
                self.tree, xml_declaration=True, encoding="UTF-8", standalone=bool(standalone)
            )
        if not isinstance(data, bytes):
            raise TypeError("expected bytes")
        return data


class WordPackage:
    """A .docx package read from bytes, its text units, and its rewritten bytes."""

    def __init__(self, data: bytes) -> None:
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
            infos = archive.infolist()
        except (zipfile.BadZipFile, OSError):
            raise UnsupportedContent("the Word file is not a valid package") from None
        names = [info.filename for info in infos]
        if len(infos) > MAX_MEMBERS or len(set(names)) != len(names):
            raise UnsupportedContent("the Word package has too many or duplicate parts")
        if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED:
            raise UnsupportedContent("the Word package is too large once uncompressed")
        if any(info.flag_bits & 0x1 for info in infos):
            raise UnsupportedContent("the Word package is encrypted")
        self._infos = infos
        try:
            self._data = {info.filename: archive.read(info) for info in infos}
        except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
            raise UnsupportedContent("the Word package cannot be read") from None
        self._parts: dict[str, _Part] = {}
        self._removed: set[str] = set()
        self._content_types = self._read_content_types()
        self._refuse_unsupported()
        self._check_stories()
        self._properties = self._property_parts()
        self._drop_thumbnail()

    # ----------------------------------------------------------------- reading

    def _part(self, name: str) -> _Part:
        part = self._parts.get(name)
        if part is None:
            part = _Part(name, self._data[name])
            self._parts[name] = part
        return part

    def _read_content_types(self) -> dict[str, str]:
        if "[Content_Types].xml" not in self._data:
            raise UnsupportedContent("the Word package has no content types")
        root = self._part("[Content_Types].xml").tree.getroot()
        defaults = {
            element.get("Extension", "").lower(): element.get("ContentType", "")
            for element in root.iter(f"{{{CT}}}Default")
        }
        overrides = {
            element.get("PartName", "").lstrip("/"): element.get("ContentType", "")
            for element in root.iter(f"{{{CT}}}Override")
        }
        types: dict[str, str] = {}
        for name in self._data:
            extension = posixpath.splitext(name)[1].lstrip(".").lower()
            types[name] = overrides.get(name, defaults.get(extension, ""))
        return types

    def _relationship_parts(self) -> list[str]:
        return [name for name in self._data if name.endswith(".rels")]

    def _refuse_unsupported(self) -> None:
        """FR-52: stop before any replacement; name the kind of content only."""
        for name, content_type in self._content_types.items():
            for folder, kind in _REFUSED_FOLDERS.items():
                if name.startswith(folder):
                    raise UnsupportedContent(_refusal(kind, folder.rstrip("/")))
            kind_by_type = _REFUSED_CONTENT_TYPES.get(content_type)
            if kind_by_type is not None or name.lower().endswith("vbaproject.bin"):
                kind = kind_by_type or "macros"
                raise UnsupportedContent(_refusal(kind, "package"))
        for rels in self._relationship_parts():
            for relationship in self._part(rels).tree.getroot().iter(f"{{{PR}}}Relationship"):
                kind_name = relationship.get("Type", "").rsplit("/", 1)[-1]
                refused = _REFUSED_RELATIONSHIPS.get(kind_name)
                if refused is not None:
                    raise UnsupportedContent(_refusal(refused, "package"))
        for name, label in self._story_parts():
            root = self._part(name).tree.getroot()
            for tag, kind in (
                (f"{{{O}}}OLEObject", "an embedded object"),
                (f"{{{W}}}altChunk", "imported content (alternative format chunk)"),
                (f"{{{W}}}control", "an ActiveX control"),
            ):
                if next(root.iter(tag), None) is not None:
                    raise UnsupportedContent(_refusal(kind, label))

    def _relationships(self) -> Iterator[tuple[str, etree._Element, str]]:
        """(relationships part, relationship, resolved internal target)."""
        for rels in self._relationship_parts():
            source_folder = posixpath.dirname(posixpath.dirname(rels))
            for relationship in self._part(rels).tree.getroot().iter(f"{{{PR}}}Relationship"):
                if relationship.get("TargetMode") == "External":
                    continue
                target = relationship.get("Target", "")
                if target.startswith("/"):
                    resolved = target.lstrip("/")
                else:
                    resolved = posixpath.normpath(posixpath.join(source_folder, target))
                yield rels, relationship, resolved

    def _check_stories(self) -> None:
        """Refuse a package whose text would not all be found (fail safe).

        The main document and every header, footer, footnotes, endnotes, comments
        or glossary part shall be a recognised WordprocessingML story; Strict Open
        XML (other namespaces) is refused.
        """
        stories = dict(self._story_parts())
        main_found = False
        for rels in self._relationship_parts():
            for relationship in self._part(rels).tree.getroot().iter(f"{{{PR}}}Relationship"):
                if relationship.get("Type", "").startswith(STRICT):
                    raise UnsupportedContent(_STRICT_MESSAGE)
        for rels, relationship, target in self._relationships():
            kind = relationship.get("Type", "").rsplit("/", 1)[-1]
            if kind not in _STORY_RELATIONSHIPS:
                continue
            if kind == "officeDocument" and rels == "_rels/.rels":
                main_found = True
            if target in self._data and target not in stories:
                raise UnsupportedContent(_UNKNOWN_STORY_MESSAGE)
        if not main_found:
            raise UnsupportedContent("the Word package has no main document")
        for name in stories:
            namespace = etree.QName(self._part(name).tree.getroot()).namespace or ""
            if namespace.startswith(STRICT):
                raise UnsupportedContent(_STRICT_MESSAGE)
            if namespace != W:
                raise UnsupportedContent(
                    "a part of the Word file that holds text is not recognised"
                )

    def _property_parts(self) -> dict[str, str]:
        """Property parts found through the package relationships, and the usual names."""
        found = {"docProps/core.xml": "core", "docProps/app.xml": "app"}
        found["docProps/custom.xml"] = "custom"
        for rels, relationship, target in self._relationships():
            kind = _PROPERTY_RELATIONSHIPS.get(relationship.get("Type", ""))
            if kind is not None and rels == "_rels/.rels" and target in self._data:
                found[target] = kind
        return {name: kind for name, kind in found.items() if name in self._data}

    def _drop_thumbnail(self) -> None:
        """The thumbnail is a picture of the first page: it is removed, not kept."""
        if "_rels/.rels" not in self._data:
            return
        rels = self._part("_rels/.rels")
        for relationship in list(rels.tree.getroot().iter(f"{{{PR}}}Relationship")):
            if relationship.get("Type") == _THUMBNAIL_RELATIONSHIP:
                target = relationship.get("Target", "").lstrip("/")
                _remove_keeping_tail(relationship)
                rels.dirty = True
                if target in self._data:
                    self._removed.add(target)
                self._drop_override(target)

    def _drop_override(self, target: str) -> None:
        """Keep the content types in step with the package: no entry for a removed part."""
        types = self._part("[Content_Types].xml")
        name = "/" + posixpath.normpath(target).lstrip("/")
        for override in list(types.tree.getroot().iter(f"{{{CT}}}Override")):
            if override.get("PartName", "").lower() == name.lower():
                _remove_keeping_tail(override)
                types.dirty = True

    def _story_parts(self) -> Iterator[tuple[str, str]]:
        prefix = "application/vnd.openxmlformats-officedocument.wordprocessingml."
        for name, content_type in self._content_types.items():
            if content_type.startswith(prefix):
                label = _STORY_TYPES.get(content_type[len(prefix) :])
                if label is not None:
                    yield name, label

    # ------------------------------------------------------------------- units

    def units(self) -> list[WordUnit]:
        """Every piece of text of FR-50, in package order."""
        units: list[WordUnit] = []
        stories = dict(self._story_parts())
        for name in self._data:
            if name in self._removed:
                continue
            if name in stories:
                part = self._part(name)
                units.extend(_paragraph_units(part, stories[name]))
                units.extend(_attribute_units(part))
            elif name.endswith(".rels"):
                units.extend(_relationship_units(self._part(name)))
            elif self._properties.get(name) == "core":
                units.extend(_core_units(self._part(name)))
            elif self._properties.get(name) == "app":
                units.extend(_app_units(self._part(name)))
            elif self._properties.get(name) == "custom":
                units.extend(_custom_units(self._part(name)))
            elif self._style_part(name):
                units.extend(_style_units(self._part(name)))
            elif name.startswith("word/") and name.endswith(".xml") and "people" in name:
                units.extend(_attribute_units(self._part(name)))
            elif name == "word/settings.xml":
                units.extend(_settings_units(self._part(name)))
            elif (
                name.startswith("customXml/item")
                and name.endswith(".xml")
                and "itemProps" not in name
            ):
                units.extend(_leaf_text_units(self._part(name), "custom-xml"))
        return units

    def _style_part(self, name: str) -> bool:
        prefix = "application/vnd.openxmlformats-officedocument.wordprocessingml."
        content_type = self._content_types.get(name, "")
        return content_type.startswith(prefix) and content_type[len(prefix) :] in _STYLE_PARTS

    # ----------------------------------------------------------------- writing

    def to_bytes(self) -> bytes:
        """The package with changed parts rewritten and the others copied unchanged."""
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for info in self._infos:
                if info.filename in self._removed:
                    continue
                part = self._parts.get(info.filename)
                data = part.to_bytes() if part is not None and part.dirty else None
                copy = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                copy.compress_type = info.compress_type
                copy.external_attr = info.external_attr
                copy.create_system = info.create_system
                archive.writestr(copy, data if data is not None else self._data[info.filename])
        return output.getvalue()


_UNKNOWN_STORY_MESSAGE = (
    "a part of the Word file that holds text is not recognised, so it could not be "
    "neutralised; save the file again in Word as a Word document (.docx) and run again"
)
_STRICT_MESSAGE = (
    "the Word file is saved as Strict Open XML, which Secretum cannot process; "
    "save it again in Word as a Word document (.docx) and run again"
)


def _refusal(kind: str, where: str) -> str:
    return (
        f"the Word file contains {kind} ({where}), which Secretum cannot process; "
        "remove it from the document and run again (FR-52)"
    )


# ---------------------------------------------------------------- paragraphs


def _paragraph_units(part: _Part, label: str) -> list[WordUnit]:
    units: list[WordUnit] = []
    for paragraph in part.tree.getroot().iter(f"{{{W}}}p"):
        in_textbox = any(
            ancestor.tag == f"{{{W}}}txbxContent" for ancestor in paragraph.iterancestors()
        )
        views: dict[str, list[tuple[etree._Element, str, bool]]] = {}
        _walk(paragraph, False, views)
        for view, items in views.items():
            segments: list[_Segment] = []
            pieces: list[str] = []
            position = 0
            for element, text, virtual in items:
                segments.append(_Segment(element, position, position + len(text), virtual))
                pieces.append(text)
                position += len(text)
            text = "".join(pieces)
            if not text.strip():
                continue
            if view == "deleted":
                unit_label = "tracked-deletion"
            elif view in ("field", "field-deleted"):
                unit_label = "field"
            else:
                unit_label = "textbox" if in_textbox else label
            column = column_header(paragraph) if view == "current" else None
            row_label = cell_label(paragraph) if view == "current" else None
            unit = WordUnit(unit_label, text, _segment_writer(part, segments), column, row_label)
            units.append(path_view(unit) if unit_label == "field" else unit)
    return units


def _content(element: etree._Element) -> etree._Element | None:
    """The children holder of a content control or custom XML element around cells or rows."""
    if element.tag == f"{{{W}}}sdt":
        return element.find(f"{{{W}}}sdtContent")
    return element if element.tag == f"{{{W}}}customXml" else None


def _row_cells(row: etree._Element) -> list[etree._Element]:
    """Cells of a table row in order, including cells inside row-level content controls."""
    cells: list[etree._Element] = []
    for child in row:
        if child.tag == f"{{{W}}}tc":
            cells.append(child)
        else:
            content = _content(child)
            if content is not None:
                cells += _row_cells(content)
    return cells


def _grid_positions(row: etree._Element) -> list[tuple[int, etree._Element]] | None:
    """(grid column, cell) of each cell of a row; None if the layout is unclear."""
    try:
        before = row.find(f"{{{W}}}trPr/{{{W}}}gridBefore")
        position = int(before.get(f"{{{W}}}val", "0")) if before is not None else 0
        positions: list[tuple[int, etree._Element]] = []
        for cell in _row_cells(row):
            positions.append((position, cell))
            span = cell.find(f"{{{W}}}tcPr/{{{W}}}gridSpan")
            position += int(span.get(f"{{{W}}}val", "1")) if span is not None else 1
    except ValueError:
        return None
    return positions


def _table_rows(table: etree._Element) -> list[etree._Element]:
    rows: list[etree._Element] = []
    for child in table:
        if child.tag == f"{{{W}}}tr":
            rows.append(child)
        else:
            content = _content(child)
            if content is not None:
                rows += _table_rows(content)
    return rows


def column_header(paragraph: etree._Element) -> str | None:
    """Text of the header cell above a paragraph in a table body cell (FR-69).

    The header row is the row marked as a repeated header row (``w:tblHeader``),
    else the first row. Cells are matched by grid column (``w:gridBefore`` and
    ``w:gridSpan`` counted, cells inside content controls included). In a
    two-column table without a marked header row, the first column is taken as
    labels (key/value layout) and gets no header. None whenever the layout is
    unclear: the cell is then treated as free text.
    """
    cell = next(paragraph.iterancestors(f"{{{W}}}tc"), None)
    if cell is None:
        return None
    row = next(cell.iterancestors(f"{{{W}}}tr"), None)
    table = next(row.iterancestors(f"{{{W}}}tbl"), None) if row is not None else None
    if row is None or table is None:
        return None
    rows = _table_rows(table)
    marked = [r for r in rows if r.find(f"{{{W}}}trPr/{{{W}}}tblHeader") is not None]
    header = marked[0] if marked else (rows[0] if rows else None)
    if header is None or row is header or row in marked:
        return None
    mine = _grid_positions(row)
    theirs = _grid_positions(header)
    if mine is None or theirs is None:
        return None
    position = next((p for p, c in mine if c is cell), None)
    if position is None:
        return None
    if not marked and position == 0 and len(theirs) == 2:
        return None  # key/value table: the first column holds labels
    for header_position, header_cell in theirs:
        if header_position == position:
            return _cell_text(header_cell)
    return None


def cell_label(paragraph: etree._Element) -> str | None:
    """In a two-column table without a marked header row, the label beside a value.

    Such a table may be a key/value table (``Initiales | MB``): the text of the
    first cell of the row is then the label of the second (FR-69). The first row
    counts too, since nothing marks it as a header. None in any other table, and
    for a cell of the first column.
    """
    cell = next(paragraph.iterancestors(f"{{{W}}}tc"), None)
    row = next(cell.iterancestors(f"{{{W}}}tr"), None) if cell is not None else None
    table = next(row.iterancestors(f"{{{W}}}tbl"), None) if row is not None else None
    if cell is None or row is None or table is None:
        return None
    rows = _table_rows(table)
    if any(r.find(f"{{{W}}}trPr/{{{W}}}tblHeader") is not None for r in rows):
        return None
    mine = _grid_positions(row)
    if mine is None or len(mine) != 2 or mine[1][1] is not cell or mine[0][0] != 0:
        return None
    return _cell_text(mine[0][1])


def _cell_text(cell: etree._Element) -> str:
    """Text of a cell, its paragraphs separated by a space ("Patient Initials")."""
    return " ".join(
        "".join(t.text or "" for t in p.iter(f"{{{W}}}t")) for p in cell.iter(f"{{{W}}}p")
    ).strip()


def _walk(
    element: etree._Element,
    deleted: bool,
    views: dict[str, list[tuple[etree._Element, str, bool]]],
) -> None:
    """Collect the text segments of a paragraph, without nested paragraphs."""
    for child in element:
        tag = child.tag
        if not isinstance(tag, str):
            continue  # comments and processing instructions
        if tag in _SKIPPED:
            continue
        if tag in _TEXT:
            view = "deleted" if deleted or tag == f"{{{W}}}delText" else "current"
            views.setdefault(view, []).append((child, child.text or "", False))
        elif tag in _INSTR:
            view = "field-deleted" if deleted or tag == f"{{{W}}}delInstrText" else "field"
            views.setdefault(view, []).append((child, child.text or "", False))
        elif tag in _VIRTUAL:
            view = "deleted" if deleted else "current"
            views.setdefault(view, []).append((child, _VIRTUAL[tag], True))
        else:
            _walk(child, deleted or tag in _DELETED, views)


def _segment_writer(part: _Part, segments: list[_Segment]) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        edits: dict[int, list[Span]] = {}
        removed: set[int] = set()
        for start, end, code in spans:
            placed = False
            for index, segment in enumerate(segments):
                if segment.end <= start or segment.start >= end:
                    continue
                if segment.virtual:
                    removed.add(index)
                    continue
                local = (
                    max(start, segment.start) - segment.start,
                    min(end, segment.end) - segment.start,
                    "" if placed else code,
                )
                edits.setdefault(index, []).append(local)
                placed = True
            if not placed:
                raise ValueError("a replacement covers no text of the paragraph")
        for index, local_spans in edits.items():
            element = segments[index].element
            element.text = _splice(element.text or "", local_spans)
            element.set(f"{{{XML}}}space", "preserve")
        for index in removed:
            _remove_keeping_tail(segments[index].element)
        part.dirty = True

    return apply


# ---------------------------------------------------------------- attributes


def _attribute_writer(
    part: _Part, element: etree._Element, name: str, also: Sequence[str] = ()
) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        value = _splice(element.get(name, ""), spans)
        element.set(name, value)
        for other in also:
            if element.get(other) is not None:
                element.set(other, value)  # e.g. a comment's initials follow its author
        part.dirty = True

    return apply


def _attribute_unit(
    part: _Part, label: str, element: etree._Element, name: str, also: Sequence[str] = ()
) -> list[WordUnit]:
    value = element.get(name)
    if value is None or not value.strip():
        return []
    return [WordUnit(label, value, _attribute_writer(part, element, name, also))]


def _attribute_units(part: _Part) -> list[WordUnit]:
    """Revision and comment authors, alternative text, field codes, tooltips."""
    units: list[WordUnit] = []
    author = f"{{{W}}}author"
    for element in part.tree.getroot().iter():
        if not isinstance(element.tag, str):
            continue
        local = etree.QName(element).localname
        namespace = etree.QName(element).namespace
        if element.get(author) is not None:
            label = "comment-author" if local == "comment" else "revision-author"
            units += _attribute_unit(part, label, element, author, (f"{{{W}}}initials",))
        if namespace == W15 and local == "person":
            units += _attribute_unit(part, "revision-author", element, f"{{{W15}}}author")
        if namespace == W15 and local == "presenceInfo":
            units += _attribute_unit(part, "revision-author", element, f"{{{W15}}}userId")
        if local in _DRAWING_NAMES:
            for name in _DRAWING_ATTRIBUTES:
                found = _attribute_unit(part, "alt-text", element, name)
                units += [path_view(u) for u in found] if name == "name" else found
        if namespace == V:
            units += _attribute_unit(part, "alt-text", element, "alt")
            units += _attribute_unit(part, "alt-text", element, f"{{{O}}}title")
            if local == "textpath":  # watermark text
                units += _attribute_unit(part, "watermark", element, "string")
        if namespace == W and local == "attr":  # smart tag property (name, address...)
            units += _attribute_unit(part, "smart-tag", element, f"{{{W}}}val")
        if namespace == W and local in _SDT_ATTRIBUTES:
            parent = element.getparent()
            in_sdt = parent is not None and etree.QName(parent).localname in (
                "sdtPr",
                "dropDownList",
                "comboBox",
            )
            if in_sdt:
                for name in _SDT_ATTRIBUTES[local]:
                    units += _attribute_unit(part, "content-control", element, f"{{{W}}}{name}")
        if namespace == W and local in _FORM_FIELD_ATTRIBUTES:
            if any(etree.QName(a).localname == "ffData" for a in element.iterancestors()):
                units += _attribute_unit(part, "form-field", element, f"{{{W}}}val")
        if namespace == W and local == "fldSimple":
            found = _attribute_unit(part, "field", element, f"{{{W}}}instr")
            units += [path_view(u) for u in found]
        if namespace == W and local == "hyperlink":
            units += _attribute_unit(part, "hyperlink", element, f"{{{W}}}tooltip")
    return units


def _relationship_units(part: _Part) -> list[WordUnit]:
    """External targets: hyperlinks, linked files, attached templates."""
    units: list[WordUnit] = []
    for relationship in part.tree.getroot().iter(f"{{{PR}}}Relationship"):
        if relationship.get("TargetMode") == "External":
            found = _attribute_unit(part, "hyperlink-target", relationship, "Target")
            units += [path_view(u) for u in found]
    return units


def _settings_units(part: _Part) -> list[WordUnit]:
    """Document variables."""
    units: list[WordUnit] = []
    for variable in part.tree.getroot().iter(f"{{{W}}}docVar"):
        units += _attribute_unit(part, "properties", variable, f"{{{W}}}val")
    return units


# ---------------------------------------------------------------- properties


def _text_writer(part: _Part, element: etree._Element) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        element.text = _splice(element.text or "", spans)
        part.dirty = True

    return apply


def _text_unit(part: _Part, label: str, element: etree._Element) -> list[WordUnit]:
    text = element.text
    if not text or not text.strip() or len(element):
        return []
    return [WordUnit(label, text, _text_writer(part, element))]


def _core_units(part: _Part) -> list[WordUnit]:
    units: list[WordUnit] = []
    for element in part.tree.getroot():
        if isinstance(element.tag, str) and element.tag not in _CORE_SKIPPED:
            units += _text_unit(part, "properties", element)
    return units


def _app_units(part: _Part) -> list[WordUnit]:
    units: list[WordUnit] = []
    root = part.tree.getroot()
    for element in root:
        if isinstance(element.tag, str) and etree.QName(element).localname in _APP_TEXT:
            found = _text_unit(part, "properties", element)
            path_like = etree.QName(element).localname in ("HyperlinkBase", "Template")
            units += [path_view(u) for u in found] if path_like else found
    for titles in root.iter(f"{{{EP}}}TitlesOfParts"):
        for element in titles.iter(*_VT_STRINGS):
            units += _text_unit(part, "properties", element)
    for links in root.iter(f"{{{EP}}}HLinks"):  # copies of the hyperlink targets
        for element in links.iter(*_VT_STRINGS):
            units += [path_view(u) for u in _text_unit(part, "properties", element)]
    return units


def _custom_units(part: _Part) -> list[WordUnit]:
    units: list[WordUnit] = []
    for element in part.tree.getroot().iter(*_VT_STRINGS):
        units += _text_unit(part, "properties", element)
    return units


def _leaf_text_units(part: _Part, label: str) -> list[WordUnit]:
    units: list[WordUnit] = []
    for element in part.tree.getroot().iter():
        if isinstance(element.tag, str):
            units += _text_unit(part, label, element)
    return units


def _style_units(part: _Part) -> list[WordUnit]:
    """Style names and aliases (shown in Word's Styles pane); style ids are kept."""
    units: list[WordUnit] = []
    for style in part.tree.getroot().iter(f"{{{W}}}style"):
        for tag in ("name", "aliases"):
            for element in style.iterfind(f"{{{W}}}{tag}"):
                units += _attribute_unit(part, "styles", element, f"{{{W}}}val")
    return units


# ---------------------------------------------------------------- path-like text

_PERCENT = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
_EMAIL_LIKE = re.compile(r"[\w.+-]*@[\w.-]+")


def _underscores_as_spaces(text: str) -> str:
    """Underscores read as spaces, except inside e-mail addresses (same length)."""
    kept = [(m.start(), m.end()) for m in _EMAIL_LIKE.finditer(text)]
    chars = list(text)
    for index, char in enumerate(chars):
        if char == "_" and not any(start <= index < end for start, end in kept):
            chars[index] = " "
    return "".join(chars)


def _percent_decoded(raw: str) -> tuple[str, list[int]] | None:
    """*raw* with %XX sequences decoded as UTF-8, and the raw start of each character.

    The list has one more entry, ``len(raw)``. None when nothing is encoded or the
    bytes are not UTF-8 (the text is then used as it is).
    """
    pieces: list[str] = []
    starts: list[int] = []
    position = 0
    for match in _PERCENT.finditer(raw):
        for offset in range(position, match.start()):
            pieces.append(raw[offset])
            starts.append(offset)
        encoded = bytes.fromhex(match.group(0).replace("%", ""))
        try:
            decoded = encoded.decode("utf-8")
        except UnicodeDecodeError:
            return None
        offset = match.start()
        for char in decoded:
            pieces.append(char)
            starts.append(offset)
            offset += 3 * len(char.encode("utf-8"))
        position = match.end()
    if not starts or position == 0:
        return None
    for offset in range(position, len(raw)):
        pieces.append(raw[offset])
        starts.append(offset)
    starts.append(len(raw))
    return "".join(pieces), starts


def path_view(unit: WordUnit) -> WordUnit:
    """A unit of path-like text (link targets, field codes, template and drawing names).

    Detection sees the text percent-decoded (``%20`` read as a space, ``%C3%A9``
    as ``é``) and with underscores read as spaces, as for file names (FR-62),
    except inside e-mail addresses;
    replacements are mapped back onto the stored text.
    """
    decoded = _percent_decoded(unit.text)
    if decoded is None:
        text, starts = unit.text, None
    else:
        text, starts = decoded
    spaced = _underscores_as_spaces(text)  # same length: positions stay valid
    if starts is None:
        if spaced == unit.text:
            return unit
        return WordUnit(unit.part, spaced, unit.apply)
    mapping = starts
    apply_raw = unit.apply

    def apply(spans: Sequence[Span]) -> None:
        apply_raw([(mapping[start], mapping[end], code) for start, end, code in spans])

    return WordUnit(unit.part, spaced, apply)
