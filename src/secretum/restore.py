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

A missing code that stood only in the document properties is listed as information,
not as an anomaly: some applications, such as Pages, remove the properties of the
files they export (decision of 28/12/2026).

The restore report names codes only, never an original value (FR-27).
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from secretum.codes import CATEGORIES, TWO_DIGIT_CATEGORIES, code_category
from secretum.io.csvfile import CsvError, parse_csv
from secretum.io.docx import WordPackage
from secretum.io.ooxml import Unit, UnsupportedContent
from secretum.io.textfile import decode, encode
from secretum.io.xlsx import ExcelPackage
from secretum.storage import InsideForbiddenFolder, is_inside, make_private_dirs, write_new_bytes

__all__ = [
    "Anomaly",
    "RestoreResult",
    "UnsupportedFormat",
    "codes_in",
    "information_apart",
    "property_only_codes",
    "restore_csv",
    "restore_package",
    "restore_report",
    "restore_text",
    "restore_text_file",
    "restore_units",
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
    """Restored text, counts of restored codes, and anomalies.

    *absent_properties* are the codes that stood only in the properties of the
    neutralised document and are absent from the returned file: information only.
    """

    text: str
    restored: dict[str, int]
    anomalies: tuple[Anomaly, ...] = field(default_factory=tuple)
    absent_properties: tuple[str, ...] = ()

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


def _scan(
    returned: str, mapping: Mapping[str, str]
) -> tuple[list[tuple[int, int, str]], Counter[str], list[Anomaly], set[str]]:
    """Spans of *returned* to restore, codes restored, anomalies and codes accounted for."""
    spans: list[tuple[int, int, str]] = []
    restored: Counter[str] = Counter()
    anomalies: list[Anomaly] = []
    accounted: set[str] = set()
    for match in _CANDIDATE.finditer(returned):
        found = match.group(0)
        if found in mapping:
            spans.append((match.start(), match.end(), mapping[found]))
            restored[found] += 1
            accounted.add(found)
            continue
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
    return spans, restored, anomalies, accounted


def _missing(neutralised_codes: Collection[str], accounted: set[str]) -> list[Anomaly]:
    return [
        Anomaly(
            "missing",
            "present in the neutralised file, absent from the returned text",
            code=code,
        )
        for code in sorted(set(neutralised_codes) - accounted)
    ]


def restore_text(
    returned: str, mapping: Mapping[str, str], neutralised_codes: Collection[str]
) -> RestoreResult:
    """Restore *returned* with the run's *mapping* (FR-23)."""
    spans, restored, anomalies, accounted = _scan(returned, mapping)
    pieces: list[str] = []
    position = 0
    for start, end, value in spans:
        pieces.append(returned[position:start])
        pieces.append(value)
        position = end
    pieces.append(returned[position:])
    anomalies += _missing(neutralised_codes, accounted)
    return RestoreResult("".join(pieces), dict(sorted(restored.items())), tuple(anomalies))


def restore_units(
    units: Sequence[Unit], mapping: Mapping[str, str], neutralised_codes: Collection[str]
) -> RestoreResult:
    """Restore the text units of a Word or Excel package in place (FR-23, FR-26).

    Each unit writes its values back into the parts it came from, keeping the
    formatting of its runs or cells. The result has no text: the package holds it.
    """
    restored: Counter[str] = Counter()
    anomalies: list[Anomaly] = []
    accounted: set[str] = set()
    for view in units:
        # A path view reads underscores as spaces: codes are found in the stored text.
        unit = view.raw or view
        spans, counts, found, codes = _scan(unit.text, mapping)
        if spans:
            unit.apply(spans)
        restored.update(counts)
        anomalies += found
        accounted |= codes
    anomalies += _missing(neutralised_codes, accounted)
    return RestoreResult("", dict(sorted(restored.items())), tuple(anomalies))


def property_only_codes(data: bytes, suffix: str, codes: Collection[str]) -> list[str]:
    """The *codes* that the neutralised file holds in its document properties and
    nowhere else in its content (FR-23). Always empty for a text or CSV file.

    A code also written without its braces (a defined name of a workbook) counts as
    present there, so that in doubt a missing code stays an anomaly.
    """
    if suffix not in OFFICE_SUFFIXES:
        return []
    package = WordPackage(data) if suffix == ".docx" else ExcelPackage(data)
    properties: list[str] = []
    elsewhere: list[str] = []
    for view in package.units():
        unit = view.raw or view
        (properties if unit.part == "properties" else elsewhere).append(unit.text)
    in_properties, content = "\n".join(properties), "\n".join(elsewhere)
    return sorted(code for code in codes if code in in_properties and code[1:-1] not in content)


def information_apart(result: RestoreResult, property_codes: Collection[str]) -> RestoreResult:
    """*result* with the missing *property_codes* as information, not as anomalies."""
    absent = {a.code for a in result.anomalies if a.kind == "missing" and a.code in property_codes}
    return replace(
        result,
        anomalies=tuple(a for a in result.anomalies if a.code is None or a.code not in absent),
        absent_properties=tuple(sorted(code for code in absent if code is not None)),
    )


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
        f"- Codes absent with the document properties (information): "
        f"{len(result.absent_properties)}",
        "",
        "## Codes restored per category",
        "",
    ]
    by_category = result.restored_by_category()
    if by_category:
        lines += ["| Category | Count |", "| --- | --- |"]
        lines += [f"| {cat} | {count} |" for cat, count in by_category.items()]
    else:
        lines.append("None.")
    lines += ["", "## Anomalies", ""]
    if not result.anomalies:
        lines.append("No anomalies found.")
        return "\n".join(lines + _information(result)) + "\n"
    lines += [
        "Altered codes are left as they are in the restored text; correct them by hand.",
        "",
        "| Kind | Found | Likely code | Code | Reason |",
        "| --- | --- | --- | --- | --- |",
    ]
    for anomaly in result.anomalies:
        cells = (anomaly.found, anomaly.likely_code, anomaly.code)
        shown = [f"`{c}`" if c else "" for c in cells]
        lines.append(f"| {anomaly.kind} | {' | '.join(shown)} | {anomaly.reason} |")
    return "\n".join(lines + _information(result)) + "\n"


