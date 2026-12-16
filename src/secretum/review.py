# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Review file of a run, ``runs/<run ID>/review.xlsx`` (FR-40, SR-05).

The file lists each proposed replacement once per code: category, detection
methods, proposed code, original value, number of occurrences and the context of
the first one. The user writes ``accept`` or ``reject`` in the Decision column,
or leaves it empty (accepted, decision Q4), and may list terms to add on the
``Add`` sheet. Denylist matches are listed for information and cannot be
rejected.

The file holds original values: it is written only in a run folder, with mode
0600, and never in the outputs folder (SR-05). Reading it back is strict: a file
that cannot be read, a changed row, a missing or extra row, or an invalid
decision stops the run (SR-11). Messages never quote a value of the file.

Applying the decisions is a human-only operation (SR-06, SR-07); this module only
writes and reads the file.
"""

import io
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from secretum.codes import CATEGORIES
from secretum.storage import write_new_bytes

__all__ = [
    "REVIEW_NAME",
    "Addition",
    "Occurrence",
    "ReviewDecisions",
    "ReviewError",
    "ReviewItem",
    "read_review",
    "review_items",
    "write_review",
]

REVIEW_NAME = "review.xlsx"
REVIEW_SHEET = "Review"
ADD_SHEET = "Add"
HEADERS = (
    "ID",
    "Category",
    "Methods",
    "Proposed code",
    "Value",
    "Occurrences",
    "Context",
    "Decision",
)
ADD_HEADERS = ("Term", "Category")
CONTEXT_CHARS = 40
MAX_TERM = 200
_DECISIONS = {"": False, "accept": False, "reject": True}


class ReviewError(Exception):
    """The review file cannot be used. The message quotes no value of the file."""


@dataclass(frozen=True)
class Occurrence:
    """One replacement proposed in a piece of text: ``text[start:end]`` becomes *code*."""

    text: str
    start: int
    end: int
    category: str
    method: str
    code: str


@dataclass(frozen=True)
class ReviewItem:
    """One row of the review file: every occurrence of one code."""

    item_id: int
    category: str
    methods: tuple[str, ...]
    code: str
    value: str
    occurrences: int
    context: str

    @property
    def locked(self) -> bool:
        """Denylist matches are listed for information and cannot be rejected (FR-40)."""
        return "denylist" in self.methods


@dataclass(frozen=True)
class Addition:
    """A term that the user adds on the Add sheet, with its category."""

    term: str
    category: str


@dataclass(frozen=True)
class ReviewDecisions:
    """The decisions read back: rejected codes and added terms."""

    rejected: frozenset[str]
    additions: tuple[Addition, ...]


def _context(occurrence: Occurrence) -> str:
    before = occurrence.text[max(0, occurrence.start - CONTEXT_CHARS) : occurrence.start]
    after = occurrence.text[occurrence.end : occurrence.end + CONTEXT_CHARS]
    value = occurrence.text[occurrence.start : occurrence.end]
    return " ".join(f"{before}[{value}]{after}".split())


def review_items(occurrences: Iterable[Occurrence]) -> list[ReviewItem]:
    """One item per code, in order of first occurrence, numbered from 1."""
    order: list[str] = []
    first: dict[str, Occurrence] = {}
    methods: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    for occurrence in occurrences:
        code = occurrence.code
        if code not in first:
            order.append(code)
            first[code] = occurrence
            methods[code] = []
            counts[code] = 0
        counts[code] += 1
        if occurrence.method not in methods[code]:
            methods[code].append(occurrence.method)
    items = []
    for number, code in enumerate(order, start=1):
        occurrence = first[code]
        items.append(
            ReviewItem(
                item_id=number,
                category=occurrence.category,
                methods=tuple(sorted(methods[code])),
                code=code,
                value=occurrence.text[occurrence.start : occurrence.end],
                occurrences=counts[code],
                context=_context(occurrence),
            )
        )
    return items


def _safe_cell(text: str) -> str:
    """A value never becomes a formula in a spreadsheet application."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def write_review(run_dir: Path, items: Sequence[ReviewItem]) -> Path:
    """Write ``review.xlsx`` in the run folder *run_dir* (mode 0600, never replaced)."""
    if run_dir.parent.name != "runs":
        raise ReviewError("the review file is written only in a run folder (SR-05)")
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.worksheet.datavalidation import DataValidation

    workbook = Workbook()
    sheet = workbook.create_sheet(REVIEW_SHEET, 0)
    for other in workbook.worksheets[1:]:
        workbook.remove(other)
    sheet.title = REVIEW_SHEET
    sheet.append(HEADERS)
    for item in items:
        sheet.append(
            [
                item.item_id,
                item.category,
                ", ".join(item.methods),
                item.code,
                _safe_cell(item.value),
                item.occurrences,
                _safe_cell(item.context),
                "accept (denylist)" if item.locked else "",
            ]
        )
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    choices = DataValidation(type="list", formula1='"accept,reject"', allow_blank=True)
    sheet.add_data_validation(choices)
    if items:
        choices.add(f"H2:H{len(items) + 1}")
    for column, width in zip("ABCDEFGH", (6, 14, 24, 18, 30, 12, 70, 18), strict=True):
        sheet.column_dimensions[column].width = width
    additions = workbook.create_sheet(ADD_SHEET)
    additions.append(ADD_HEADERS)
    for cell in additions[1]:
        cell.font = Font(bold=True)
    buffer = io.BytesIO()
    workbook.save(buffer)
    write_new_bytes(run_dir, REVIEW_NAME, buffer.getvalue())
    return run_dir / REVIEW_NAME


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_review(path: Path, items: Sequence[ReviewItem]) -> ReviewDecisions:
    """The decisions of the review file *path* written for *items* (FR-40, SR-11)."""
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - any failure to read stops the run, quoting nothing
        raise ReviewError("the review file cannot be read") from None
    try:
        if REVIEW_SHEET not in workbook.sheetnames:
            raise ReviewError("the review file has no Review sheet")
        rows = [
            tuple(_text(v) for v in row)
            for row in workbook[REVIEW_SHEET].iter_rows(values_only=True)
            if any(_text(v) for v in row)
        ]
        add_rows = (
            [
                tuple(_text(v) for v in row)
                for row in workbook[ADD_SHEET].iter_rows(values_only=True)
                if any(_text(v) for v in row)
            ]
            if ADD_SHEET in workbook.sheetnames
            else []
        )
    finally:
        workbook.close()
    return ReviewDecisions(_rejected(rows, items), _additions(add_rows))


