# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Neutralisation of a file's text units (FR-20, FR-25, FR-54, FR-55, FR-62).

A format reader turns a file into text units; each unit is detected and replaced
with the run's :class:`CodeBook`, so a value has the same code in every part of the
file and in the file name. The writer puts the new texts back in place.

In batch 1 every detection is accepted; the review file comes in batch 2.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePath

from secretum.detect.columns import (
    is_initials_header,
    is_name_header,
    is_postcode_header,
    is_year_header,
)
from secretum.detect.matching import Detection, apply_allowlist
from secretum.detect.patterns import (
    CLINICAL_ACRONYMS,
    detect_initials_cell,
    detect_name_cell,
    detect_postcode_cell,
    detect_year_cell,
)
from secretum.detect.pipeline import DetectionResult, Detector, resolve_overlaps, yields_to_term
from secretum.io.csvfile import CsvTable, parse_csv
from secretum.io.docx import WordPackage
from secretum.io.formats import FileFormat
from secretum.io.ooxml import Unit
from secretum.io.textfile import EncodedText, decode, encode
from secretum.io.xlsx import ExcelPackage
from secretum.replace.engine import (
    Replacement,
    SourceHasCodes,
    apply_replacements,
    contains_code_like,
    plan_replacements,
)
from secretum.replace.mapping import CodeBook

__all__ = [
    "FILE_NAME",
    "NEUTRALISERS",
    "NeutralisedFile",
    "TextUnit",
    "neutralise_csv",
    "neutralise_docx",
    "neutralise_name",
    "neutralise_text",
    "neutralise_units",
    "neutralise_xlsx",
    "plan_units",
]


FILE_NAME = "file-name"
"""Part of the unit recorded for the name of the file."""


@dataclass(frozen=True)
class TextUnit:
    """A piece of text of a file: its part, its text and, in a table, its column header.

    *label* is the text of the first cell of the row in a two-column Word table
    that may be a key/value table (``Initiales | MB``). *beside_participant* marks
    a table cell next to a cell holding a participant number, where initials are
    looked for as in an initials column (FR-69). *names* is False for a name given
    by Word itself, where no person or place is looked for (FR-74).
    """

    part: str
    text: str
    column: str | None = None
    beside_participant: bool = False
    label: str | None = None
    names: bool = True


@dataclass(frozen=True)
class NeutralisedFile:
    """Transformed bytes and counts per (category, method), without any value."""

    data: bytes
    counts: dict[tuple[str, str], int]
    participant_pattern_defined: bool


class _Cache:
    """Detection results per distinct text: tables repeat values a lot."""

    def __init__(self, detector: Detector) -> None:
        self.detector = detector
        self.results: dict[tuple[str, bool], DetectionResult] = {}

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        result = self.results.get((text, names))
        if result is None:
            result = self.detector.detect(text, names=names)
            self.results[text, names] = result
        return result


def _detections(unit: TextUnit, cache: _Cache) -> tuple[Detection, ...]:
    if not unit.text.strip():
        return ()
    detections = cache.detect(unit.text, names=unit.names).detections
    found: list[Detection] = []
    initials_column = (
        is_initials_header(unit.column) or is_initials_header(unit.label)
    ) and not is_initials_header(unit.text)
    if initials_column or unit.beside_participant:
        found = detect_initials_cell(unit.text)
        if not initials_column:  # beside a participant number only: skip acronyms
            found = [
                d
                for d in found
                if unit.text[d.start : d.end].replace(".", "").replace("-", "")
                not in CLINICAL_ACRONYMS
            ]
    elif (is_name_header(unit.column) or is_name_header(unit.label)) and not is_name_header(
        unit.text
    ):  # a label cell is not a value
        found = detect_name_cell(unit.text)
    if is_postcode_header(unit.column) or is_postcode_header(unit.label):
        found += detect_postcode_cell(unit.text)
    if is_year_header(unit.column) or is_year_header(unit.label):
        found += detect_year_cell(unit.text)
    if not found:
        return detections
    # Column detections follow the same rules as the others: the allowlist applies
    # (FR-05), and a denylist term with only courtesy titles around it keeps its
    # denylist code (FR-70).
    found = list(
        apply_allowlist(unit.text, found, cache.detector.allowlist, cache.detector.allowed).kept
    )
    found = cache.detector.reviewed(unit.text, found)  # rejected in the review file (FR-40)
    terms = [d for d in detections if d.from_denylist]
    found = [d for d in found if not yields_to_term(unit.text, d.start, d.end, terms)]
    if found:
        detections, _ = resolve_overlaps([*detections, *found], unit.text)
    return detections


