# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Restore: original values back into a text returned from outside (FR-23, FR-26, FR-27).

Restore is deterministic. Only a code written exactly as in the mapping table is
replaced by its original value. Everything that looks like a damaged code is
reported and left as it is, never corrected by guess (FR-23):

- **altered**: a code with a missing brace, a changed number of digits, a changed
  case, inserted spaces or a translated category, whose likely code is in the run;
- **unknown**: a well-formed code that is not in the mapping table;
- **missing**: a code of the neutralised file that appears neither exactly nor in
  an altered form in the returned text.

The restore report names codes only, never an original value (FR-27).
"""

import os
import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from secretum.replace.codes import CATEGORIES, TWO_DIGIT_CATEGORIES, code_category

__all__ = [
    "Anomaly",
    "RestoreResult",
    "UnsupportedEncoding",
    "UnsupportedFormat",
    "codes_in",
    "restore_report",
    "restore_text",
    "restore_text_file",
    "restored_path",
]

AnomalyKind = Literal["altered", "unknown", "missing"]

# Category names a model may write instead of the code's own (French, English plural).
TRANSLATIONS: dict[str, str] = {
    "PROMOTEUR": "SPONSOR",
    "SPONSORS": "SPONSOR",
    "PRODUIT": "PRODUCT",
    "PRODUCTS": "PRODUCT",
    "ETUDE": "STUDY",
    "ESSAI": "STUDY",
    "TRIAL": "STUDY",
    "CENTRE": "SITE",
    "CENTER": "SITE",
    "SITES": "SITE",
    "INVESTIGATEUR": "INVESTIGATOR",
    "INVESTIGATRICE": "INVESTIGATOR",
    "PERSONNE": "PERSON",
    "NOM": "PERSON",
    "NAME": "PERSON",
    "PARTICIPANT": "PATIENT",
    "SUJET": "PATIENT",
    "SUBJECT": "PATIENT",
    "COURRIEL": "EMAIL",
    "MAIL": "EMAIL",
    "TELEPHONE": "PHONE",
    "TEL": "PHONE",
    "ADRESSE": "ADDRESS",
    "LIEU": "LOCATION",
    "VILLE": "LOCATION",
    "CITY": "LOCATION",
    "PLACE": "LOCATION",
    "IDENTIFIANT": "ID",
    "INITIALES": "INITIALS",
    "TERME": "TERM",
}

_LETTERS = r"[^\W\d_]+"
_CANDIDATE = re.compile(
    rf"\{{(?P<a_open>\s*)(?P<a_cat>{_LETTERS})(?:_(?P<a_num>\d+))?(?P<a_close>\s*)\}}"
    rf"|(?<![\w{{])(?P<b_cat>{_LETTERS})_(?P<b_num>\d+)\}}"
    rf"|\{{(?P<c_cat>{_LETTERS})_(?P<c_num>\d+)(?![\w}}])"
    rf"|(?<![\w{{])(?P<d_cat>[A-Z]+)_(?P<d_num>\d+)(?![\w}}])"
)
_VALID = re.compile(r"\{[A-Z]+(?:_[0-9]+)?\}")


class UnsupportedFormat(Exception):
    """The returned file's format is not supported by restore in this release (FR-26)."""


@dataclass(frozen=True)
class Anomaly:
    """A code problem found in the returned text, described by codes only."""

    kind: AnomalyKind
    reason: str
    found: str | None = None
    likely_code: str | None = None
    code: str | None = None


@dataclass(frozen=True)
class RestoreResult:
    """Restored text, counts of restored codes, and anomalies."""

    text: str
    restored: dict[str, int]
    anomalies: tuple[Anomaly, ...] = field(default_factory=tuple)

    def restored_by_category(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for code, count in self.restored.items():
            counts[code_category(code) or "UNKNOWN"] += count
        return dict(sorted(counts.items()))


def codes_in(text: str) -> set[str]:
    """Well-formed codes present in *text*."""
    return {match.group(0) for match in _VALID.finditer(text) if code_category(match.group(0))}


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).upper()


