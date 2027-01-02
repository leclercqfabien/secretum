# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Review file of a run, ``runs/<run ID>/review.xlsx`` (FR-40, SR-05).

The file lists each proposed replacement once per code: category, detection
methods, proposed code, original value, number of occurrences and the context of
the first one. The user writes ``accept`` or ``reject`` in the Decision column, and
may list terms to add on the ``Add`` sheet. A row found by a certain method (format,
list) may be left empty: it is accepted. A name or a place that only the language
model proposes, or a town whose name is also a common word, needs a decision: its
cell is coloured, and the file is refused while one is empty (decision of
30/12/2026, which replaces Q4 for these rows). Denylist matches are listed for
information and cannot be rejected. A third sheet says how to review; on the Review
sheet only the Decision cells can be changed (sheet protection without password, against accidents).

The file holds original values: it is written only in a run folder, with mode
0600, and never in the outputs folder (SR-05). Reading it back is strict: a file
that cannot be read, a changed row, a missing or extra row, or an invalid
decision stops the run (SR-11). Messages never quote a value of the file.

A character that cannot be seen (soft hyphen, zero-width or bidirectional mark,
control character, any space but U+0020) is written as ``<U+XXXX>`` in the Value
and Context columns: Numbers drops or cuts such characters when it saves, which
made the row look changed (finding on the reference Mac, 18/12/2026). The row is
compared with the same visible form, in Unicode NFC.

