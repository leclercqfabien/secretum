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

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from secretum.codes import CATEGORIES, TWO_DIGIT_CATEGORIES, code_category
from secretum.io.csvfile import CsvError, parse_csv
from secretum.io.textfile import decode, encode
from secretum.storage import InsideForbiddenFolder, is_inside, make_private_dirs, write_new_bytes

__all__ = [
    "Anomaly",
    "RestoreResult",
    "UnsupportedFormat",
    "codes_in",
    "restore_csv",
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
        return "\n".join(lines) + "\n"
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
    return "\n".join(lines) + "\n"


TEXT_SUFFIXES = frozenset({".txt", ".md", ".markdown"})
CSV_SUFFIXES = frozenset({".csv"})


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
    """Restore a text, Markdown or CSV file (FR-26); other formats come with their readers.

    The encoding (UTF-8 with or without BOM, or Windows-1252) and every line ending are kept as they
    were in the returned file. The destination shall not be inside the outputs folder
    (SR-13); the file is written whole or not at all, and never replaces a file.
    """
    suffix = returned.suffix.lower()
    if suffix not in TEXT_SUFFIXES | CSV_SUFFIXES:
        raise UnsupportedFormat("this file format cannot be restored in this release")
    message = "a restored file is never written to the outputs folder (SR-13)"
    resolved_out = outputs.resolve(strict=False)
    resolved_dest = destination.resolve(strict=False)
    if resolved_dest == resolved_out or resolved_out in resolved_dest.parents:
        raise ValueError(message)
    encoded = decode(returned.read_bytes())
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
