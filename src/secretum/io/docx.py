# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Word (.docx) packages (FR-50, FR-51, FR-52).

:class:`WordPackage` turns the parts of a Word file that can hold text into
units; each unit carries a function that writes its replacements back in place.
Parts that are not changed are copied byte for byte.

Word splits a word or a code into several runs (``w:r``): formatting, spell
checking, revision marks. The text of each paragraph is therefore rebuilt from
its runs with a table of positions; detection runs on the rebuilt text, and each
replacement is spread over the runs it covers: the code goes into the first run,
which keeps its formatting, and the covered text of later runs is removed
(FR-51). Paragraphs are never rewritten as a whole.

Messages never quote a value of the document.
"""

import re
from collections.abc import Iterator

from lxml import etree

from secretum.detect.columns import (
    has_known_header,
    is_initials_header,
    is_name_header,
    is_only_a_header,
)
from secretum.detect.patterns import CLINICAL_ACRONYMS, detect_birth_years, detect_initials_cell
from secretum.io.ooxml import (
    STRICT,
    Package,
    Part,
    Span,
    Unit,
    UnsupportedContent,
    attribute_unit,
    path_view,
    segment_writer,
    segments_of,
)
from secretum.io.word_styles import is_built_in_name

__all__ = ["Span", "UnsupportedContent", "WordPackage", "WordUnit"]

WordUnit = Unit

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
V = "urn:schemas-microsoft-com:vml"
O = "urn:schemas-microsoft-com:office:office"  # noqa: E741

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
_STORY_RELATIONSHIPS = {
    "officeDocument",
    "header",
    "footer",
    "footnotes",
    "endnotes",
    "comments",
    "glossaryDocument",
}
"""Relationships whose target shall be a recognised story part."""
_STYLE_PARTS = {"styles+xml", "stylesWithEffects+xml"}
_SDT_ATTRIBUTES = {
    "listItem": ("displayText", "value"),
    "alias": ("val",),
    "tag": ("val",),
}
_FORM_FIELD_ATTRIBUTES = {"default", "listEntry", "helpText", "statusText"}
_UNKNOWN_STORY_MESSAGE = (
    "a part of the Word file that holds text is not recognised, so it could not be "
    "neutralised; save the file again in Word as a Word document (.docx) and run again"
)
_DRAWING_NAMES = {"docPr", "cNvPr"}
_DRAWING_ATTRIBUTES = ("name", "descr", "title")


class WordPackage:
    """A .docx package read from bytes, its text units, and its rewritten bytes."""

    def __init__(self, data: bytes) -> None:
        self._package = Package(data, "Word")
        self._package.refuse(
            _REFUSED_FOLDERS, _REFUSED_CONTENT_TYPES, _REFUSED_RELATIONSHIPS, "FR-52"
        )
        for name, label in self._story_parts():
            root = self._package.part(name).root
            for tag, what in (
                (f"{{{O}}}OLEObject", "an embedded object"),
                (f"{{{W}}}altChunk", "imported content (alternative format chunk)"),
                (f"{{{W}}}control", "an ActiveX control"),
            ):
                if next(root.iter(tag), None) is not None:
                    raise UnsupportedContent(f"{self._package.refusal(what, label)} (FR-52)")
        self._check_stories()
        self._package.drop_thumbnail()

    def _check_stories(self) -> None:
        """Refuse a package whose text would not all be found (fail safe).

        The main document and every header, footer, footnotes, endnotes, comments
        or glossary part shall be a recognised WordprocessingML story.
        """
        package = self._package
        stories = dict(self._story_parts())
        main_found = False
        for rels, relationship, target in package.relationships():
            kind = relationship.get("Type", "").rsplit("/", 1)[-1]
            if kind not in _STORY_RELATIONSHIPS:
                continue
            if kind == "officeDocument" and rels == "_rels/.rels":
                main_found = True
            if target in package.data and target not in stories:
                raise UnsupportedContent(_UNKNOWN_STORY_MESSAGE)
        if not main_found:
            raise UnsupportedContent("the Word package has no main document")
        for name in stories:
            namespace = etree.QName(package.part(name).root).namespace or ""
            if namespace.startswith(STRICT):
                raise UnsupportedContent(package.strict_message())
            if namespace != W:
                raise UnsupportedContent(_UNKNOWN_STORY_MESSAGE)

    def _style_part(self, name: str) -> bool:
        prefix = "application/vnd.openxmlformats-officedocument.wordprocessingml."
        content_type = self._package.content_types.get(name, "")
        return content_type.startswith(prefix) and content_type[len(prefix) :] in _STYLE_PARTS

    def _story_parts(self) -> Iterator[tuple[str, str]]:
        prefix = "application/vnd.openxmlformats-officedocument.wordprocessingml."
        for name, content_type in self._package.content_types.items():
            if content_type.startswith(prefix):
                label = _STORY_TYPES.get(content_type[len(prefix) :])
                if label is not None:
                    yield name, label

    def units(self) -> list[Unit]:
        """Every piece of text of FR-50, in package order."""
        package = self._package
        units: list[Unit] = []
        stories = dict(self._story_parts())
        for name in package.data:
            if name in package.removed:
                continue
            common = package.common_units(name)
            if common is not None:
                units.extend(common)
            elif name in stories:
                part = package.part(name)
                units.extend(_paragraph_units(part, stories[name]))
                units.extend(_attribute_units(part))
            elif name.startswith("word/") and name.endswith(".xml") and "people" in name:
                units.extend(_attribute_units(package.part(name)))
            elif name == "word/settings.xml":
                units.extend(_settings_units(package.part(name)))
            elif self._style_part(name):
                units.extend(_style_units(package.part(name)))
        return units

    def to_bytes(self) -> bytes:
        """The package with changed parts rewritten and the others copied unchanged."""
        return self._package.to_bytes()


# ---------------------------------------------------------------- paragraphs


def _paragraph_units(part: Part, label: str) -> list[Unit]:
    units: list[Unit] = []
    for paragraph in part.root.iter(f"{{{W}}}p"):
        in_textbox = any(
            ancestor.tag == f"{{{W}}}txbxContent" for ancestor in paragraph.iterancestors()
        )
        views: dict[str, list[tuple[etree._Element, str, bool]]] = {}
        _walk(paragraph, False, views)
        for view, items in views.items():
            text, segments = segments_of(items)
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
            unit = Unit(unit_label, text, segment_writer(part, segments), column, row_label)
            if view == "current":
                unit.beside = first_cell(paragraph)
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


def _grid_end(cell: etree._Element, start: int) -> int:
    """The grid column after a cell, whose spans :func:`_grid_positions` has read."""
    span = cell.find(f"{{{W}}}tcPr/{{{W}}}gridSpan")
    return start + (int(span.get(f"{{{W}}}val", "1")) if span is not None else 1)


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
    labels (key/value layout) and gets no header, unless the first row can only be
    a header (:func:`_heads_a_list`). None whenever the layout is
    unclear: the cell is then treated as free text.

    A header that says what the cells hold (:func:`has_known_header`) counts for every
    column that it covers, merged cells and other marked header rows included: initials
    below the second column of "Initiales" must not stay in clear text (DEV-2026-013).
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
    if not marked and position == 0 and len(theirs) == 2 and len(mine) == 2:
        if _heads_a_list(*(_cell_text(c) for _, c in theirs)):
            return _cell_text(theirs[0][1])
        return None  # key/value table: the first column holds labels
    end = _grid_end(cell, position)
    for above in reversed(marked or [header]):  # the nearest header first
        for start, header_cell in _grid_positions(above) or []:
            text = _cell_text(header_cell)
            if start < end and position < _grid_end(header_cell, start) and has_known_header(text):
                return text
    for header_position, header_cell in theirs:
        if header_position == position:
            return _cell_text(header_cell)
    return None


def _heads_a_list(first: str, second: str) -> bool:
    """Whether the two cells of a first row are headers, and not a label and its value.

    ``Initiales | Sexe`` heads a list of initials; ``Initiales | MB`` is a label and its
    value. Postcodes and years are recognised by their digits, so a label can never be
    taken for one. Names are not: the second cell must then be a header and nothing else
    (``Nom | Date de naissance``), else the label ``Adresse`` would become a person.
    """
    if is_initials_header(first):
        if second in CLINICAL_ACRONYMS:
            return True
        # "MB" and "MB née 1950" are values
        start = second.split(maxsplit=1)[0] if detect_birth_years(second) else second
        return not detect_initials_cell(start)
    if is_name_header(first):
        return is_only_a_header(second)
    return has_known_header(first)


def cell_label(paragraph: etree._Element) -> str | None:
    """In a two-column table without a marked header row, the label beside a value.

    Such a table may be a key/value table (``Initiales | MB``): the text of the
    first cell of the row is then the label of the second (FR-69). The first row
    counts too, since nothing marks it as a header, unless the second cell is itself a
    header and nothing else (:func:`is_only_a_header`). None in any other table, and for
    a cell of the first column.
    """
    cell = next(paragraph.iterancestors(f"{{{W}}}tc"), None)
    row = next(cell.iterancestors(f"{{{W}}}tr"), None) if cell is not None else None
    table = next(row.iterancestors(f"{{{W}}}tbl"), None) if row is not None else None
    if cell is None or row is None or table is None:
        return None
    rows = _table_rows(table)
    if any(r.find(f"{{{W}}}trPr/{{{W}}}tblHeader") is not None for r in rows):
        return None
    if row is rows[0] and is_only_a_header(_cell_text(cell)):
        return None  # two headers side by side: "Nom | Date de naissance"
    return first_cell(paragraph)


def first_cell(paragraph: etree._Element) -> str | None:
    """Text of the first cell of the row, for a paragraph of the second of two cells."""
    cell = next(paragraph.iterancestors(f"{{{W}}}tc"), None)
    row = next(cell.iterancestors(f"{{{W}}}tr"), None) if cell is not None else None
    if cell is None or row is None:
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


# ---------------------------------------------------------------- attributes


def _attribute_units(part: Part) -> list[Unit]:
    """Revision and comment authors, alternative text, field codes, tooltips."""
    units: list[Unit] = []
    author = f"{{{W}}}author"
    for element in part.root.iter():
        if not isinstance(element.tag, str):
            continue
        local = etree.QName(element).localname
        namespace = etree.QName(element).namespace
        if element.get(author) is not None:
            label = "comment-author" if local == "comment" else "revision-author"
            units += attribute_unit(part, label, element, author, (f"{{{W}}}initials",))
        if namespace == W15 and local == "person":
            units += attribute_unit(part, "revision-author", element, f"{{{W15}}}author")
        if namespace == W15 and local == "presenceInfo":
            units += attribute_unit(part, "revision-author", element, f"{{{W15}}}userId")
        if local in _DRAWING_NAMES:
            for name in _DRAWING_ATTRIBUTES:
                found = attribute_unit(part, "alt-text", element, name)
                units += [path_view(u) for u in found] if name == "name" else found
        if namespace == V:
            units += attribute_unit(part, "alt-text", element, "alt")
            units += attribute_unit(part, "alt-text", element, f"{{{O}}}title")
            if local == "textpath":  # watermark text
                units += attribute_unit(part, "watermark", element, "string")
        if namespace == W and local == "attr":  # smart tag property (name, address...)
            units += attribute_unit(part, "smart-tag", element, f"{{{W}}}val")
        if namespace == W and local in _SDT_ATTRIBUTES:
            parent = element.getparent()
            in_sdt = parent is not None and etree.QName(parent).localname in (
                "sdtPr",
                "dropDownList",
                "comboBox",
            )
            if in_sdt:
                for name in _SDT_ATTRIBUTES[local]:
                    units += attribute_unit(part, "content-control", element, f"{{{W}}}{name}")
        if namespace == W and local in _FORM_FIELD_ATTRIBUTES:
            if any(etree.QName(a).localname == "ffData" for a in element.iterancestors()):
                units += attribute_unit(part, "form-field", element, f"{{{W}}}val")
        if namespace == W and local == "fldSimple":
            found = attribute_unit(part, "field", element, f"{{{W}}}instr")
            units += [path_view(u) for u in found]
        if namespace == W and local == "hyperlink":
            units += attribute_unit(part, "hyperlink", element, f"{{{W}}}tooltip")
    return units


def _settings_units(part: Part) -> list[Unit]:
    """Document variables."""
    units: list[Unit] = []
    for variable in part.root.iter(f"{{{W}}}docVar"):
        units += attribute_unit(part, "properties", variable, f"{{{W}}}val")
    return units


_LINKED_STYLE_NAME = re.compile(r"[^,]+ (?:Char|Car)\d*")
"""Name that Word gives to the character style of a paragraph style (``Quote Char``)."""


def _built_in(style: etree._Element) -> bool:
    """A style not marked as custom whose name is on the closed list of Word's own names."""
    name = style.find(f"{{{W}}}name")
    return (
        style.get(f"{{{W}}}customStyle", "0") in ("0", "false", "off")
        and name is not None
        and is_built_in_name(name.get(f"{{{W}}}val", ""))
    )


def _style_units(part: Part) -> list[Unit]:
    """Style names and aliases (shown in Word's Styles pane); style ids are kept.

    The name of a built-in style, or of the character style that Word links to it,
    is Word's own: no person or place is looked for in it (FR-74). Names chosen by
    a user (custom styles, aliases) are read like any text.
    """
    units: list[Unit] = []
    styles = list(part.root.iter(f"{{{W}}}style"))
    built_in = {style.get(f"{{{W}}}styleId") for style in styles if _built_in(style)}
    for style in styles:
        link = style.find(f"{{{W}}}link")
        linked = link is not None and link.get(f"{{{W}}}val") in built_in
        for tag in ("name", "aliases"):
            for element in style.iterfind(f"{{{W}}}{tag}"):
                own = tag == "name" and (
                    _built_in(style)
                    or (
                        linked
                        and _LINKED_STYLE_NAME.fullmatch(element.get(f"{{{W}}}val", "")) is not None
                    )
                )
                for unit in attribute_unit(part, "styles", element, f"{{{W}}}val"):
                    unit.names = not own
                    units.append(unit)
    return units
