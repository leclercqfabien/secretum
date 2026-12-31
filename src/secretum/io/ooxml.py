# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Office Open XML packages shared by Word and Excel (FR-50, FR-53).

A package is a zip file of XML parts. :class:`Package` reads it safely, parses
the parts that a format asks for, and writes the package back: parts that were
not changed are copied byte for byte, with their zip entry settings.

A :class:`Unit` is a piece of text of the package with a function that writes
its replacements back in place. Messages never quote a value of the document.
"""

import io
import posixpath
import re
import zipfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field

from lxml import etree

__all__ = [
    "CP",
    "DCTERMS",
    "EP",
    "MAX_MEMBERS",
    "MAX_UNCOMPRESSED",
    "PR",
    "STRICT",
    "VT",
    "Package",
    "Part",
    "Segment",
    "Span",
    "Unit",
    "UnsupportedContent",
    "attribute_unit",
    "path_view",
    "property_units",
    "relationship_units",
    "remove_keeping_tail",
    "segment_writer",
    "splice",
    "text_unit",
]

Span = tuple[int, int, str]
"""A replacement: the span ``[start, end)`` of a unit's text, and its code."""

CT = "http://schemas.openxmlformats.org/package/2006/content-types"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DCTERMS = "http://purl.org/dc/terms/"
EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
XML = "http://www.w3.org/XML/1998/namespace"

STRICT = "http://purl.oclc.org/ooxml/"
"""Namespaces and relationship types of Strict Open XML start with this; refused."""
_REL_TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
_PROPERTY_RELATIONSHIPS = {
    "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties": "core",
    _REL_TYPES + "extended-properties": "app",
    _REL_TYPES + "custom-properties": "custom",
}

MAX_MEMBERS = 10_000
MAX_UNCOMPRESSED = 512 * 1024 * 1024
"""Limits against malformed or hostile packages (zip bombs)."""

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
_VT_STRINGS = tuple(f"{{{VT}}}{name}" for name in ("lpwstr", "lpstr", "bstr"))


class UnsupportedContent(Exception):
    """The file holds content that Secretum cannot process (FR-52, SR-11).

    The message names the kind of content and the folder of the package, never a
    value of the document.
    """


@dataclass
class Unit:
    """A piece of text of the package and the function that writes it back."""

    part: str
    text: str
    apply: Callable[[Sequence[Span]], None] = field(repr=False)
    column: str | None = None
    label: str | None = None
    beside: str | None = None
    """In a Word table of two columns, the text of the first cell of the row, also when
    a marked header row stands above (FR-83)."""
    raw: "Unit | None" = field(default=None, repr=False)
    """For a path view, the unit with the text as stored (restore writes there)."""
    names: bool = True
    """False for a name given by Word itself (built-in style): no names are looked for."""


def _parser() -> etree.XMLParser:
    return etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        huge_tree=False,
        remove_blank_text=False,
        strip_cdata=False,
    )


def splice(text: str, spans: Sequence[Span]) -> str:
    """*text* with each span replaced; spans are disjoint."""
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


def remove_keeping_tail(element: etree._Element) -> None:
    """Remove *element* from its parent without losing the text that follows it."""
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


class Part:
    """A parsed XML part of a package."""

    def __init__(self, name: str, data: bytes, kind: str) -> None:
        self.name = name
        try:
            self.tree = etree.parse(io.BytesIO(data), _parser())
        except etree.XMLSyntaxError:
            raise UnsupportedContent(f"a part of the {kind} file is not well-formed XML") from None
        doctype: str = getattr(self.tree.docinfo, "doctype", "")
        if doctype:
            raise UnsupportedContent(f"a part of the {kind} file declares a document type")
        self.dirty = False

    @property
    def root(self) -> etree._Element:
        return self.tree.getroot()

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


