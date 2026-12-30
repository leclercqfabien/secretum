# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Detection measurement on STUDY-99 against the VMP acceptance criteria (TR-11).

Every v1.0 source file of STUDY-99 is neutralised in light mode (denylist, patterns,
Presidio with the French spaCy model), before any human review. The output is read
back with the format readers and compared with the ground truth:

- an expected occurrence is **missed** when its value is still in the output text;
  per (file, value), missed = min(occurrences left in the output, occurrences
  expected), so a value repeated elsewhere never counts as more than expected;
- a **must-keep** occurrence is **lost** when it is no longer in the output;
- a denylist entity whose expected code is not in the output is listed (FR-17);
- a detection is a **false alarm** when its text overlaps no value of the ground
  truth (any release) and no denylist form.

Matching folds case, accents, spacing, soft hyphens and dashes, and needs a word
boundary at both ends. It is written here, independently of ``secretum.detect``.

Groups follow the acceptance criteria of the SRS (section 8) and ``VMP.md``:

- ``denylist``: every entity whose method is ``denylist``; criterion 100 %;
- ``identifiers``: known-format identifiers (participant number, e-mail, telephone,
  NIR, other identifiers, postcode, initials); criterion 100 %;
- ``names-dates``: names, dates, places and addresses in free text (documents);
  criterion at least 90 % in v1.0;
- ``names-dates-listings``: the same values in structured listings (CSV cells),
  reported separately with the same criterion (decision of 16 December 2026,
  DEV-2026-001; name columns are detected by FR-71).