def _has_participant(text: str, cache: _Cache) -> bool:
    if not text.strip():
        return False
    return any(d.category == "PATIENT" for d in cache.detect(text).detections)


def plan_units(
    units: Sequence[TextUnit], detector: Detector, book: CodeBook
) -> tuple[list[list[Replacement]], Counter[tuple[str, str]]]:
    """The replacements of each unit, and counts per (category, method).

    Stops before any replacement if a unit already holds code-like strings (FR-25).
    """
    _refuse_codes(unit.text for unit in units)
    return _plan_units(units, _Cache(detector), book)


def _refuse_codes(texts: Iterable[str]) -> None:
    """FR-25: stop before any replacement if the source already holds code-like strings."""
    if any(contains_code_like(text) for text in texts):
        raise SourceHasCodes()


def _plan_units(
    units: Sequence[TextUnit], cache: _Cache, book: CodeBook
) -> tuple[list[list[Replacement]], Counter[tuple[str, str]]]:
    counts: Counter[tuple[str, str]] = Counter()
    plans: list[list[Replacement]] = []
    for unit in units:
        detections = _detections(unit, cache)
        book.start_unit(unit.part, unit.text, names=unit.names)
        counts.update((d.category, d.method) for d in detections)
        plans.append(plan_replacements(unit.text, detections, book) if detections else [])
    return plans, counts


def neutralise_units(
    units: Sequence[TextUnit], detector: Detector, book: CodeBook
) -> tuple[list[str], Counter[tuple[str, str]]]:
    """New text of each unit, and counts per (category, method) (see :func:`plan_units`)."""
    plans, counts = plan_units(units, detector, book)
    texts = [
        apply_replacements(unit.text, plan) if plan else unit.text
        for unit, plan in zip(units, plans, strict=True)
    ]
    return texts, counts


def neutralise_name(name: str, detector: Detector, book: CodeBook) -> str:
    """The file name with its stem neutralised like the content (FR-62).

    Underscores, and dots between words, often join words in file names; they are
    read as spaces for detection and kept outside the replaced values. Hyphens are
    kept as they are: study and site names hold them (VLM-2817-202, Saint-Aurèle).
    """
    path = PurePath(name)
    if path.name != name:
        raise ValueError("expected a bare file name")
    stem = path.stem
    if contains_code_like(stem):
        raise SourceHasCodes()
    # Two views of the same length, so positions stay valid in the stem: underscores
    # read as spaces, and underscores and dots read as spaces (Dr.Marie.Blanc). The
    # first keeps dotted dates and numbers whole; overlaps are resolved as usual.
    spaced = stem.replace("_", " ")
    dotted = spaced.replace(".", " ")
    found = [*detector.detect(spaced).detections]
    from_dotted: set[Detection] = set()
    if dotted != spaced:
        from_dotted = set(detector.detect(dotted).detections) - set(found)
        found += from_dotted
    kept, _ = resolve_overlaps(found, spaced)
    detections = sorted(kept, key=lambda d: d.start)
    pieces: list[str] = []
    position = 0
    book.start_unit(FILE_NAME, stem)
    for detection in detections:
        pieces.append(stem[position : detection.start])
        view = dotted if detection in from_dotted else spaced
        code = book.code_for(view[detection.start : detection.end], detection.category)
        book.note(view, detection.start, detection.end, detection.category, detection.method, code)
        pieces.append(code)
        position = detection.end
    pieces.append(stem[position:])
    return "".join(pieces) + path.suffix


