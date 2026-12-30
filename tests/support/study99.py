# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Reader of the STUDY-99 ground truth (``tests/fixtures/study99/expected/``).

The reader is strict: an unknown key, category, part, method or release, or a code
that does not follow FR-21, raises :class:`GroundTruthError`. Tests that measure
detection, replacement and restore read the expected values through this module
only, so that a malformed ground truth cannot silently weaken a test.

The format is described in ``tests/fixtures/study99/README.md``. Every value in it
is fictitious.
"""

import json
import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

__all__ = [
    "CATEGORIES",
    "FIXTURE_ROOT",
    "PARTS",
    "Anomaly",
    "DenylistLine",
    "Entity",
    "GroundTruth",
    "GroundTruthError",
    "MustKeep",
    "RestoreExpectation",
    "all_entities",
    "code_is_valid",
    "load_all",
    "load_ground_truth",
    "load_restore_expectation",
    "normalise_term",
    "read_denylist",
    "source_files",
]

FIXTURE_ROOT = Path(__file__).resolve().parent.parent / "fixtures" / "study99"
STUDY = "STUDY-99"

Release = Literal["v1.0", "v1.1"]
Method = Literal["denylist", "detection"]

# Appendix A of the SRS, plus AGE, which v1.0 is not required to detect (FR-09, v1.1).
CATEGORIES = frozenset(
    {
        "SPONSOR", "PRODUCT", "STUDY", "SITE", "INVESTIGATOR", "PERSON", "PATIENT", "DATE",
        "EMAIL", "PHONE", "NIR", "ADDRESS", "POSTCODE", "LOCATION", "ID", "INITIALS", "TERM",
        "CRO", "VENDOR", "AGE",
    }
)  # fmt: skip
V11_ONLY_CATEGORIES = frozenset({"AGE"})
TWO_DIGIT_CATEGORIES = frozenset({"SITE", "INVESTIGATOR"})
PARTS = frozenset(
    {
        "body", "header", "footer", "footnotes", "comments", "comment-author",
        "revision-author", "tracked-insertion", "tracked-deletion", "field", "hyperlink",
        "hyperlink-target", "textbox", "alt-text", "properties", "filename", "cells",
        "sheet-name", "hidden-sheet", "formulas", "defined-names", "text",
    }
)  # fmt: skip
RELEASES: frozenset[str] = frozenset({"v1.0", "v1.1"})
ANOMALY_KINDS = frozenset({"altered", "unknown", "missing"})

_CODE = re.compile(r"\{(?P<category>[A-Z]+)(?:_(?P<number>\d+))?\}")


class GroundTruthError(ValueError):
    """The ground truth does not follow the documented format."""


def code_is_valid(code: str, category: str | None = None) -> bool:
    """Check a code against FR-21: 2 digits for SITE and INVESTIGATOR, 4 otherwise.

    The unnumbered form (``{SPONSOR}``) is allowed, as in a denylist.
    """
    match = _CODE.fullmatch(code)
    if match is None or match["category"] not in CATEGORIES:
        return False
    if category is not None and match["category"] != category:
        return False
    number = match["number"]
    if number is None:
        return True
    expected = 2 if match["category"] in TWO_DIGIT_CATEGORIES else 4
    return len(number) == expected and int(number) > 0


@dataclass(frozen=True)
class Entity:
    """A value that shall be replaced."""

    part: str
    category: str
    value: str
    occurrences: int
    method: Method
    release: Release
    expected_code: str | None = None
    note: str | None = None

    @property
    def parts(self) -> tuple[str, ...]:
        """Parts of the file; ``body+tracked-insertion`` spans two parts."""
        return tuple(self.part.split("+"))


@dataclass(frozen=True)
class MustKeep:
    """A value that shall not be replaced (allowlist and traps)."""

    part: str
    value: str
    occurrences: int


@dataclass(frozen=True)
class GroundTruth:
    """Ground truth of one source file."""

    file: str
    entities: tuple[Entity, ...]
    must_keep: tuple[MustKeep, ...]
    notes: tuple[str, ...]

    @property
    def source(self) -> Path:
        return FIXTURE_ROOT / "source" / self.file

    def entities_for(self, release: Release = "v1.0") -> tuple[Entity, ...]:
        """Entities that the given release is required to replace."""
        order = sorted(RELEASES)
        return tuple(e for e in self.entities if order.index(e.release) <= order.index(release))


@dataclass(frozen=True)
class Anomaly:
    """An anomaly that restore shall report (FR-23)."""

    kind: Literal["altered", "unknown", "missing"]
    reason: str
    found: str | None = None
    likely_code: str | None = None
    code: str | None = None


@dataclass(frozen=True)
class RestoreExpectation:
    """Expected result of restoring ``source/restore/returned.md``."""

    file: str
    expected_restored_text: str
    restored: dict[str, int]
    anomalies: tuple[Anomaly, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class DenylistLine:
    """One line of ``lists/denylist.txt`` (format of FR-10), read for test consistency."""

    term: str
    category: str
    code: str
    variants: tuple[str, ...]

    @property
    def forms(self) -> tuple[str, ...]:
        return (self.term, *self.variants)


def _keys(data: dict[str, Any], required: set[str], optional: set[str], where: str) -> None:
    missing = required - data.keys()
    unknown = data.keys() - required - optional
    if missing:
        raise GroundTruthError(f"{where}: missing keys {sorted(missing)}")
    if unknown:
        raise GroundTruthError(f"{where}: unknown keys {sorted(unknown)}")


def _positive_int(value: Any, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise GroundTruthError(f"{where}: occurrences must be a positive integer")
    return value


def _part(value: Any, where: str) -> str:
    if not isinstance(value, str) or not all(p in PARTS for p in value.split("+")):
        raise GroundTruthError(f"{where}: unknown part {value!r}")
    return value


def _string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise GroundTruthError(f"{where}: expected a non-empty string")
    return value


def _strings(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise GroundTruthError(f"{where}: expected a list of strings")
    return tuple(_string(item, where) for item in value)


def _header(data: Any, where: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise GroundTruthError(f"{where}: expected an object")
    if data.get("study") != STUDY or data.get("fictitious") is not True:
        raise GroundTruthError(f"{where}: not marked as fictitious {STUDY} data")
    return data


def _entity(data: Any, where: str) -> Entity:
    if not isinstance(data, dict):
        raise GroundTruthError(f"{where}: expected an object")
    _keys(
        data,
        {"part", "category", "value", "occurrences", "method", "release"},
        {"expected_code", "note"},
        where,
    )
    category = data["category"]
    if category not in CATEGORIES:
        raise GroundTruthError(f"{where}: unknown category {category!r}")
    method = data["method"]
    if method not in ("denylist", "detection"):
        raise GroundTruthError(f"{where}: unknown method {method!r}")
    release = data["release"]
    if release not in RELEASES:
        raise GroundTruthError(f"{where}: unknown release {release!r}")
    if category in V11_ONLY_CATEGORIES and release != "v1.1":
        raise GroundTruthError(f"{where}: category {category} is v1.1 only")
    code = data.get("expected_code")
    if method == "denylist":
        if not isinstance(code, str) or not code_is_valid(code, category):
            raise GroundTruthError(f"{where}: denylist entity needs a valid expected_code")
    elif code is not None:
        raise GroundTruthError(f"{where}: a detected entity has no fixed code")
    note = data.get("note")
    return Entity(
        part=_part(data["part"], where),
        category=category,
        value=_string(data["value"], where),
        occurrences=_positive_int(data["occurrences"], where),
        method=method,
        release=release,
        expected_code=code,
        note=None if note is None else _string(note, where),
    )


def _must_keep(data: Any, where: str) -> MustKeep:
    if not isinstance(data, dict):
        raise GroundTruthError(f"{where}: expected an object")
    _keys(data, {"part", "value", "occurrences"}, set(), where)
    return MustKeep(
        part=_part(data["part"], where),
        value=_string(data["value"], where),
        occurrences=_positive_int(data["occurrences"], where),
    )


def load_ground_truth(path: Path) -> GroundTruth:
    """Read and validate one ``expected/<file>.json``."""
    where = path.name
    data = _header(json.loads(path.read_text(encoding="utf-8")), where)
    _keys(data, {"file", "study", "fictitious", "entities", "must_keep", "notes"}, set(), where)
    file = _string(data["file"], where)
    if path.name != f"{file}.json":
        raise GroundTruthError(f"{where}: file name does not match {file!r}")
    if not isinstance(data["entities"], list) or not isinstance(data["must_keep"], list):
        raise GroundTruthError(f"{where}: entities and must_keep must be lists")
    return GroundTruth(
        file=file,
        entities=tuple(_entity(e, f"{where} entity {i}") for i, e in enumerate(data["entities"])),
        must_keep=tuple(
            _must_keep(m, f"{where} must_keep {i}") for i, m in enumerate(data["must_keep"])
        ),
        notes=_strings(data["notes"], where),
    )


def _ground_truth_paths(root: Path) -> Iterator[Path]:
    for path in sorted((root / "expected").glob("*.json")):
        if path.name != "restore-returned.json":
            yield path


def load_all(root: Path = FIXTURE_ROOT) -> dict[str, GroundTruth]:
    """Read every ground truth file, by source file name."""
    truths = [load_ground_truth(path) for path in _ground_truth_paths(root)]
    return {truth.file: truth for truth in truths}


def source_files(root: Path = FIXTURE_ROOT) -> list[str]:
    """Source files that need a ground truth (the restore set has its own)."""
    return sorted(p.name for p in (root / "source").iterdir() if p.is_file())


def _anomaly(data: Any, where: str) -> Anomaly:
    if not isinstance(data, dict):
        raise GroundTruthError(f"{where}: expected an object")
    _keys(data, {"kind", "reason"}, {"found", "likely_code", "code"}, where)
    kind = data["kind"]
    if kind not in ANOMALY_KINDS:
        raise GroundTruthError(f"{where}: unknown anomaly kind {kind!r}")
    likely = data.get("likely_code")
    code = data.get("code")
    for value in (likely, code):
        if value is not None and not code_is_valid(value):
            raise GroundTruthError(f"{where}: invalid code {value!r}")
    if kind == "missing" and code is None:
        raise GroundTruthError(f"{where}: a missing anomaly names its code")
    if kind != "missing" and data.get("found") is None:
        raise GroundTruthError(f"{where}: an {kind} anomaly gives the text found")
    found = data.get("found")
    return Anomaly(
        kind=kind,
        reason=_string(data["reason"], where),
        found=None if found is None else _string(found, where),
        likely_code=likely,
        code=code,
    )


def load_restore_expectation(root: Path = FIXTURE_ROOT) -> RestoreExpectation:
    """Read and validate ``expected/restore-returned.json``."""
    path = root / "expected" / "restore-returned.json"
    where = path.name
    data = _header(json.loads(path.read_text(encoding="utf-8")), where)
    _keys(
        data,
        {"file", "study", "fictitious", "expected_restored_text", "restored", "anomalies",
         "notes"},
        set(),
        where,
    )  # fmt: skip
    restored = data["restored"]
    if not isinstance(restored, dict) or not all(
        isinstance(k, str) and code_is_valid(k) for k in restored
    ):
        raise GroundTruthError(f"{where}: restored must map valid codes to counts")
    if not isinstance(data["anomalies"], list):
        raise GroundTruthError(f"{where}: anomalies must be a list")
    return RestoreExpectation(
        file=_string(data["file"], where),
        expected_restored_text=_string(data["expected_restored_text"], where),
        restored={k: _positive_int(v, f"{where} {k}") for k, v in restored.items()},
        anomalies=tuple(
            _anomaly(a, f"{where} anomaly {i}") for i, a in enumerate(data["anomalies"])
        ),
        notes=_strings(data["notes"], where),
    )


def read_denylist(path: Path) -> list[DenylistLine]:
    """Read a denylist in the FR-10 format: ``term ; category ; code ; variant | variant``."""
    lines: list[DenylistLine] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        fields = [field.strip() for field in text.split(";")]
        if len(fields) not in (3, 4):
            raise GroundTruthError(f"{path.name} line {number}: expected 3 or 4 fields")
        term, category, code = fields[:3]
        variants = tuple(v.strip() for v in fields[3].split("|")) if len(fields) == 4 else ()
        if not code_is_valid(code, category):
            raise GroundTruthError(f"{path.name} line {number}: invalid code")
        lines.append(DenylistLine(term, category, code, variants))
    return lines


def normalise_term(value: str) -> str:
    """Fold case, accents, soft hyphens and spacing, for consistency checks only."""
    value = value.replace("­", "")
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


def all_entities(truths: Iterable[GroundTruth]) -> Iterator[tuple[GroundTruth, Entity]]:
    """Every (ground truth, entity) pair."""
    for truth in truths:
        for entity in truth.entities:
            yield truth, entity