class Package:
    """A zip package read from bytes; *kind* ("Word", "Excel") names it in messages."""

    def __init__(self, data: bytes, kind: str) -> None:
        self.kind = kind
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
            infos = archive.infolist()
        except (zipfile.BadZipFile, OSError):
            raise UnsupportedContent(f"the {kind} file is not a valid package") from None
        names = [info.filename for info in infos]
        if len(infos) > MAX_MEMBERS or len(set(names)) != len(names):
            raise UnsupportedContent(f"the {kind} package has too many or duplicate parts")
        if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED:
            raise UnsupportedContent(f"the {kind} package is too large once uncompressed")
        if any(info.flag_bits & 0x1 for info in infos):
            raise UnsupportedContent(f"the {kind} package is encrypted")
        self.infos = infos
        try:
            self.data = {info.filename: archive.read(info) for info in infos}
        except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
            raise UnsupportedContent(f"the {kind} package cannot be read") from None
        self.parts: dict[str, Part] = {}
        self.removed: set[str] = set()
        self.content_types = self._read_content_types()
        self._refuse_strict()
        self.properties = self._property_parts()

    def part(self, name: str) -> Part:
        part = self.parts.get(name)
        if part is None:
            part = Part(name, self.data[name], self.kind)
            self.parts[name] = part
        return part

    def _read_content_types(self) -> dict[str, str]:
        if "[Content_Types].xml" not in self.data:
            raise UnsupportedContent(f"the {self.kind} package has no content types")
        root = self.part("[Content_Types].xml").root
        defaults = {
            element.get("Extension", "").lower(): element.get("ContentType", "")
            for element in root.iter(f"{{{CT}}}Default")
        }
        overrides = {
            element.get("PartName", "").lstrip("/"): element.get("ContentType", "")
            for element in root.iter(f"{{{CT}}}Override")
        }
        types: dict[str, str] = {}
        for name in self.data:
            extension = posixpath.splitext(name)[1].lstrip(".").lower()
            types[name] = overrides.get(name, defaults.get(extension, ""))
        return types

    def relationship_parts(self) -> list[str]:
        return [name for name in self.data if name.endswith(".rels")]

    def relationships(self) -> Iterator[tuple[str, etree._Element, str]]:
        """(relationships part, relationship, resolved target) of internal targets."""
        for rels in self.relationship_parts():
            source_folder = posixpath.dirname(posixpath.dirname(rels))
            for relationship in self.part(rels).root.iter(f"{{{PR}}}Relationship"):
                if relationship.get("TargetMode") == "External":
                    continue
                target = relationship.get("Target", "")
                if target.startswith("/"):
                    resolved = target.lstrip("/")
                else:
                    resolved = posixpath.normpath(posixpath.join(source_folder, target))
                yield rels, relationship, resolved

    def _refuse_strict(self) -> None:
        for rels in self.relationship_parts():
            for relationship in self.part(rels).root.iter(f"{{{PR}}}Relationship"):
                if relationship.get("Type", "").startswith(STRICT):
                    raise UnsupportedContent(self.strict_message())

    def strict_message(self) -> str:
        return (
            f"the {self.kind} file is saved as Strict Open XML, which Secretum cannot "
            f"process; save it again as an ordinary {self.kind} file and run again"
        )

    def _property_parts(self) -> dict[str, str]:
        """Property parts found through the package relationships, and the usual names."""
        found = {"docProps/core.xml": "core", "docProps/app.xml": "app"}
        found["docProps/custom.xml"] = "custom"
        for rels, relationship, target in self.relationships():
            kind = _PROPERTY_RELATIONSHIPS.get(relationship.get("Type", ""))
            if kind is not None and rels == "_rels/.rels":
                found[target] = kind
        return {name: kind for name, kind in found.items() if name in self.data}

    def refusal(self, what: str, where: str) -> str:
        return (
            f"the {self.kind} file contains {what} ({where}), which Secretum cannot process; "
            "remove it from the file and run again"
        )

    def refuse(
        self,
        folders: dict[str, str],
        content_types: dict[str, str],
        relationships: dict[str, str],
        reference: str,
    ) -> None:
        """Stop before any replacement if the package holds unsupported content."""
        for name, content_type in self.content_types.items():
            for folder, what in folders.items():
                if name.startswith(folder):
                    raise UnsupportedContent(
                        f"{self.refusal(what, folder.rstrip('/'))} ({reference})"
                    )
            what_by_type = content_types.get(content_type)
            if what_by_type is not None or name.lower().endswith("vbaproject.bin"):
                # The location is never a path from the archive: it may hold text.
                raise UnsupportedContent(
                    f"{self.refusal(what_by_type or 'macros', 'package')} ({reference})"
                )
        for rels in self.relationship_parts():
            for relationship in self.part(rels).root.iter(f"{{{PR}}}Relationship"):
                kind_name = relationship.get("Type", "").rsplit("/", 1)[-1]
                refused = relationships.get(kind_name)
                if refused is not None:
                    raise UnsupportedContent(f"{self.refusal(refused, 'package')} ({reference})")

    def drop_thumbnail(self) -> None:
        """The thumbnail is a picture of the first page: it is removed, not kept."""
        if "_rels/.rels" not in self.data:
            return
        rels = self.part("_rels/.rels")
        for relationship in list(rels.root.iter(f"{{{PR}}}Relationship")):
            if relationship.get("Type") == _THUMBNAIL_RELATIONSHIP:
                target = relationship.get("Target", "").lstrip("/")
                remove_keeping_tail(relationship)
                rels.dirty = True
                if target in self.data:
                    self.removed.add(target)
                self._drop_override(target)

    def _drop_override(self, target: str) -> None:
        """Keep the content types in step with the package: no entry for a removed part."""
        if "[Content_Types].xml" not in self.data:
            return
        types = self.part("[Content_Types].xml")
        name = "/" + posixpath.normpath(target).lstrip("/")
        for override in list(types.root.iter(f"{{{CT}}}Override")):
            if override.get("PartName", "").lower() == name.lower():
                remove_keeping_tail(override)
                types.dirty = True

    def common_units(self, name: str) -> list[Unit] | None:
        """Units of the parts that Word and Excel share, or None for another part."""
        if name.endswith(".rels"):
            return relationship_units(self.part(name))
        if name in self.properties:
            return property_units(self.part(name))
        if name.startswith("customXml/item") and name.endswith(".xml") and "Props" not in name:
            units: list[Unit] = []
            for element in self.part(name).root.iter():
                if isinstance(element.tag, str):
                    units += text_unit(self.part(name), "custom-xml", element)
            return units
        return None

    def to_bytes(self) -> bytes:
        """The package with changed parts rewritten and the others copied unchanged."""
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for info in self.infos:
                if info.filename in self.removed:
                    continue
                part = self.parts.get(info.filename)
                data = part.to_bytes() if part is not None and part.dirty else None
                copy = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                copy.compress_type = info.compress_type
                copy.external_attr = info.external_attr
                copy.create_system = info.create_system
                archive.writestr(copy, data if data is not None else self.data[info.filename])
        return output.getvalue()


