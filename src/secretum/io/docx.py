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

from collections.abc import Iterator

from lxml import etree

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
            column = _column_header(paragraph) if view == "current" else None
            unit = Unit(unit_label, text, segment_writer(part, segments), column)
            units.append(path_view(unit) if unit_label == "field" else unit)
    return units


def _cell_position(cell: etree._Element) -> int:
    """Grid column where a table cell starts, merged columns counted."""
    position = 0
    for sibling in cell.itersiblings(f"{{{W}}}tc", preceding=True):
        span = sibling.find(f"{{{W}}}tcPr/{{{W}}}gridSpan")
        position += int(span.get(f"{{{W}}}val", "1")) if span is not None else 1
    return position


def _cell_text(cell: etree._Element) -> str:
    return "".join(t.text or "" for t in cell.iter(f"{{{W}}}t"))


def _column_header(paragraph: etree._Element) -> str | None:
    """Text of the first-row cell above a paragraph in a table body row (FR-69)."""
    cell = next(paragraph.iterancestors(f"{{{W}}}tc"), None)
    if cell is None:
        return None
    row = cell.getparent()
    table = row.getparent() if row is not None else None
    if row is None or table is None or row.tag != f"{{{W}}}tr":
        return None
    first = table.find(f"{{{W}}}tr")
    if first is None or first is row:
        return None
    position = _cell_position(cell)
    for header in first.iterfind(f"{{{W}}}tc"):
        if _cell_position(header) == position:
            return _cell_text(header)
    return None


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


def _style_units(part: Part) -> list[Unit]:
    """Style names and aliases (shown in Word's Styles pane); style ids are kept."""
    units: list[Unit] = []
    for style in part.root.iter(f"{{{W}}}style"):
        for tag in ("name", "aliases"):
            for element in style.iterfind(f"{{{W}}}{tag}"):
                units += attribute_unit(part, "styles", element, f"{{{W}}}val")
    return units