def _rejected(rows: list[tuple[str, ...]], items: Sequence[ReviewItem]) -> frozenset[str]:
    if not rows or rows[0][: len(HEADERS)] != HEADERS:
        raise ReviewError("the columns of the Review sheet were changed")
    by_id = {str(item.item_id): item for item in items}
    seen: set[str] = set()
    rejected: set[str] = set()
    for number, row in enumerate(rows[1:], start=2):
        cells = (row + ("",) * len(HEADERS))[: len(HEADERS)]
        item = by_id.get(cells[0])
        if item is None or cells[0] in seen:
            raise ReviewError(f"row {number} of the Review sheet is not a row of this run")
        seen.add(cells[0])
        if cells[1] != item.category or cells[3] != item.code:
            raise ReviewError(f"row {number} of the Review sheet was changed")
        decision = cells[7].casefold()
        if item.locked:
            if decision not in ("", "accept", "accept (denylist)"):
                raise ReviewError(f"row {number}: a denylist match cannot be rejected (FR-40)")
            continue
        if decision not in _DECISIONS:
            raise ReviewError(f"row {number}: the decision must be accept, reject or empty")
        if _DECISIONS[decision]:
            rejected.add(item.code)
    if len(seen) != len(by_id):
        raise ReviewError("rows are missing from the Review sheet")
    return frozenset(rejected)


def _additions(rows: list[tuple[str, ...]]) -> tuple[Addition, ...]:
    if not rows:
        return ()
    if rows[0][: len(ADD_HEADERS)] != ADD_HEADERS:
        raise ReviewError("the columns of the Add sheet were changed")
    found: list[Addition] = []
    for number, row in enumerate(rows[1:], start=2):
        term, category = (*row, "", "")[:2]
        category = category.upper()
        if not term or len(term) > MAX_TERM:
            raise ReviewError(
                f"row {number} of the Add sheet: the term must have 1 to {MAX_TERM} characters"
            )
        if category not in CATEGORIES:
            raise ReviewError(f"row {number} of the Add sheet: unknown category")
        if any(char in term for char in "{}\n\r\t"):
            raise ReviewError(f"row {number} of the Add sheet: the term holds a code character")
        found.append(Addition(term, category))
    return tuple(found)