def _information(result: RestoreResult) -> list[str]:
    if not result.absent_properties:
        return []
    return [
        "",
        "## Information",
        "",
        "These codes stood only in the document properties (title, author, company, …) of"
        " the neutralised file, and the returned file no longer has them. Some"
        " applications, such as Pages, remove the properties. Nothing to correct in the"
        " text.",
        "",
        *(f"- `{code}`" for code in result.absent_properties),
    ]


TEXT_SUFFIXES = frozenset({".txt", ".md", ".markdown"})
CSV_SUFFIXES = frozenset({".csv"})
OFFICE_SUFFIXES = frozenset({".docx", ".xlsx"})


def restore_csv(
    returned: str, mapping: Mapping[str, str], neutralised_codes: Collection[str]
) -> RestoreResult:
    """Restore a CSV text field by field (FR-26).

    Each field is restored on its own, so a restored value never spills into the
    next field; a value that now holds the delimiter, a quote or a line break is
    written quoted. Delimiter, quoting of other fields and line endings are kept.
    """
    table = parse_csv(returned)
    restored: Counter[str] = Counter()
    anomalies: list[Anomaly] = []
    values: list[str] = []
    for cell in table.fields:
        result = restore_text(cell.value, mapping, ())
        values.append(result.text)
        restored.update(result.restored)
        anomalies.extend(result.anomalies)
    accounted = set(restored) | {a.likely_code for a in anomalies if a.kind == "altered"}
    for code in sorted(set(neutralised_codes) - accounted):
        anomalies.append(
            Anomaly(
                "missing",
                "present in the neutralised file, absent from the returned text",
                code=code,
            )
        )
    text = table.rebuild(values, quote_if_needed=True)
    return RestoreResult(text, dict(sorted(restored.items())), tuple(anomalies))


