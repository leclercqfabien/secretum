# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Code assignment and the mapping table of a run (FR-17, FR-20, FR-22, SR-01).

:class:`CodeBook` gives each value its code for one run:

- a value that matches a denylist term or variant gets the code of the denylist
  (FR-17), whatever method detected it;
- any other value gets the next free number of its category, after the numbers
  already used by the denylist, in the order in which values are presented, so a
  replay with the same input gives the same codes (FR-49);
- two spellings that list matching treats as equal (FR-06) are the same value, and
  keep the first code they received (FR-20).

The mapping table is written as ``mapping.json``: plain JSON, not encrypted
(SR-01, decision of 16 December 2026), with mode 0600 in the run folder. Its
SHA-256 is returned when it is saved and checked when it is read.
"""

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from secretum.codes import CATEGORIES, TWO_DIGIT_CATEGORIES, code_category, is_valid_code
from secretum.detect.lists import Denylist
from secretum.detect.normalise import LINE_BREAKS, REMOVED, normalise_term
from secretum.review import Occurrence
from secretum.storage import atomic_write_bytes

__all__ = [
    "MAPPING_FORMAT",
    "CodeBook",
    "CodeSpaceExhausted",
    "MappingError",
    "MappingTable",
    "clean_value",
    "load_mapping",
    "save_mapping",
]

MAPPING_FORMAT = "secretum-mapping/1"


class CodeSpaceExhausted(Exception):
    """A category has no free code left (99 sites or investigators, 9999 others)."""


class MappingError(Exception):
    """A mapping table is missing, altered or malformed. The message quotes no value."""


def _number(code: str) -> int:
    inner = code[1:-1]
    _, _, digits = inner.partition("_")
    return int(digits) if digits else 0


def _format(category: str, number: int) -> str:
    width = 2 if category in TWO_DIGIT_CATEGORIES else 4
    if number >= 10**width:
        raise CodeSpaceExhausted(f"no code left in category {category}")
    return f"{{{category}_{number:0{width}d}}}"


@dataclass(frozen=True)
class MappingTable:
    """Code -> original value, with the category of each code."""

    run_id: str
    study: str
    codes: dict[str, str]
    categories: dict[str, str]


@dataclass(frozen=True)
class UnitStart:
    """A text of the file, and the index of the first occurrence that stands in it."""

    part: str
    text: str = field(repr=False)
    names: bool
    first: int


class CodeBook:
    """Codes of one run."""

    def __init__(self, denylist: Denylist, *, record: bool = False) -> None:
        """With *record*, every replacement is kept in :attr:`occurrences`, for the
        review file (FR-40)."""
        self.occurrences: list[Occurrence] = []
        self.units: list[UnitStart] = []
        self._record = record
        self._by_value: dict[str, str] = {}
        self._canonical: dict[str, str] = {}
        self._category_of: dict[str, str] = {}
        self._next: dict[str, int] = dict.fromkeys(CATEGORIES, 1)
        self._mapping: dict[str, str] = {}
        for entry in denylist.entries:
            self._next[entry.category] = max(self._next[entry.category], _number(entry.code) + 1)
            self._canonical.setdefault(entry.code, entry.term)
            self._category_of[entry.code] = entry.category
            for form in entry.forms:
                self._by_value.setdefault(normalise_term(form), entry.code)

    def code_for(self, value: str, category: str) -> str:
        """Return the code of *value*, assigning one if needed."""
        if category not in CATEGORIES:
            raise ValueError("unknown category")
        key = normalise_term(value)
        if not key:
            raise ValueError("empty value")
        code = self._by_value.get(key)
        if code is None:
            code = _format(category, self._next[category])
            self._next[category] += 1
            self._by_value[key] = code
            self._category_of[code] = category
        if code not in self._mapping:
            # A denylist code restores to the term of its line; another code to the
            # first spelling met in the run, without line breaks or invisible marks.
            self._mapping[code] = self._canonical.get(code, clean_value(value))
        return code

    def note(self, text: str, start: int, end: int, category: str, method: str, code: str) -> None:
        """Record that ``text[start:end]`` becomes *code* (only with ``record``)."""
        if self._record:
            self.occurrences.append(Occurrence(text, start, end, category, method, code))

    def start_unit(self, part: str, text: str, *, names: bool = True) -> None:
        """The occurrences noted from now on are in this text (only with ``record``)."""
        if self._record:
            self.units.append(UnitStart(part, text, names, len(self.occurrences)))

    def seed(self, value: str, category: str, code: str) -> None:
        """Give *value* the *code* proposed in the review file, before any other.

        Values accepted in the review keep the code the user saw (FR-40); numbers
        of rejected values are not given again.
        """
        if category not in CATEGORIES or code_category(code) != category:
            raise ValueError("code of another category")
        self._by_value.setdefault(normalise_term(value), code)
        self._category_of.setdefault(code, category)
        self.reserve(code)

    def reserve(self, code: str) -> None:
        """Never give the number of *code* to another value of its category."""
        category = code_category(code)
        if category is not None and category in self._next:
            self._next[category] = max(self._next[category], _number(code) + 1)

    def table(self, run_id: str, study: str) -> MappingTable:
        """The mapping table of the codes used so far."""
        codes = dict(sorted(self._mapping.items()))
        return MappingTable(run_id, study, codes, {c: self._category_of[c] for c in codes})


def _serialise(table: MappingTable) -> bytes:
    document = {
        "format": MAPPING_FORMAT,
        "run_id": table.run_id,
        "study": table.study,
        "codes": {
            code: {"value": value, "category": table.categories[code]}
            for code, value in table.codes.items()
        },
    }
    return (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def clean_value(value: str) -> str:
    """The spelling stored for restore: invisible characters dropped, a hyphen at a
    line end joined, and every run of spaces or line breaks made one space.

    It follows the rules of :func:`secretum.detect.normalise.normalise` without
    folding case or accents, so that ``normalise_term(clean_value(v))`` is always
    ``normalise_term(v)`` (FR-06).
    """
    out: list[str] = []
    pending_space = pending_break = False
    for char in value:
        if char in REMOVED:
            continue
        if char.isspace():
            pending_space = True
            pending_break = pending_break or char in LINE_BREAKS
            continue
        if pending_space:
            after_hyphen = bool(out) and pending_break and normalise_term(out[-1]) == "-"
            if out and not after_hyphen:
                out.append(" ")
            pending_space = pending_break = False
        out.append(char)
    return "".join(out)


def save_mapping(table: MappingTable, path: Path) -> str:
    """Write the mapping table (mode 0600, atomic) and return its SHA-256 (SR-01)."""
    data = _serialise(table)
    atomic_write_bytes(path, data)
    return hashlib.sha256(data).hexdigest()


def load_mapping(path: Path, expected_sha256: str) -> MappingTable:
    """Read a mapping table, refusing it if its SHA-256 differs from the recorded one."""
    try:
        data = path.read_bytes()
    except OSError:
        raise MappingError("the mapping table is missing or unreadable") from None
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise MappingError("the mapping table has changed since the run (SR-01)")
    try:
        document = json.loads(data.decode("utf-8"))
        if document["format"] != MAPPING_FORMAT:
            raise MappingError("unknown mapping table format")
        codes: dict[str, str] = {}
        categories: dict[str, str] = {}
        for code, item in document["codes"].items():
            if not is_valid_code(code) or not isinstance(item["value"], str):
                raise MappingError("the mapping table is malformed")
            category = item["category"]
            if not isinstance(category, str) or code_category(code) != category:
                raise MappingError("the mapping table is malformed")
            codes[code] = item["value"]
            categories[code] = category
        run_id, study = document["run_id"], document["study"]
        if not isinstance(run_id, str) or not isinstance(study, str):
            raise MappingError("the mapping table is malformed")
        return MappingTable(run_id, study, codes, categories)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise MappingError("the mapping table is malformed") from None
