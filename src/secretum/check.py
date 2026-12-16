# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independent check of a file before it leaves the controlled environment.

FR-41: after replacement, the transformed file is checked by (a) a new detection
on its text and (b) a search for every denylist term in its text, in the raw XML
of every part, in every other member of the package, and in its file name. Any
denylist term or any new detection fails the check, and a failed check blocks the
export (FR-47, SR-11).

FR-45: the same check applies to any supported file (use case U4), and also
reports codes left in the file, document properties that may hold personal data,
comments, tracked changes, hidden text and hidden sheets, rows or columns.

The denylist search is written independently of the replacement and detection
code (no import of ``secretum.replace`` nor of the denylist matcher): a fault in
one cannot hide itself in the other. Results hold categories, methods and part
names, never a value of the file.
"""

import html
import io
import re
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from secretum.detect.lists import Denylist
from secretum.detect.pipeline import Detector
from secretum.io.csvfile import parse_csv
from secretum.io.docx import WordPackage
from secretum.io.formats import FileFormat
from secretum.io.textfile import decode
from secretum.io.xlsx import ExcelPackage

__all__ = ["CheckResult", "Finding", "check_file", "fold", "render_check"]

_CODE = re.compile(r"\{[A-Z]+(?:_[0-9]+)?\}")
_TAG = re.compile(r"<[^>]*>")
_ATTRIBUTE = re.compile(r"""=\s*(?:"([^"]*)"|'([^']*)')""")
_DASHES = {"‐", "‑", "‒", "–", "—", "−", "﹣", "－"}
_APOSTROPHES = {"‘", "’", "ʼ", "´", "`", "′"}
_FEATURE_PATTERNS = {
    "comments": re.compile(rb"<(?:w:comment|comment|threadedComment)[\s>]"),
    "tracked changes": re.compile(rb"<w:(?:ins|del|moveFrom|moveTo)[\s>]"),
    "hidden text": re.compile(rb"<w:(?:vanish|specVanish)[\s/>]"),
    "hidden sheets": re.compile(rb"<sheet\b[^>]*\bstate=\"(?:hidden|veryHidden)\""),
    "hidden rows": re.compile(rb"<row\b[^>]*\bhidden=\"(?:1|true)\""),
    "hidden columns": re.compile(rb"<col\b[^>]*\bhidden=\"(?:1|true)\""),
}
_PERSONAL_PROPERTIES = {
    "author property": re.compile(r"<dc:creator\b[^>]*>(.*?)</dc:creator>", re.S),
    "last modified by property": re.compile(
        r"<cp:lastModifiedBy\b[^>]*>(.*?)</cp:lastModifiedBy>", re.S
    ),
    "company property": re.compile(r"<Company\b[^>]*>(.*?)</Company>", re.S),
    "manager property": re.compile(r"<Manager\b[^>]*>(.*?)</Manager>", re.S),
}


@dataclass(frozen=True)
class Finding:
    """A blocking element: what was found and where, never the value."""

    kind: str  # "denylist" or "detection"
    category: str
    where: str
    method: str


@dataclass(frozen=True)
class CheckResult:
    denylist_hits: tuple[Finding, ...]
    detections: tuple[Finding, ...]
    residual_codes: int
    features: dict[str, int]

    @property
    def passed(self) -> bool:
        return not self.denylist_hits and not self.detections


# ---------------------------------------------------------------- folding


def fold(text: str) -> str:
    """Fold case, accents, dashes, apostrophes and spacing, independently of detection."""
    text = re.sub(r"[-­‐‑]\s*[\r\n]+\s*", "", text)  # hyphenation at line end
    pieces: list[str] = []
    for char in unicodedata.normalize("NFKD", text):
        category = unicodedata.category(char)
        if category == "Mn" or char == "­" or category == "Cf":
            continue
        if char in _DASHES:
            pieces.append("-")
        elif char in _APOSTROPHES:
            pieces.append("'")
        elif char.isspace():
            pieces.append(" ")
        else:
            pieces.append(char)
    return re.sub(r" +", " ", "".join(pieces).casefold())


def _occurs(term: str, text: str) -> bool:
    """True if *term* occurs in *text* (both folded) between non-alphanumerics."""
    if not term:
        return False
    start = text.find(term)
    while start != -1:
        end = start + len(term)
        before = text[start - 1] if start > 0 else " "
        after = text[end] if end < len(text) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        start = text.find(term, start + 1)
    return False


# ---------------------------------------------------------------- strings