def restore_package(
    data: bytes, suffix: str, mapping: Mapping[str, str], neutralised_codes: Collection[str]
) -> tuple[bytes, RestoreResult]:
    """Restore a returned Word (``.docx``) or Excel (``.xlsx``) file (FR-26).

    The same readers as for neutralisation give every text of the package (body,
    headers, footers, notes, comments, tracked changes, fields, hyperlinks, text
    boxes, properties; cells, sheet names, formulas, defined names), so a code is
    restored wherever it was written. Raises :class:`UnsupportedFormat` if the file
    cannot be read or holds content that cannot be processed; the message names
    no value.
    """
    kind = "Word" if suffix == ".docx" else "Excel"
    try:
        package = WordPackage(data) if suffix == ".docx" else ExcelPackage(data)
        result = restore_units(package.units(), mapping, neutralised_codes)
        restored = package.to_bytes()
    except UnsupportedContent as error:
        raise UnsupportedFormat(f"the returned {kind} file cannot be restored: {error}") from None
    return restored, result


def restored_path(sources: Path, returned_name: str, run_id: str) -> Path:
    """Destination of a restored file: ``<sources>/restored/`` (SR-13).

    The run ID that the export added to the name (FR-62) is not repeated: it is
    taken out of the stem when the stem ends with it.
    """
    name = Path(returned_name).name
    stem, suffix = Path(name).stem, Path(name).suffix
    stem = stem.removesuffix(f".{run_id}") or stem
    return sources / "restored" / f"{stem}.restored-{run_id}{suffix}"


def restore_text_file(
    returned: Path,
    destination: Path,
    mapping: Mapping[str, str],
    neutralised_codes: Collection[str],
    outputs: Path,
) -> RestoreResult:
    """Restore a text, Markdown, CSV, Word or Excel file (FR-26).

    The encoding (UTF-8 with or without BOM, or Windows-1252) and every line ending
    of a text file are kept as they were in the returned file; a Word or Excel file
    is restored part by part, its formatting kept. The destination shall not be
    inside the outputs folder (SR-13); the file is written whole or not at all, and
    never replaces a file.
    """
    suffix = returned.suffix.lower()
    if suffix not in TEXT_SUFFIXES | CSV_SUFFIXES | OFFICE_SUFFIXES:
        raise UnsupportedFormat("this file format cannot be restored in this release")
    message = "a restored file is never written to the outputs folder (SR-13)"
    resolved_out = outputs.resolve(strict=False)
    resolved_dest = destination.resolve(strict=False)
    if resolved_dest == resolved_out or resolved_out in resolved_dest.parents:
        raise ValueError(message)
    raw = returned.read_bytes()
    if suffix in OFFICE_SUFFIXES:
        data, result = restore_package(raw, suffix, mapping, neutralised_codes)
    else:
        encoded = decode(raw)
        if suffix in CSV_SUFFIXES:
            try:
                result = restore_csv(encoded.text, mapping, neutralised_codes)
            except CsvError as error:
                raise UnsupportedFormat(f"the returned CSV file cannot be read: {error}") from None
        else:
            result = restore_text(encoded.text, mapping, neutralised_codes)
        data = encode(result.text, encoded)
    existing = next(p for p in (destination.parent, *destination.parents) if p.exists())
    if is_inside(existing, outputs):  # before any folder is created
        raise ValueError(message)
    make_private_dirs(destination.parent)
    try:  # checked again on the folder actually written to
        write_new_bytes(destination.parent, destination.name, data, forbidden=outputs)
    except InsideForbiddenFolder:
        raise ValueError(message) from None
    return result
