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

The denylist search (:mod:`secretum.check.denylist`) is written independently
of the replacement and detection code (decision Q11): a fault in one cannot hide
itself in the other. The package never imports ``secretum.replace``.
Results hold categories, methods and part
names, never a value of the file.
"""

import html
import io
import re
import urllib.parse
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from secretum.check.denylist import find_terms, find_terms_outside, fold
from secretum.detect.language import document_language
from secretum.detect.lists import Allowlist, Denylist
from secretum.detect.pipeline import TITLE_ARTICLES, TITLE_WORDS, Detector
from secretum.io.csvfile import parse_csv
from secretum.io.document import document_texts
from secretum.io.docx import WordPackage
from secretum.io.formats import FileFormat
from secretum.io.textfile import decode
from secretum.io.xlsx import ExcelPackage

__all__ = [
    "CheckResult",
    "Finding",
    "RunValue",
    "check_file",
    "file_language",
    "fold",
    "render_check",
]

_CODE = re.compile(r"\{[A-Z]+(?:_[0-9]+)?\}")
_TAG = re.compile(r"<[^>]*>")
_ATTRIBUTE = re.compile(r"""=\s*(?:"([^"]*)"|'([^']*)')""")
# Tags that end a block of text (paragraph, cell, row, break, tab, shared string):
# replaced by a line break in the tag-stripped view, so that the text of two blocks
# never glues together (``Velmorance PharmaDr Martin``).
_BLOCK_TAG = re.compile(
    r"</(?:[\w]+:)?(?:p|tc|tr|si|c|row|is|comment|t)>|<(?:[\w]+:)?(?:br|cr|tab)\b[^>]*/?>"
)
# Tags that end a paragraph, a cell or a string, but not a run: the text of a value
# split over several runs is joined.
_PARAGRAPH_TAG = re.compile(
    r"</(?:[\w]+:)?(?:p|tc|tr|si|comment)>|<(?:[\w]+:)?(?:br|cr|tab)\b[^>]*/?>"
)
# What may stand next to a code in a detection without being data: courtesy titles,
# with an article between them (``M. le Dr``), spaces and punctuation
# (``Dr {INVESTIGATOR_01}``). Same titles as detection (FR-70).
_AROUND_CODE = re.compile(
    rf"(?:\b(?:{'|'.join((*TITLE_WORDS, *TITLE_ARTICLES))})\b|[\W_])*",
    re.IGNORECASE,
)
# Drawing positions and sizes are numbers in element text, not data.
_POSITION = re.compile(r"<(wp\w*:(?:posOffset|pctWidth|pctHeight))\b[^>]*>[^<]*</\1>")
_FEATURE_PATTERNS = {
    "comments": re.compile(rb"<(?:w:comment|comment|threadedComment)[\s>]"),
    "tracked changes": re.compile(rb"<w:(?:ins|del|moveFrom|moveTo)[\s>]"),
    # w:vanish is on unless its value is 0, false or off.
    "hidden text": re.compile(
        rb"<w:(?:vanish|specVanish)(?![^>]*\bw:val=([\"'])(?:0|false|off)\1)[\s/>]"
    ),
    # Attribute values may be in double or single quotes.
    "hidden sheets": re.compile(rb"<(?:\w+:)?sheet\b[^>]*\bstate=([\"'])(?:hidden|veryHidden)\1"),
    "hidden rows": re.compile(rb"<(?:\w+:)?row\b[^>]*\bhidden=([\"'])(?:1|true)\1"),
    "hidden columns": re.compile(rb"<(?:\w+:)?col\b[^>]*\bhidden=([\"'])(?:1|true)\1"),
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
class RunValue:
    """A value replaced in a run. *everywhere* is False when it was replaced only where
    it was detected (FR-40): left elsewhere, it is counted without failing the check."""

    value: str
    category: str
    everywhere: bool = True


@dataclass(frozen=True)
class CheckResult:
    denylist_hits: tuple[Finding, ...]
    detections: tuple[Finding, ...]
    residual_codes: int
    features: dict[str, int]
    # After the review: detections in a part holding a code, reported, not blocking.
    near_codes: tuple[Finding, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.denylist_hits and not self.detections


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
    decoded = urllib.parse.unquote(html.unescape(raw), errors="replace")
    if decoded != html.unescape(raw):
        yield decoded  # link targets and fields written with %20-style encoding
    if name.endswith((".xml", ".rels", ".vml")):
        yield html.unescape(_TAG.sub("", raw))  # runs of a paragraph joined
        yield html.unescape(_TAG.sub("", _BLOCK_TAG.sub("\n", raw)))  # blocks kept apart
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


def _units(data: bytes, file_format: FileFormat) -> Iterator[tuple[str, str, bool]]:
    """(part, text, look for names) units for detection, read by the format readers."""
    if file_format is FileFormat.DOCX:
        for unit in WordPackage(data).units():
            yield unit.part, unit.text, unit.names
    elif file_format is FileFormat.XLSX:
        for unit in ExcelPackage(data).units():
            yield unit.part, unit.text, unit.names
    elif file_format is FileFormat.CSV:
        for field in parse_csv(decode(data).text).fields:
            yield "cells", field.value, True
    else:
        yield "text", decode(data).text, True


def file_language(data: bytes, file_format: FileFormat) -> str:
    """The main language of a file, which chooses the language model (FR-04).

    Only the text that is read for names counts: Word gives English names to its styles
    ("No List", "No Spacing") in a French document too.
    """
    return document_language(text for _, text, names in _units(data, file_format) if names)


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
    terms = [(form, entry.category) for entry in denylist.entries for form in entry.forms]
    found = find_terms([("file name", file_name), *strings], terms)
    hits = {Finding("denylist", category, where, "denylist") for where, category in found}
    return sorted(hits, key=lambda f: (f.where, f.category))


def _readable_xml(data: bytes, file_format: FileFormat) -> Iterator[tuple[str, str]]:
    """(part name, text) of the XML members that hold the text a reader sees.

    Read without the format readers, so that a text they miss is still searched.
    Attributes, positions and worksheet cells (string numbers, dates stored as
    numbers) are left out: they are technical, or read by the format readers.
    """
    if file_format not in (FileFormat.DOCX, FileFormat.XLSX):
        return
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            name = info.filename
            if (
                name.endswith(".xml")
                and name.startswith(("word/", "xl/"))
                and not name.startswith("xl/worksheets/")
            ):
                raw = _POSITION.sub("", _decode_any(archive.read(info)))
                yield name, html.unescape(_TAG.sub("", _PARAGRAPH_TAG.sub("\n", raw)))


def _run_value_hits(
    places: Sequence[tuple[str, str]], values: Sequence[RunValue], allowlist: Allowlist
) -> tuple[list[Finding], int]:
    """Values replaced in the run that are left in *places* (FR-41, FR-45).

    Same rule as the replacement (FR-40): an occurrence wholly inside an allowlisted
    term does not count (one that only overlaps it does), and a value replaced only
    where it was detected is counted (second result) without failing.
    """
    blocking = [(v.value, v.category) for v in values if v.everywhere]
    counted = [v.value for v in values if not v.everywhere]
    hits = {
        Finding("run value", category, where, "run value")
        for where, category in find_terms_outside(places, blocking, allowlist.terms)
    }
    # The number of each value stands for its category, to count the values in one pass.
    numbered = [(value, str(number)) for number, value in enumerate(counted)]
    left = len({number for _, number in find_terms_outside(places, numbered, allowlist.terms)})
    return sorted(hits, key=lambda f: (f.where, f.category)), left


def _code_spans(text: str) -> list[tuple[int, int]]:
    return [(match.start(), match.end()) for match in _CODE.finditer(text)]


def _only_codes(text: str, start: int, end: int, codes: list[tuple[int, int]]) -> bool:
    """True if the span holds nothing but codes, titles and punctuation, next to a code.

    The span either touches a code, or is made of titles alone followed, after spaces
    or a full stop, by a code ("Pr {INVESTIGATOR_03}": decision of 16/12/2026, FR-41).
    """
    inside = [(max(s, start), min(e, end)) for s, e in codes if s < end and start < e]
    if not inside:
        following = len(text[end:]) - len(text[end:].lstrip(" .\u00a0\u202f\t"))
        next_code = any(s == end + following for s, _ in codes)
        span = text[start:end]
        has_letter = any(char.isalpha() for char in span)
        return next_code and has_letter and _AROUND_CODE.fullmatch(span) is not None
    pieces: list[str] = []
    position = start
    for s, e in sorted(inside):
        pieces.append(text[position:s])
        position = e
    pieces.append(text[position:end])
    rest = " ".join(pieces)
    return _AROUND_CODE.fullmatch(rest) is not None


# The run ID that Secretum puts before the extension of a transformed file (FR-62):
# a date and a run number, never an original value (anomaly #57).
_RUN_ID_SUFFIX = re.compile(r"\.\d{4}-\d{2}-\d{2}_R\d{4}$")


def _name_for_detection(file_name: str) -> str:
    """The stem of a file name, underscores read as spaces, as for neutralisation.

    A run ID at the end of the stem is left out: the model could read its date as a
    place (anomaly #57). The rest of the name is still searched.
    """
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    stem = _RUN_ID_SUFFIX.sub("", stem)
    return stem.replace("_", " ")


def check_file(
    data: bytes,
    file_name: str,
    file_format: FileFormat,
    denylist: Denylist,
    detector: Detector,
    accepted: Iterable[str] | None = None,
    run_values: Sequence[RunValue] = (),
) -> CheckResult:
    """Check *data* (FR-41, FR-45). Raises the format readers' errors if unreadable.

    *accepted* is given after a human review (second step of ``neutralise``): the
    values accepted in the review file. A detection in a part that holds a code is
    then reported without blocking, unless it holds an accepted value as a whole
    word (an accepted value left in clear text, "Dr Martin"): replacing
    values by codes changes the text the model reads, and the reviewer has already
    seen the source (decision of 17/12/2026, anomaly #45, risk R-06). Denylist terms
    and accepted values still block.

    *run_values* are the values of the mapping table of the run: one of them that was
    replaced everywhere and is left in the readable text fails the check. The check before the
    export and ``check --run`` both give them, so that they have the same verdict
    on the same file (FR-45).
    """
    reviewed = None if accepted is None else _accepted_pattern(accepted)
    review_done = accepted is not None
    strings = list(_strings(data, file_format))
    detector = detector.for_document(document_texts(data, file_format))
    hits = _denylist_hits(strings, file_name, denylist)
    detections: set[Finding] = set()
    near_codes: set[Finding] = set()
    seen: dict[
        tuple[str, bool], tuple[tuple[tuple[str, str], ...], int, tuple[tuple[str, str, int], ...]]
    ] = {}
    numbers: Counter[str] = Counter()
    signals = 0
    content_units = list(_units(data, file_format))
    units = [*content_units, ("file name", _name_for_detection(file_name), True)]
    short_left = 0
    if run_values:
        readable = [(part, text) for part, text, _ in units]
        readable += _readable_xml(data, file_format)
        listed = {fold(form).strip() for entry in denylist.entries for form in entry.forms}
        run_values = [v for v in run_values if fold(v.value).strip() not in listed]
        left, short_left = _run_value_hits(readable, run_values, detector.allowlist)
        hits += left
    for part, text, names in units:
        numbers[part] += 1
        if not text.strip():
            continue
        cached = seen.get((text, names))
        if cached is None:
            codes = _code_spans(text)
            result = detector.detect(text, names=names)
            # A detection that touches a code is kept unless, once the codes are taken
            # out, only titles, spaces or punctuation remain (fail safe).
            kept = [d for d in result.detections if not _only_codes(text, d.start, d.end, codes)]
            blocking: list[tuple[str, str]] = []
            reported: list[tuple[str, str, int]] = []
            for d in kept:
                after_review = review_done and bool(codes)
                if after_review and not _holds_accepted(text[d.start : d.end], reviewed):
                    reported.append((d.category, d.method, d.start))
                else:
                    blocking.append((d.category, d.method))
            cached = (tuple(blocking), len(result.signals), tuple(reported))
            seen[text, names] = cached
        found, signalled, near = cached
        signals += signalled
        for category, method in found:
            detections.add(Finding("detection", category, part, method))
        for category, method, start in near:
            # Where to look, never the text: the line of a text file, else the
            # number of the paragraph, cell or field in its part.
            if part == "text":
                where = f"text, line {text.count(chr(10), 0, start) + 1}"
            else:
                where = f"{part}, item {numbers[part]}"
            near_codes.add(Finding("detection next to codes", category, where, method))
    features = _features(data, file_format)
    if signals:
        # Possible RPPS numbers: reported for a check by hand, never blocking (FR-68).
        features["possible RPPS numbers, not replaced"] = signals
    if short_left:
        features["values replaced only where detected, left elsewhere"] = short_left
    residual = sum(len(_CODE.findall(text)) for _, text, _ in content_units)
    return CheckResult(
        tuple(hits),
        tuple(sorted(detections, key=lambda f: (f.where, f.category, f.method))),
        residual,
        features,
        tuple(sorted(near_codes, key=lambda f: (f.where, f.category, f.method))),
    )


def _accepted_pattern(accepted: Iterable[str]) -> "re.Pattern[str] | None":
    """One pattern matching any accepted value, folded, as a whole word."""
    values = sorted({fold(value) for value in accepted if value.strip()}, key=len, reverse=True)
    if not values:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(v) for v in values) + r")(?!\w)")


def _holds_accepted(span: str, accepted: "re.Pattern[str] | None") -> bool:
    return accepted is not None and accepted.search(fold(span)) is not None


def render_check(result: CheckResult) -> str:
    """A plain-text summary of the check, without any value of the file."""
    lines = [f"Check: {'passed' if result.passed else 'FAILED'}"]
    if result.denylist_hits:
        lines.append("Denylist terms or values of the run found:")
        lines += [f"  - {f.category} in {f.where}" for f in result.denylist_hits]
    if result.detections:
        lines.append("Detections:")
        lines += [f"  - {f.category} ({f.method}) in {f.where}" for f in result.detections]
    lines.append(f"Codes in the file: {result.residual_codes}")
    if result.features:
        lines.append("To review before sending:")
        lines += [f"  - {label}: {count}" for label, count in result.features.items()]
    if result.near_codes:
        lines.append("Detections next to codes, not accepted in the review (not blocking):")
        lines += [f"  - {f.category} ({f.method}) in {f.where}" for f in result.near_codes]
    return "\n".join(lines)