def neutralise_text(data: bytes, detector: Detector, book: CodeBook) -> NeutralisedFile:
    """A text or Markdown file: one unit, encoding and line endings kept (FR-55)."""
    encoded = decode(data)
    (text,), counts = neutralise_units([TextUnit("text", encoded.text)], detector, book)
    return NeutralisedFile(
        encode(text, encoded), dict(counts), detector.participant_pattern_defined
    )


def neutralise_csv(data: bytes, detector: Detector, book: CodeBook) -> NeutralisedFile:
    """A CSV file: each field is a unit; encoding, delimiter and quoting kept (FR-54)."""
    encoded: EncodedText = decode(data)
    table: CsvTable = parse_csv(encoded.text)
    _refuse_codes(field.value for field in table.fields)
    header = table.header()
    cache = _Cache(detector)
    # Cells holding a participant number, by (row, column): initials are looked for
    # in the cells on either side of them (FR-69), whatever their header says.
    participants = {
        (field.row, field.column)
        for field in table.fields
        if field.row > 0 and _has_participant(field.value, cache)
    }
    units = [
        TextUnit(
            "cells",
            field.value,
            header[field.column] if field.row > 0 and field.column < len(header) else None,
            (field.row, field.column - 1) in participants
            or (field.row, field.column + 1) in participants,
        )
        for field in table.fields
    ]
    plans, counts = _plan_units(units, cache, book)
    texts = [
        apply_replacements(unit.text, plan) if plan else unit.text
        for unit, plan in zip(units, plans, strict=True)
    ]
    return NeutralisedFile(
        encode(table.rebuild(texts), encoded), dict(counts), detector.participant_pattern_defined
    )


def _neutralise_package(
    package_units: list[Unit], detector: Detector, book: CodeBook
) -> Counter[tuple[str, str]]:
    units = [
        TextUnit(unit.part, unit.text, unit.column, label=unit.label, names=unit.names)
        for unit in package_units
    ]
    plans, counts = plan_units(units, detector, book)
    for unit, plan in zip(package_units, plans, strict=True):
        if plan:
            unit.apply([(r.start, r.end, r.code) for r in plan])
    return counts


def neutralise_docx(data: bytes, detector: Detector, book: CodeBook) -> NeutralisedFile:
    """A Word file: every part of FR-50, replacements spread over runs (FR-51).

    Raises :class:`secretum.io.ooxml.UnsupportedContent` before any replacement if
    the file holds content that cannot be processed (FR-52).
    """
    package = WordPackage(data)
    counts = _neutralise_package(package.units(), detector, book)
    return NeutralisedFile(package.to_bytes(), dict(counts), detector.participant_pattern_defined)


def neutralise_xlsx(data: bytes, detector: Detector, book: CodeBook) -> NeutralisedFile:
    """An Excel file: every element of FR-53, formats and formulas kept.

    Raises :class:`secretum.io.ooxml.UnsupportedContent` if the workbook holds
    content that cannot be processed (SR-11).
    """
    package = ExcelPackage(data)
    counts = _neutralise_package(package.units(), detector, book)
    return NeutralisedFile(package.to_bytes(), dict(counts), detector.participant_pattern_defined)


NEUTRALISERS: dict[FileFormat, Callable[[bytes, Detector, CodeBook], NeutralisedFile]] = {
    FileFormat.TEXT: neutralise_text,
    FileFormat.MARKDOWN: neutralise_text,
    FileFormat.CSV: neutralise_csv,
    FileFormat.DOCX: neutralise_docx,
    FileFormat.XLSX: neutralise_xlsx,
}