def _analyse(match: re.Match[str]) -> tuple[str | None, list[str]]:
    """Return the likely code of a candidate and the reasons it differs from it."""
    reasons: list[str] = []
    if match["a_cat"] is not None:
        category, number = match["a_cat"], match["a_num"]
        if match["a_open"] or match["a_close"]:
            reasons.append("spaces inserted")
    elif match["b_cat"] is not None:
        category, number = match["b_cat"], match["b_num"]
        reasons.append("opening brace lost")
    elif match["c_cat"] is not None:
        category, number = match["c_cat"], match["c_num"]
        reasons.append("closing brace lost")
    else:
        category, number = match["d_cat"], match["d_num"]
        reasons.append("braces lost")
    folded = _fold(category)
    if folded != category:
        reasons.append("case changed")
    if folded not in CATEGORIES:
        translated = TRANSLATIONS.get(folded)
        if translated is None:
            return None, reasons
        folded = translated
        reasons.append("category translated")
    if number is None:
        return f"{{{folded}}}", reasons
    width = 2 if folded in TWO_DIGIT_CATEGORIES else 4
    if len(number) != width:
        reasons.append(f"number changed ({width} digits expected)")
    return f"{{{folded}_{int(number):0{width}d}}}", reasons


def restore_text(
    returned: str, mapping: Mapping[str, str], neutralised_codes: Collection[str]
) -> RestoreResult:
    """Restore *returned* with the run's *mapping* (FR-23)."""
    pieces: list[str] = []
    restored: Counter[str] = Counter()
    anomalies: list[Anomaly] = []
    accounted: set[str] = set()
    position = 0
    for match in _CANDIDATE.finditer(returned):
        found = match.group(0)
        pieces.append(returned[position : match.start()])
        position = match.end()
        if found in mapping:
            pieces.append(mapping[found])
            restored[found] += 1
            accounted.add(found)
            continue
        pieces.append(found)
        likely, reasons = _analyse(match)
        if likely is not None and likely in mapping:
            anomalies.append(Anomaly("altered", ", ".join(reasons), found, likely))
            accounted.add(likely)
        elif _VALID.fullmatch(found) and code_category(found):
            anomalies.append(Anomaly("unknown", "code not in the mapping table", found))
        elif likely is not None and match["d_cat"] is None:
            anomalies.append(
                Anomaly("unknown", "code-like text not in the mapping table", found, likely)
            )
        # Other candidates (unbraced words that resolve to no code) are ordinary text.
    pieces.append(returned[position:])
    for code in sorted(set(neutralised_codes) - accounted):
        anomalies.append(
            Anomaly(
                "missing",
                "present in the neutralised file, absent from the returned text",
                code=code,
            )
        )
    return RestoreResult("".join(pieces), dict(sorted(restored.items())), tuple(anomalies))


def restore_report(result: RestoreResult, run_id: str, now: datetime | None = None) -> str:
    """Restore report in Markdown (FR-27): codes and counts only."""
    when = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    lines = [
        "# Secretum restore report",
        "",
        f"- Run ID: {run_id}",
        f"- Date (UTC): {when}",
        f"- Codes restored: {sum(result.restored.values())}",
        f"- Anomalies: {len(result.anomalies)}",
        "",
        "## Codes restored per category",
        "",
        "| Category | Count |",
        "| --- | --- |",
        *(f"| {cat} | {count} |" for cat, count in result.restored_by_category().items()),
        "",
        "## Anomalies",
        "",
        "Altered codes are left as they are in the restored text; correct them by hand.",
        "",
        "| Kind | Found | Likely code | Code | Reason |",
        "| --- | --- | --- | --- | --- |",
    ]
    for anomaly in result.anomalies:
        cells = (anomaly.found, anomaly.likely_code, anomaly.code)
        shown = [f"`{c}`" if c else "" for c in cells]
        lines.append(f"| {anomaly.kind} | {' | '.join(shown)} | {anomaly.reason} |")
    return "\n".join(lines) + "\n"