Applying the decisions is a human-only operation (SR-06, SR-07); this module only
writes and reads the file.
"""

import io
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from secretum.codes import CATEGORIES
from secretum.detect.foreign_addresses import (
    STREET_BY_FORM_METHOD,
    STREET_METHOD,
    TOWN_BY_ADDRESS_METHOD,
)
from secretum.detect.foreign_formats import POSTCODE_METHOD, UNSURE_POSTCODE_METHOD
from secretum.detect.french_places import UNSURE_TOWN_METHOD
from secretum.detect.labels import RULE_METHODS, SHORT_LABEL_METHOD
from secretum.detect.matching import searched_everywhere
from secretum.detect.normalise import normalise_term
from secretum.detect.patterns import BIRTH_YEAR_METHOD, POSTCODE_COLUMN_METHOD, YEAR_COLUMN_METHOD
from secretum.storage import InsideForbiddenFolder, atomic_write_bytes, write_new_bytes

if TYPE_CHECKING:
    from openpyxl.worksheet.worksheet import Worksheet

__all__ = [
    "MAX_TERM",
    "REVIEW_NAME",
    "Addition",
    "Occurrence",
    "ReviewDecisions",
    "ReviewError",
    "ReviewItem",
    "ReviewProgress",
    "read_review",
    "review_items",
    "review_progress",
    "save_decisions",
    "visible",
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
HOW_TO_SHEET = "How to review"
HOW_TO = (
    "How to review (decisions of 18/12/2026 and 30/12/2026)",
    "1. On the Review sheet, write only in the Decision column.",
    "2. Write accept to replace the value by its code, or reject to keep it in clear text.",
    "3. A yellow Decision cell must be filled in: the value is a name or a place that is not"
    " certain. The review is refused while one is empty. Any other empty cell means accept.",
    "4. Never clear, delete, sort or add a row: a missing or changed row stops the run.",
    "   A character that cannot be seen is shown as <U+XXXX> (for example <U+00AD>, a"
    " soft hyphen); the value itself is unchanged.",
    "5. To replace a term that was not found, write it on the Add sheet, with its category.",
    "6. Save this file under its own name, review.xlsx, in the run folder. A copy or an"
    " export under another name is not read; delete it, or purge the run.",
    "The other columns are protected against accidental changes.",
)
CONTEXT_CHARS = 40
MAX_TERM = 200
_UNCERTAIN = (
    "presidio:",
    UNSURE_TOWN_METHOD,
    UNSURE_POSTCODE_METHOD,
    STREET_METHOD,
    STREET_BY_FORM_METHOD,
    TOWN_BY_ADDRESS_METHOD,
    RULE_METHODS,
)
"""Methods that do not suffice to replace a value without a decision."""
_ONLY_WHERE_FOUND = (
    UNSURE_TOWN_METHOD,
    SHORT_LABEL_METHOD,
    POSTCODE_METHOD,
    UNSURE_POSTCODE_METHOD,
    POSTCODE_COLUMN_METHOD,
    YEAR_COLUMN_METHOD,
    BIRTH_YEAR_METHOD,
)
"""Methods whose value is another word or number elsewhere in the document."""
_TO_DECIDE_COLOUR = "FFF2AB"
_DECISIONS = {"": False, "accept": False, "reject": True}


_INVISIBLE = frozenset(("Cc", "Cf", "Cn", "Co", "Cs", "Zl", "Zp", "Zs"))


def visible(text: str) -> str:
    """*text* with each character that cannot be seen written as ``<U+XXXX>``.

    Ordinary spaces (U+0020) are kept. The form is only shown in the review file and
    compared when it is read back; it is never turned back into a value.
    """
    return "".join(
        f"<U+{ord(char):04X}>" if char != " " and unicodedata.category(char) in _INVISIBLE else char
        for char in text
    )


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
    def everywhere(self) -> bool:
        """True when an accept replaces the value at every occurrence (FR-40).

        A town whose name is also a common word is replaced only where it was found,
        that is where it has a capital letter: "Tours" and not "tours". So is a company
        name of a single word (FR-83), the postcode of another country: "2018" in an
        address, not the year 2018 (FR-89), and the postcode or year of a column.
        """
        return searched_everywhere(self.value) and not any(
            method.startswith(_ONLY_WHERE_FOUND) for method in self.methods
        )

    @property
    def to_decide(self) -> bool:
        """True when no certain method found the value: a person decides (FR-40)."""
        return all(method.startswith(_UNCERTAIN) for method in self.methods)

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
    """The decisions read back: rejected codes and added terms.

    *accepted* holds the codes accepted in words, not those left without a decision.
    """

    rejected: frozenset[str]
    additions: tuple[Addition, ...]
    accepted: frozenset[str] = frozenset()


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


def write_review(run_dir: Path, items: Sequence[ReviewItem], *, outputs: Path) -> Path:
    """Write ``review.xlsx`` in the run folder *run_dir* (mode 0600, never replaced).

    The review file holds original values: it is refused in *outputs*, checked by
    the identity of the folder actually written to, not by its name (SR-05).
    Rows are sorted by category, then in order of first occurrence (FR-40).
    """
    if run_dir.parent.name != "runs":
        raise ReviewError("the review file is written only in a run folder (SR-05)")
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill, Protection
    from openpyxl.worksheet.datavalidation import DataValidation

    items = sorted(items, key=lambda item: item.category)  # stable: order kept inside each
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
                visible(item.value),
                item.occurrences,
                visible(item.context),
                "accept (denylist)" if item.locked else "",
            ]
        )
        # A value is always text, never a formula, without altering it (FR-40).
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"
    choices = DataValidation(type="list", formula1='"accept,reject"', allow_blank=True)
    sheet.add_data_validation(choices)
    if items:
        choices.add(f"H2:H{len(items) + 1}")
    for column, width in zip("ABCDEFGH", (6, 14, 24, 18, 30, 12, 70, 18), strict=True):
        sheet.column_dimensions[column].width = width
    # Only the Decision column can be written (a sheet protection without password,
    # against accidental changes; denylist matches stay locked).
    sheet["H1"].comment = Comment(
        "accept: replaced. reject: kept in clear text. Fill in every yellow cell; another"
        " empty cell means accept. Never clear or delete a row. See the sheet 'How to"
        " review'.",
        "Secretum",
    )
    for row, item in enumerate(items, start=2):
        if not item.locked:
            sheet.cell(row=row, column=8).protection = Protection(locked=False)
        if item.to_decide:
            sheet.cell(row=row, column=8).fill = PatternFill("solid", fgColor=_TO_DECIDE_COLOUR)
    sheet.protection.sheet = True
    sheet.protection.formatColumns = False
    additions = workbook.create_sheet(ADD_SHEET)
    additions.append(ADD_HEADERS)
    for cell in additions[1]:
        cell.font = Font(bold=True)
    how_to = workbook.create_sheet(HOW_TO_SHEET)
    for line in HOW_TO:
        how_to.append([line])
    how_to["A1"].font = Font(bold=True)
    how_to.column_dimensions["A"].width = 110
    buffer = io.BytesIO()
    workbook.save(buffer)
    try:
        write_new_bytes(run_dir, REVIEW_NAME, buffer.getvalue(), forbidden=outputs)
    except InsideForbiddenFolder:
        message = "the review file is never written in the outputs folder (SR-05)"
        raise ReviewError(message) from None
    return run_dir / REVIEW_NAME


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_review(
    path: Path, items: Sequence[ReviewItem], *, unfinished: bool = False
) -> ReviewDecisions:
    """The decisions of the review file *path* written for *items* (FR-40, SR-11).

    With *unfinished*, a row that needs a decision may still have none: the review is
    opened again, not applied.
    """
    try:
        from openpyxl import load_workbook

        # Not read_only: that mode trusts the sheet's <dimension> tag, which some
        # applications leave out, and could then drop rows.
        workbook = load_workbook(path, data_only=True)
        if REVIEW_SHEET not in workbook.sheetnames:
            raise ReviewError("the review file has no Review sheet")
        rows = _rows(workbook[REVIEW_SHEET])
        add_rows = _rows(workbook[ADD_SHEET]) if ADD_SHEET in workbook.sheetnames else []
    except ReviewError:
        raise
    except Exception:  # noqa: BLE001 - any failure to read stops the run, quoting nothing
        raise ReviewError("the review file cannot be read") from None
    accepted, rejected = _decided(rows, items, unfinished=unfinished)
    return ReviewDecisions(rejected, _additions(add_rows), accepted)


@dataclass(frozen=True)
class ReviewProgress:
    """How far a review is: numbers only."""

    accepted: int
    rejected: int
    undecided: int
    """Values that need a decision and have none."""


def _progress(sheet: "Worksheet", additions: Sequence[Addition] = ()) -> ReviewProgress:
    """A value refused in one category and added in another is not kept in clear text."""
    added = {normalise_term(visible(addition.term)) for addition in additions}
    accepted = rejected = undecided = 0
    for _, row in _rows(sheet)[1:]:
        cells = (row + ("",) * len(HEADERS))[: len(HEADERS)]
        methods, decision = cells[2].split(", "), cells[7].casefold()
        if decision == "reject":
            rejected += normalise_term(cells[4]) not in added
        elif not decision and all(method.startswith(_UNCERTAIN) for method in methods):
            undecided += 1
        else:
            accepted += 1
    return ReviewProgress(accepted, rejected, undecided)


def review_progress(path: Path) -> ReviewProgress:
    """How far the review file *path* is, without reading the document again."""
    try:
        from openpyxl import load_workbook

        return _progress(load_workbook(path, data_only=True)[REVIEW_SHEET])
    except Exception:  # noqa: BLE001 - any failure to read, quoting nothing
        raise ReviewError("the review file cannot be read") from None


def save_decisions(
    path: Path, decisions: Mapping[int, str], additions: Sequence[Addition]
) -> ReviewProgress:
    """Write in the review file *path* what a person decided in the window (FR-87).

    *decisions* gives ``accept``, ``reject`` or an empty text by row ID; the rows it
    does not name keep their decision. *additions* replace the terms of the Add sheet.
    The file stays the only record of the decisions, whether they are taken here or in
    a spreadsheet; it is read and verified again when they are applied.
    """
    _additions([(1, ADD_HEADERS), *((2, (a.term, a.category)) for a in additions)])
    if any(decision not in _DECISIONS for decision in decisions.values()):
        raise ReviewError("a decision must be accept, reject or empty")
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(path)
        sheet, add_sheet = workbook[REVIEW_SHEET], workbook[ADD_SHEET]
    except Exception:  # noqa: BLE001 - any failure to read, quoting nothing
        raise ReviewError("the review file cannot be read") from None
    left = {str(number): decision for number, decision in decisions.items()}
    for row in sheet.iter_rows(min_row=2, max_col=len(HEADERS)):
        decision = left.pop(_text(row[0].value), None)
        if decision is None:
            continue
        if "denylist" in _text(row[2].value).split(", "):
            raise ReviewError("a denylist match cannot be rejected (FR-40)")
        row[7].value = decision or None
    if left:
        raise ReviewError("a decision is not about a row of this run")
    add_sheet.delete_rows(2, add_sheet.max_row)
    for number, addition in enumerate(additions, start=2):
        for column, value in enumerate((addition.term, addition.category), start=1):
            cell = add_sheet.cell(row=number, column=column, value=value)
            cell.data_type = "s"  # never a formula
    progress = _progress(sheet, additions)
    buffer = io.BytesIO()
    workbook.save(buffer)
    atomic_write_bytes(path, buffer.getvalue())
    return progress


Row = tuple[int, tuple[str, ...]]
"""A non-blank row: its number in the spreadsheet, and its cells as text."""


def _rows(sheet: "Worksheet") -> list[Row]:
    return [
        (number, cells)
        for number, row in enumerate(sheet.iter_rows(values_only=True), start=1)
        if any(cells := tuple(_text(v) for v in row))
    ]


def _decided(
    rows: list[Row], items: Sequence[ReviewItem], *, unfinished: bool
) -> tuple[frozenset[str], frozenset[str]]:
    """The codes accepted in words, and the codes rejected."""
    if not rows or rows[0][1][: len(HEADERS)] != HEADERS:
        raise ReviewError("the columns of the Review sheet were changed")
    by_id = {str(item.item_id): item for item in items}
    seen: set[str] = set()
    accepted: set[str] = set()
    rejected: set[str] = set()
    undecided: list[int] = []
    for number, row in rows[1:]:
        cells = (row + ("",) * len(HEADERS))[: len(HEADERS)]
        item = by_id.get(cells[0])
        if item is None or cells[0] in seen:
            raise ReviewError(f"row {number} of the Review sheet is not a row of this run")
        seen.add(cells[0])
        expected = (
            item.category,
            ", ".join(item.methods),
            item.code,
            unicodedata.normalize("NFC", visible(item.value.strip())),
            str(item.occurrences),
        )
        found = (cells[1], cells[2], cells[3], unicodedata.normalize("NFC", cells[4]), cells[5])
        if found != expected:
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
        elif decision:
            accepted.add(item.code)
        if not decision and item.to_decide:
            undecided.append(number)
    if len(seen) != len(by_id):
        raise ReviewError("rows are missing from the Review sheet")
    if undecided and not unfinished:
        raise ReviewError(
            f"{len(undecided)} name(s) or place(s) have no decision yet: write accept or"
            f" reject in each yellow cell of the Decision column (the first is on row"
            f" {undecided[0]})"
        )
    return frozenset(accepted), frozenset(rejected)


def _additions(rows: list[Row]) -> tuple[Addition, ...]:
    if not rows:
        return ()
    if rows[0][1][: len(ADD_HEADERS)] != ADD_HEADERS:
        raise ReviewError("the columns of the Add sheet were changed")
    found: list[Addition] = []
    seen: set[str] = set()
    for number, row in rows[1:]:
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
        key = normalise_term(term)
        if key in seen:
            raise ReviewError(f"row {number} of the Add sheet: the term is already added")
        seen.add(key)
        found.append(Addition(term, category))
    return tuple(found)