def _decode_any(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _member_strings(name: str, data: bytes) -> Iterator[str]:
    """Raw text, text without tags (runs joined) and attribute values of a member."""
    raw = _decode_any(data)
    yield raw
    yield html.unescape(raw)
    if name.endswith((".xml", ".rels", ".vml")):
        yield html.unescape(_TAG.sub("", raw))
        yield "\n".join(
            html.unescape(match.group(1) or match.group(2) or "")
            for match in _ATTRIBUTE.finditer(raw)
        )
    else:
        yield data.decode("utf-16-le", errors="ignore")


def _strings(data: bytes, file_format: FileFormat) -> Iterator[tuple[str, str]]:
    """(part name, string) pairs to search, for every part of the file."""
    if file_format in (FileFormat.DOCX, FileFormat.XLSX):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                member = archive.read(info)
                for text in _member_strings(info.filename, member):
                    yield info.filename, text
    else:
        yield "text", _decode_any(data)


def _units(data: bytes, file_format: FileFormat) -> Iterator[tuple[str, str]]:
    """(part, text) units for detection, read by the format readers."""
    if file_format is FileFormat.DOCX:
        for unit in WordPackage(data).units():
            yield unit.part, unit.text
    elif file_format is FileFormat.XLSX:
        for unit in ExcelPackage(data).units():
            yield unit.part, unit.text
    elif file_format is FileFormat.CSV:
        for field in parse_csv(decode(data).text).fields:
            yield "cells", field.value
    else:
        yield "text", decode(data).text


def _features(data: bytes, file_format: FileFormat) -> dict[str, int]:
    features: Counter[str] = Counter()
    if file_format not in (FileFormat.DOCX, FileFormat.XLSX):
        return {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            member = archive.read(info)
            if info.filename.startswith("docProps/"):
                text = _decode_any(member)
                for label, pattern in _PERSONAL_PROPERTIES.items():
                    for match in pattern.finditer(text):
                        value = _CODE.sub("", html.unescape(match.group(1))).strip()
                        if value:
                            features[label] += 1
            for label, feature in _FEATURE_PATTERNS.items():
                features[label] += len(feature.findall(member))
    return {label: count for label, count in sorted(features.items()) if count}


# ---------------------------------------------------------------- check


def _denylist_hits(
    strings: Iterable[tuple[str, str]], file_name: str, denylist: Denylist
) -> list[Finding]:
    terms = [
        (fold(form).strip(), entry.category) for entry in denylist.entries for form in entry.forms
    ]
    hits: set[Finding] = set()
    for where, text in [("file name", file_name), *strings]:
        folded = fold(text)
        for term, category in terms:
            if _occurs(term, folded):
                hits.add(Finding("denylist", category, where, "denylist"))
    return sorted(hits, key=lambda f: (f.where, f.category))


def _code_spans(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in _CODE.finditer(text)]


def _name_for_detection(file_name: str) -> str:
    """The stem of a file name, underscores read as spaces, as for neutralisation."""
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    return stem.replace("_", " ")


def check_file(
    data: bytes,
    file_name: str,
    file_format: FileFormat,
    denylist: Denylist,
    detector: Detector,
) -> CheckResult:
    """Check *data* (FR-41, FR-45). Raises the format readers' errors if unreadable."""
    strings = list(_strings(data, file_format))
    hits = _denylist_hits(strings, file_name, denylist)
    detections: set[Finding] = set()
    seen: dict[str, tuple[tuple[str, str], ...]] = {}
    units = [*_units(data, file_format), ("file name", _name_for_detection(file_name))]
    for part, text in units:
        if not text.strip():
            continue
        found = seen.get(text)
        if found is None:
            codes = _code_spans(text)
            # A detection that touches a code is about Secretum's own output, not data.
            found = tuple(
                (d.category, d.method)
                for d in detector.detect(text).detections
                if not any(d.start < end and start < d.end for start, end in codes)
            )
            seen[text] = found
        for category, method in found:
            detections.add(Finding("detection", category, part, method))
    residual = sum(len(_CODE.findall(text)) for _, text in _units(data, file_format))
    return CheckResult(
        tuple(hits),
        tuple(sorted(detections, key=lambda f: (f.where, f.category, f.method))),
        residual,
        _features(data, file_format),
    )


def render_check(result: CheckResult) -> str:
    """A plain-text summary of the check, without any value of the file."""
    lines = [f"Check: {'passed' if result.passed else 'FAILED'}"]
    if result.denylist_hits:
        lines.append("Denylist terms found:")
        lines += [f"  - {f.category} in {f.where}" for f in result.denylist_hits]
    if result.detections:
        lines.append("Detections:")
        lines += [f"  - {f.category} ({f.method}) in {f.where}" for f in result.detections]
    lines.append(f"Codes in the file: {result.residual_codes}")
    if result.features:
        lines.append("To review before sending:")
        lines += [f"  - {label}: {count}" for label, count in result.features.items()]
    return "\n".join(lines)