# ---------------------------------------------------------------- run segments


@dataclass
class Segment:
    """A piece of a rebuilt text: a text element, or a tab or break (virtual)."""

    element: etree._Element
    start: int
    end: int
    virtual: bool


def segment_writer(part: Part, segments: list[Segment]) -> Callable[[Sequence[Span]], None]:
    """Write replacements over the runs of a rebuilt text (FR-51).

    The code goes into the first text segment of the value, which keeps its
    formatting; the covered text of later segments is removed, and so are covered
    tabs and breaks.
    """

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
                raise ValueError("a replacement covers no text")
        for index, local_spans in edits.items():
            element = segments[index].element
            element.text = splice(element.text or "", local_spans)
            element.set(f"{{{XML}}}space", "preserve")
        for index in removed:
            remove_keeping_tail(segments[index].element)
        part.dirty = True

    return apply


def segments_of(items: Sequence[tuple[etree._Element, str, bool]]) -> tuple[str, list[Segment]]:
    """The rebuilt text and the position table of (element, text, virtual) items."""
    segments: list[Segment] = []
    pieces: list[str] = []
    position = 0
    for element, text, virtual in items:
        segments.append(Segment(element, position, position + len(text), virtual))
        pieces.append(text)
        position += len(text)
    return "".join(pieces), segments


# ---------------------------------------------------------------- simple units


