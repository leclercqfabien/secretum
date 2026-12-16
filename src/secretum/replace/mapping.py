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
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from secretum.detect.lists import Denylist
from secretum.detect.normalise import normalise_term
from secretum.replace.codes import CATEGORIES, TWO_DIGIT_CATEGORIES, is_valid_code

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


class CodeBook:
    """Codes of one run."""

    def __init__(self, denylist: Denylist) -> None:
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


def _sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


_INVISIBLE = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff]")
_HYPHEN_BREAK = re.compile(r"([-\u2010\u2011])[ \t]*(?:\r\n|[\r\n\u2028\u2029\u0085])\s*")


def clean_value(value: str) -> str:
    """The spelling stored for restore: invisible characters dropped, a hyphen at a
    line end joined, and every run of spaces or line breaks made one space."""
    value = _INVISIBLE.sub("", value)
    value = _HYPHEN_BREAK.sub(r"\1", value)
    return " ".join(value.split())


def save_mapping(table: MappingTable, path: Path) -> str:
    """Write the mapping table (mode 0600, atomic) and return its SHA-256 (SR-01)."""
    data = _serialise(table)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        _sync_dir(path.parent)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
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
            codes[code] = item["value"]
            categories[code] = str(item["category"])
        return MappingTable(str(document["run_id"]), str(document["study"]), codes, categories)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise MappingError("the mapping table is malformed") from None