TEXT_SUFFIXES = frozenset({".txt", ".md", ".markdown"})


def restored_path(sources: Path, returned_name: str, run_id: str) -> Path:
    """Destination of a restored file: ``<sources>/restored/`` (SR-13)."""
    name = Path(returned_name).name
    stem, suffix = Path(name).stem, Path(name).suffix
    return sources / "restored" / f"{stem}.restored-{run_id}{suffix}"


class UnsupportedEncoding(Exception):
    """The returned file is not UTF-8 text; nothing is written (fail-safe)."""


_BOM = b"\xef\xbb\xbf"


def _decode(raw: bytes) -> tuple[str, bool]:
    """Decode UTF-8 with or without BOM, without newline translation."""
    bom = raw.startswith(_BOM)
    try:
        return raw[len(_BOM) :].decode("utf-8") if bom else raw.decode("utf-8"), bom
    except UnicodeDecodeError:
        raise UnsupportedEncoding("the returned file is not UTF-8 text") from None


def _identity(stat: os.stat_result) -> tuple[int, int]:
    return stat.st_dev, stat.st_ino


def _inside(dir_fd: int, outputs: tuple[int, int]) -> bool:
    """Whether the opened directory is *outputs* or lies below it.

    The check walks the real parent chain of the open directory (``..``), so case-
    or normalisation-insensitive names, firmlinks and symbolic links cannot hide it.
    """
    current = os.dup(dir_fd)
    try:
        while True:
            here = _identity(os.fstat(current))
            if here == outputs:
                return True
            parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=current)
            os.close(current)
            current = parent
            if _identity(os.fstat(current)) == here:  # reached the root
                return False
    finally:
        os.close(current)


def _make_private_dirs(directory: Path) -> None:
    """Create *directory* and any missing parent, each with mode 0700."""
    missing: list[Path] = []
    for candidate in (directory, *directory.parents):
        if candidate.exists():
            break
        missing.append(candidate)
    for candidate in reversed(missing):
        candidate.mkdir(mode=0o700, exist_ok=True)


def _write_new(dir_fd: int, name: str, data: bytes) -> None:
    """Write *name* in the open directory, all or nothing; never replace a file."""
    temporary = f".{name}.{os.getpid()}.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(temporary, flags, 0o600, dir_fd=dir_fd)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd, follow_symlinks=False)
    finally:
        os.unlink(temporary, dir_fd=dir_fd)
    os.fsync(dir_fd)


def restore_text_file(
    returned: Path,
    destination: Path,
    mapping: Mapping[str, str],
    neutralised_codes: Collection[str],
    outputs: Path,
) -> RestoreResult:
    """Restore a text or Markdown file (FR-26); other formats come with their readers.

    The encoding (UTF-8, with or without BOM) and every line ending are kept as they
    were in the returned file. The destination shall not be inside the outputs folder
    (SR-13); the file is written whole or not at all, and never replaces a file.
    """
    if returned.suffix.lower() not in TEXT_SUFFIXES:
        raise UnsupportedFormat("this file format cannot be restored in this release")
    message = "a restored file is never written to the outputs folder (SR-13)"
    resolved_out = outputs.resolve(strict=False)
    resolved_dest = destination.resolve(strict=False)
    if resolved_dest == resolved_out or resolved_out in resolved_dest.parents:
        raise ValueError(message)
    text, bom = _decode(returned.read_bytes())
    result = restore_text(text, mapping, neutralised_codes)
    data = (_BOM if bom else b"") + result.text.encode("utf-8")
    _make_private_dirs(destination.parent)
    dir_fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if outputs.exists() and _inside(dir_fd, _identity(os.stat(outputs))):
            raise ValueError(message)
        _write_new(dir_fd, destination.name, data)
    finally:
        os.close(dir_fd)
    return result