def _attribute_writer(
    part: Part, element: etree._Element, name: str, also: Sequence[str]
) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        value = splice(element.get(name, ""), spans)
        element.set(name, value)
        for other in also:
            if element.get(other) is not None:
                element.set(other, value)  # e.g. a comment's initials follow its author
        part.dirty = True

    return apply


def attribute_unit(
    part: Part, label: str, element: etree._Element, name: str, also: Sequence[str] = ()
) -> list[Unit]:
    """A unit for an attribute value, if it holds text."""
    value = element.get(name)
    if value is None or not value.strip():
        return []
    return [Unit(label, value, _attribute_writer(part, element, name, also))]


def _text_writer(part: Part, element: etree._Element) -> Callable[[Sequence[Span]], None]:
    def apply(spans: Sequence[Span]) -> None:
        element.text = splice(element.text or "", spans)
        part.dirty = True

    return apply


def text_unit(part: Part, label: str, element: etree._Element) -> list[Unit]:
    """A unit for the text of a leaf element, if it holds text."""
    text = element.text
    if not text or not text.strip() or len(element):
        return []
    return [Unit(label, text, _text_writer(part, element))]


def relationship_units(part: Part) -> list[Unit]:
    """External targets: hyperlinks, linked files, attached templates."""
    units: list[Unit] = []
    for relationship in part.root.iter(f"{{{PR}}}Relationship"):
        if relationship.get("TargetMode") == "External":
            found = attribute_unit(part, "hyperlink-target", relationship, "Target")
            units += [path_view(unit) for unit in found]
    return units


def property_units(part: Part) -> list[Unit]:
    """Core, extended and custom document properties."""
    units: list[Unit] = []
    root = part.root
    local = etree.QName(root).localname
    namespace = etree.QName(root).namespace
    if local == "coreProperties":
        for element in root:
            if isinstance(element.tag, str) and element.tag not in _CORE_SKIPPED:
                units += text_unit(part, "properties", element)
    elif namespace == EP:
        for element in root:
            if isinstance(element.tag, str) and etree.QName(element).localname in _APP_TEXT:
                found = text_unit(part, "properties", element)
                path_like = etree.QName(element).localname in ("HyperlinkBase", "Template")
                units += [path_view(unit) for unit in found] if path_like else found
        for titles in root.iter(f"{{{EP}}}TitlesOfParts"):
            for element in titles.iter(*_VT_STRINGS):
                units += text_unit(part, "properties", element)
        for links in root.iter(f"{{{EP}}}HLinks"):  # copies of the hyperlink targets
            for element in links.iter(*_VT_STRINGS):
                units += [path_view(unit) for unit in text_unit(part, "properties", element)]
    else:
        for element in root.iter(*_VT_STRINGS):
            units += text_unit(part, "properties", element)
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
        try:
            decoded = bytes.fromhex(match.group(0).replace("%", "")).decode("utf-8")
        except UnicodeDecodeError:
            return None
        offset = match.start()
        for char in decoded:
            pieces.append(char)
            starts.append(offset)
            offset += 3 * len(char.encode("utf-8"))
        position = match.end()
    if position == 0:
        return None
    for offset in range(position, len(raw)):
        pieces.append(raw[offset])
        starts.append(offset)
    starts.append(len(raw))
    return "".join(pieces), starts


def path_view(unit: Unit) -> Unit:
    """A unit of path-like text (link targets, field codes, template and image names).

    Detection sees the text percent-decoded (``%20`` read as a space, ``%C3%A9``
    as ``é``) and with underscores read as spaces, as for file names (FR-62),
    except inside e-mail addresses; replacements are mapped back onto the stored
    text.
    """
    decoded = _percent_decoded(unit.text)
    if decoded is None:
        spaced = _underscores_as_spaces(unit.text)  # same length: positions stay valid
        if spaced == unit.text:
            return unit
        return Unit(unit.part, spaced, unit.apply, unit.column, unit.label, raw=unit)
    text, starts = decoded
    apply_raw = unit.apply

    def apply(spans: Sequence[Span]) -> None:
        apply_raw([(starts[start], starts[end], code) for start, end, code in spans])

    return Unit(unit.part, _underscores_as_spaces(text), apply, unit.column, unit.label, raw=unit)