Run ``uv run python -m tests.support.measure`` to print the Markdown report.
All values are fictitious (STUDY-99).
"""

import re
import sys
import time
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from secretum.detect.lists import Allowlist, Denylist, combine, parse_allowlist, parse_denylist
from secretum.detect.pipeline import DetectionResult, Detector, NerBackend
from secretum.io.csvfile import parse_csv
from secretum.io.document import document_texts
from secretum.io.docx import WordPackage
from secretum.io.formats import identify
from secretum.io.textfile import decode
from secretum.io.xlsx import ExcelPackage
from secretum.neutralise import (
    NeutralisedFile,
    neutralise_csv,
    neutralise_docx,
    neutralise_name,
    neutralise_text,
    neutralise_xlsx,
)
from secretum.replace.mapping import CodeBook
from tests.support.study99 import FIXTURE_ROOT, GroundTruth, load_all, read_denylist

PARTICIPANT_PATTERN = "202-NN-NNN"
IDENTIFIER_CATEGORIES = frozenset(
    {"PATIENT", "EMAIL", "PHONE", "NIR", "ID", "POSTCODE", "INITIALS"}
)
CRITERIA: dict[str, float] = {
    "denylist": 1.0,
    "identifiers": 1.0,
    "names-dates": 0.90,
    "names-dates-listings": 0.90,
}

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_APOSTROPHES = dict.fromkeys(map(ord, "\u2019\u02bc\u2018"), "'")


def fold(text: str) -> str:
    """Case, accents, dashes, apostrophes, soft hyphens and spacing folded."""
    decomposed = unicodedata.normalize("NFKD", text.replace("\u00ad", ""))
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    plain = plain.translate(_DASHES).translate(_APOSTROPHES).casefold()
    return re.sub(r"\s+", " ", plain)


def count(value: str, texts: Iterable[str]) -> int:
    """Occurrences of *value* in *texts*, with a word boundary at both ends."""
    pattern = re.compile(rf"(?<!\w){re.escape(fold(value))}(?!\w)")
    return sum(len(pattern.findall(fold(text))) for text in texts)


LISTING_SUFFIXES = frozenset({".csv"})


def group_of(category: str, method: str, file: str = "") -> str:
    if method == "denylist":
        return "denylist"
    if category in IDENTIFIER_CATEGORIES:
        return "identifiers"
    if Path(file).suffix.lower() in LISTING_SUFFIXES:
        return "names-dates-listings"
    return "names-dates"


def study_lists() -> tuple[Denylist, Allowlist]:
    lists = FIXTURE_ROOT / "lists"
    denylist, allowlist, _ = combine(
        [parse_denylist((lists / "denylist.txt").read_bytes(), "STUDY-99/denylist.txt")],
        [
            parse_allowlist((lists / "common-allowlist.txt").read_bytes(), "common/allowlist.txt"),
            parse_allowlist((lists / "allowlist.txt").read_bytes(), "STUDY-99/allowlist.txt"),
        ],
    )
    return denylist, allowlist


class RecordingDetector(Detector):
    """A detector that keeps the text of every detection, for the false-alarm count."""

    def __init__(self, denylist: Denylist, allowlist: Allowlist, ner: NerBackend | None) -> None:
        super().__init__(denylist, allowlist, participant_pattern=PARTICIPANT_PATTERN, ner=ner)
        self.seen: list[tuple[str, str, str]] = []

    def detect(self, text: str, *, names: bool = True) -> DetectionResult:
        result = super().detect(text, names=names)
        self.seen.extend((text[d.start : d.end], d.category, d.method) for d in result.detections)
        return result


def output_texts(name: str, data: bytes) -> list[str]:
    """Texts of a file read back with the format readers, and its name."""
    suffix = Path(name).suffix.lower()
    if suffix == ".docx":
        texts = [unit.text for unit in WordPackage(data).units()]
    elif suffix == ".xlsx":
        texts = [unit.text for unit in ExcelPackage(data).units()]
    elif suffix == ".csv":
        texts = [f.value for f in parse_csv(decode(data).text).fields]
    else:
        texts = [decode(data).text]
    return [*texts, Path(name).stem.replace("_", " ")]


def neutralise(name: str, data: bytes, detector: Detector, book: CodeBook) -> NeutralisedFile:
    suffix = Path(name).suffix.lower()
    if suffix == ".docx":
        return neutralise_docx(data, detector, book)
    if suffix == ".xlsx":
        return neutralise_xlsx(data, detector, book)
    if suffix == ".csv":
        return neutralise_csv(data, detector, book)
    return neutralise_text(data, detector, book)


@dataclass
class Tally:
    expected: int = 0
    missed: int = 0

    @property
    def found(self) -> int:
        return self.expected - self.missed

    @property
    def rate(self) -> float:
        return self.found / self.expected if self.expected else 1.0


@dataclass
class Measurement:
    groups: dict[str, Tally] = field(default_factory=dict)
    categories: dict[tuple[str, str], Tally] = field(default_factory=dict)
    files: dict[str, Tally] = field(default_factory=dict)
    misses: list[tuple[str, str, str, int, int]] = field(default_factory=list)
    must_keep: Tally = field(default_factory=Tally)
    lost: list[tuple[str, str, int]] = field(default_factory=list)
    absent_codes: list[tuple[str, str, str]] = field(default_factory=list)
    false_alarms: Counter[tuple[str, str, str, str]] = field(default_factory=Counter)
    seconds: float = 0.0

    def passed(self, group: str) -> bool:
        return self.groups[group].rate >= CRITERIA[group]


def _known_values(truth: GroundTruth, denylist_forms: list[str]) -> list[str]:
    return [fold(e.value) for e in truth.entities] + denylist_forms


def _overlaps(span: str, known: list[str]) -> bool:
    folded = fold(span).strip()
    return any(folded in value or value in folded for value in known if value)


def measure_file(
    truth: GroundTruth, ner: NerBackend | None, denylist: Denylist, allowlist: Allowlist,
    denylist_forms: list[str], into: Measurement,
) -> None:  # fmt: skip
    detector = RecordingDetector(denylist, allowlist, ner)
    book = CodeBook(denylist)
    source = truth.source.read_bytes()
    detector = detector.for_document(document_texts(source, identify(truth.source)))
    result = neutralise(truth.file, source, detector, book)
    out_name = neutralise_name(truth.file, detector, book)
    texts = output_texts(out_name, result.data)
    expected: dict[tuple[str, str, str], int] = Counter()
    for entity in truth.entities_for("v1.0"):
        expected[(entity.value, entity.category, entity.method)] += entity.occurrences
    file_tally = into.files.setdefault(truth.file, Tally())
    for (value, category, method), occurrences in sorted(expected.items()):
        left = min(count(value, texts), occurrences)
        for tally in (
            into.groups.setdefault(group_of(category, method, truth.file), Tally()),
            into.categories.setdefault((group_of(category, method, truth.file), category), Tally()),
            file_tally,
        ):
            tally.expected += occurrences
            tally.missed += left
        if left:
            into.misses.append((truth.file, category, value, left, occurrences))
    for entity in truth.entities_for("v1.0"):
        code = entity.expected_code
        if code and not count(code, texts):
            into.absent_codes.append((truth.file, entity.value, code))
    for keep in truth.must_keep:
        kept = min(count(keep.value, texts), keep.occurrences)
        into.must_keep.expected += keep.occurrences
        into.must_keep.missed += keep.occurrences - kept
        if kept < keep.occurrences:
            into.lost.append((truth.file, keep.value, keep.occurrences - kept))
    known = _known_values(truth, denylist_forms)
    for span, category, method in detector.seen:
        if not _overlaps(span, known):
            into.false_alarms[(truth.file, category, method, span)] += 1


def measure(ner: NerBackend | None) -> Measurement:
    denylist, allowlist = study_lists()
    forms = [
        fold(form)
        for line in read_denylist(FIXTURE_ROOT / "lists" / "denylist.txt")
        for form in line.forms
    ]
    measurement = Measurement()
    started = time.perf_counter()
    for _, truth in sorted(load_all().items()):
        measure_file(truth, ner, denylist, allowlist, forms, measurement)
    measurement.seconds = time.perf_counter() - started
    return measurement


def _percent(tally: Tally) -> str:
    return f"{100 * tally.rate:.1f} %"


def render(m: Measurement, versions: dict[str, str]) -> str:
    """Markdown report. STUDY-99 values are fictitious and may be shown."""
    lines = [
        "| Group | Expected | Found | Missed | Rate | Criterion | Result |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for group in CRITERIA:
        t = m.groups.get(group, Tally())
        verdict = "pass" if m.passed(group) else "**fail**"
        lines.append(
            f"| {group} | {t.expected} | {t.found} | {t.missed} | {_percent(t)} "
            f"| {100 * CRITERIA[group]:.0f} % | {verdict} |"
        )
    lines += ["", "### Per category", "", "| Group | Category | Expected | Missed | Rate |"]
    lines.append("| --- | --- | --- | --- | --- |")
    for (group, category), t in sorted(m.categories.items()):
        lines.append(f"| {group} | {category} | {t.expected} | {t.missed} | {_percent(t)} |")
    lines += ["", "### Per file", "", "| File | Expected | Missed | Rate |"]
    lines.append("| --- | --- | --- | --- |")
    for name, t in sorted(m.files.items()):
        lines.append(f"| {name} | {t.expected} | {t.missed} | {_percent(t)} |")
    lines += ["", "### Missed occurrences", "", "| File | Category | Value | Left / expected |"]
    lines.append("| --- | --- | --- | --- |")
    for name, category, value, left, expected in m.misses:
        lines.append(f"| {name} | {category} | {value} | {left} / {expected} |")
    lines += [
        "",
        "### Values to keep",
        "",
        f"Kept: {m.must_keep.found} of {m.must_keep.expected} ({_percent(m.must_keep)}).",
        "",
    ]
    if m.lost:
        lines += ["| File | Value | Lost |", "| --- | --- | --- |"]
        lines += [f"| {name} | {value} | {n} |" for name, value, n in m.lost]
        lines.append("")
    lines += [
        "### Denylist codes",
        "",
        "Denylist entities whose expected code (FR-17) is absent from the output: "
        f"{len(m.absent_codes)}.",
        "",
    ]
    if m.absent_codes:
        lines += ["| File | Value | Expected code |", "| --- | --- | --- |"]
        lines += [f"| {name} | {value} | `{code}` |" for name, value, code in m.absent_codes]
        lines.append("")
    total = sum(m.false_alarms.values())
    lines += [
        "### False alarms",
        "",
        f"Detections that match no expected value and no denylist form: {total}.",
        "",
        "| File | Category | Method | Text | Count |",
        "| --- | --- | --- | --- | --- |",
    ]
    for (name, category, method, span), n in sorted(m.false_alarms.items()):
        shown = span.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {name} | {category} | {method} | {shown} | {n} |")
    lines += ["", "### Environment", ""]
    lines += [f"- {key}: {value}" for key, value in versions.items()]
    lines.append(f"- Duration: {m.seconds:.1f} s")
    return "\n".join(lines) + "\n"


def versions() -> dict[str, str]:
    from importlib.metadata import version

    names = ("secretum", "presidio-analyzer", "spacy", "fr-core-news-md", "en-core-web-md")
    found: dict[str, str] = {"Python": sys.version.split()[0]}
    for name in names:
        try:
            found[name] = version(name)
        except Exception:  # noqa: BLE001, S112 - a model may be absent
            continue
    return found


if __name__ == "__main__":
    from secretum.detect.presidio import PresidioNer

    sys.stdout.write(render(measure(PresidioNer()), versions()))
