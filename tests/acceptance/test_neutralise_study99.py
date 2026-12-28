# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: neutralise every STUDY-99 file and compare with the ground truth.

Each fixture file goes through both steps of ``neutralise`` with every proposal
accepted (SRS FR-40: a row without a decision is accepted). The exported file is then
read by the oracle of this suite, never by Secretum, and compared with the ground
truth: the thresholds are those of VMP section 7.1.
"""

from __future__ import annotations

import hashlib
import re
import stat
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from tests.acceptance.conftest import Runs
from tests.acceptance.host import CIP_FIXTURES, FINDINGS, FIXTURES, OK, RUN_ID
from tests.acceptance.oracle import (
    CIP_SOURCE,
    KNOWN_FORMAT,
    NAMES_AND_DATES,
    STUDY99_SOURCES,
    THRESHOLD_V10,
    codes_in,
    entities,
    must_keep,
    normalise,
    occurrences,
    searchable_texts,
    well_formed,
)

ALL_FILES = [*STUDY99_SOURCES, CIP_SOURCE.name]
METHOD = re.compile(r"denylist|(pattern|presidio|[a-z]+)(:[\w-]+)+")


def _cip(name: str) -> bool:
    return name == CIP_SOURCE.name


def _source(name: str):  # type: ignore[no-untyped-def]
    return CIP_SOURCE if _cip(name) else FIXTURES / "source" / name


def _transformed_texts(runs: Runs, name: str) -> list[str]:
    """Texts of the transformed file, exported or, after a failed check, in the run folder."""
    done = runs[name]
    assert done.transformed is not None, "the run wrote a transformed file"
    return searchable_texts(done.transformed)


@pytest.mark.req("FR-03")
@pytest.mark.req("FR-17")
@pytest.mark.parametrize("name", ALL_FILES)
def test_review_file_lists_every_denylist_value_with_its_list_code(runs: Runs, name: str) -> None:
    rows = runs[name].review
    by_code = {row["Proposed code"]: row for row in rows}
    for entity in entities(name, _cip(name)):
        if entity.method != "denylist":
            continue
        assert entity.expected_code in by_code, f"{entity.expected_code} not proposed"
        row = by_code[entity.expected_code]
        assert "denylist" in str(row["Methods"])
        assert row["Category"] == entity.category
        assert row["Decision"] == "accept (denylist)", "denylist matches cannot be rejected"


@pytest.mark.req("FR-07")
@pytest.mark.req("FR-20")
@pytest.mark.req("FR-21")
@pytest.mark.req("FR-36")
@pytest.mark.req("FR-40")
@pytest.mark.parametrize("name", ALL_FILES)
def test_review_rows_record_category_method_code_and_context(runs: Runs, name: str) -> None:
    rows = runs[name].review
    assert rows, "the review file lists the proposed replacements"
    codes = [row["Proposed code"] for row in rows]
    assert len(codes) == len(set(codes)), "two different values never share a code"
    for row in rows:
        code = str(row["Proposed code"])
        assert well_formed(code), f"{code} does not follow FR-21"
        assert code.strip("{}").split("_")[0] == row["Category"]
        for method in str(row["Methods"]).replace(";", ",").split(","):
            assert METHOD.fullmatch(method.strip()), "unknown detection method"
        assert isinstance(row["Occurrences"], int) and row["Occurrences"] >= 1
        assert "[" in str(row["Context"]) and "]" in str(row["Context"])
        assert row["Decision"] in (None, "", "accept (denylist)")
        if row["Category"] == "DATE":
            assert re.fullmatch(r"\{DATE_\d{4}\}", code), "dates get {DATE_nnnn} (FR-36)"


@pytest.mark.req("FR-22")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-47")
@pytest.mark.req("FR-62")
@pytest.mark.req("SR-05")
@pytest.mark.req("SR-11")
@pytest.mark.parametrize("name", ALL_FILES)
def test_export_follows_the_check_and_is_named_with_the_run_id(runs: Runs, name: str) -> None:
    done = runs[name]
    assert RUN_ID.fullmatch(done.run_id), "run ID YYYY-MM-DD_Rnnnn"
    folder = runs.host.run_dir(done.run_id, done.study)
    report = (folder / "report.md").read_text("utf-8")
    passed = "Check: passed" in report
    left = {str(p.relative_to(folder)) for p in folder.rglob("*")}
    assert "mapping.json" in left, "the mapping table stays in the run folder"
    assert "review.xlsx" in left and "review.xlsx" in done.run_folder_after_first_step
    assert stat.S_IMODE((folder / "review.xlsx").stat().st_mode) == 0o600
    assert not any(p.suffix == ".xlsx" and "review" in p.name for p in runs.host.outputs.iterdir())
    assert done.transformed is not None
    source = _source(name)
    assert done.transformed.name.endswith(f".{done.run_id}{source.suffix}")
    assert done.transformed.read_bytes()[:2] == source.read_bytes()[:2], "same format"
    if passed:
        assert done.second.status == OK, done.second.output
        assert done.exported == [done.transformed]
        assert done.transformed.name not in left, "deleted from the run folder after export"
        assert not any(p.startswith("source") for p in left), "source copy deleted after export"
    else:
        assert done.second.status == FINDINGS, "a failed check ends with status 1"
        assert done.exported == [], "a failed check blocks the export"
        assert done.transformed.parent == folder, "the transformed file stays in the run folder"


@pytest.mark.req("FR-03")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-50")
@pytest.mark.req("FR-51")
@pytest.mark.req("FR-53")
@pytest.mark.req("FR-54")
@pytest.mark.req("FR-55")
@pytest.mark.req("FR-70")
@pytest.mark.req("TR-11")
@pytest.mark.parametrize("name", ALL_FILES)
def test_no_denylist_value_is_left_in_the_exported_file(runs: Runs, name: str) -> None:
    texts = _transformed_texts(runs, name)
    left = Counter(
        e.category
        for e in entities(name, _cip(name))
        if e.method == "denylist" and occurrences(e.value, texts, fold_case=True)
    )
    assert not left, f"denylist values left, by category: {dict(left)}"


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-67")
@pytest.mark.req("FR-68")
@pytest.mark.req("TR-11")
@pytest.mark.parametrize("name", ALL_FILES)
def test_every_known_format_identifier_is_replaced(runs: Runs, name: str) -> None:
    texts = _transformed_texts(runs, name)
    left = Counter(
        e.category
        for e in entities(name, _cip(name))
        if e.method == "detection" and e.category in KNOWN_FORMAT and occurrences(e.value, texts)
    )
    assert not left, f"known-format identifiers left, by category: {dict(left)}"


@pytest.mark.req("FR-01")
@pytest.mark.req("FR-02")
@pytest.mark.req("FR-69")
@pytest.mark.req("FR-71")
@pytest.mark.req("TR-11")
@pytest.mark.parametrize("kind", ["documents", "listings"])
def test_names_places_and_dates_reach_the_v10_threshold(runs: Runs, kind: str) -> None:
    files = [n for n in ALL_FILES if n.endswith(".csv") == (kind == "listings")]
    found: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for name in files:
        texts = _transformed_texts(runs, name)
        for e in entities(name, _cip(name)):
            if e.method == "detection" and e.category in NAMES_AND_DATES:
                total[e.category] += 1
                found[e.category] += occurrences(e.value, texts) == 0
    rate = sum(found.values()) / sum(total.values())
    detail = {c: f"{found[c]}/{total[c]}" for c in sorted(total)}
    assert rate >= THRESHOLD_V10, f"{kind}: {rate:.1%} replaced, {detail}"


def _allowlisted(name: str) -> set[str]:
    lists = CIP_FIXTURES / "lists" if _cip(name) else FIXTURES / "lists"
    terms = set()
    for path in (lists / "allowlist.txt", FIXTURES / "lists" / "common-allowlist.txt"):
        for line in path.read_text("utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                terms.add(normalise(line.strip()).casefold())
    return terms


def _kept(runs: Runs, name: str, allowlisted: bool) -> list[str]:
    """Parts where a value to keep, allowlisted or not, was replaced."""
    texts = _transformed_texts(runs, name)
    terms = _allowlisted(name)
    return [
        part
        for part, value, count in must_keep(name, _cip(name))
        if (normalise(value).casefold() in terms) == allowlisted
        and occurrences(value, texts) < count
    ]


@pytest.mark.req("FR-05")
@pytest.mark.parametrize("name", ALL_FILES)
def test_allowlisted_terms_are_never_replaced(runs: Runs, name: str) -> None:
    lost = _kept(runs, name, allowlisted=True)
    assert not lost, f"allowlisted terms were replaced, in parts: {lost}"


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[^\W\d_]{3,}", normalise(text).casefold())}


def _rejectable_for(trap: str, proposal: str) -> bool:
    """A proposal explains a replaced trap when they share a word of three letters or
    more, or when the trap is a whole word of the proposal: short traps such as the
    week number "S12" or the phase "I" have no word of three letters."""
    if _words(trap) & _words(proposal):
        return True
    t, p = normalise(trap).casefold(), normalise(proposal).casefold()
    return bool(re.search(rf"(?<![^\W_]){re.escape(t)}(?![^\W_])", p))


@pytest.mark.req("TR-10")
@pytest.mark.req("FR-06")
@pytest.mark.req("FR-40")
@pytest.mark.parametrize("name", ALL_FILES)
def test_common_word_traps_replaced_before_review_can_be_rejected(runs: Runs, name: str) -> None:
    """Decision of Fabien Leclercq on #38 (17/12/2026): the ``must_keep`` values of the
    ground truth apply after the human review. Before review, a trap that is replaced
    shall come from a proposal that the reviewer can reject (not a denylist match);
    ``test_after_human_review_every_value_is_replaced_and_kept_values_stay`` checks
    that the traps are kept once those proposals are rejected."""
    texts = _transformed_texts(runs, name)
    terms = _allowlisted(name)
    rejectable = [str(row["Value"]) for row in runs[name].review if row["Decision"] is None]
    unexplained = [
        part
        for part, value, count in must_keep(name, _cip(name))
        if normalise(value).casefold() not in terms
        and occurrences(value, texts) < count
        and not any(_rejectable_for(value, row) for row in rejectable)
    ]
    assert not unexplained, f"traps replaced by no rejectable proposal, in parts: {unexplained}"


@pytest.mark.req("FR-20")
@pytest.mark.req("FR-21")
@pytest.mark.parametrize("name", ALL_FILES)
def test_codes_in_the_exported_file_are_the_proposed_codes(runs: Runs, name: str) -> None:
    texts = _transformed_texts(runs, name)
    proposed = {row["Proposed code"] for row in runs[name].review}
    found = codes_in(texts)
    assert found, "the exported file holds codes"
    assert found <= proposed, "every code in the file was proposed in the review file"
    assert all(well_formed(code) for code in found)


@pytest.mark.req("FR-42")
@pytest.mark.req("FR-22")
@pytest.mark.parametrize("name", ALL_FILES)
def test_run_report_names_the_run_the_source_hash_and_the_check(runs: Runs, name: str) -> None:
    done = runs[name]
    report = runs.host.run_dir(done.run_id, done.study) / "report.md"
    assert report.is_file()
    text = report.read_text("utf-8")
    assert done.run_id in text
    assert hashlib.sha256(_source(name).read_bytes()).hexdigest() in text
    assert re.search(r"(?i)check: (passed|failed)", text), "the report gives the check result"
    mapping = runs.host.run_dir(done.run_id, done.study) / "mapping.json"
    assert hashlib.sha256(mapping.read_bytes()).hexdigest() in text, (
        "the report records the SHA-256 of the mapping table (SR-01)"
    )


@pytest.mark.req("SR-04")
@pytest.mark.req("FR-42")
@pytest.mark.req("FR-43")
@pytest.mark.req("FR-48")
@pytest.mark.parametrize("name", ALL_FILES)
def test_no_original_value_in_messages_report_log_or_run_records(runs: Runs, name: str) -> None:
    done = runs[name]
    folder = runs.host.run_dir(done.run_id, done.study)
    places = {
        "terminal": done.second.output,
        "report": (folder / "report.md").read_text("utf-8"),
        "run.json": (folder / "run.json").read_text("utf-8"),
        "state.json": (folder / "state.json").read_text("utf-8"),
        "log": (runs.host.data / "logs" / "secretum.log").read_text("utf-8"),
    }
    values = {
        e.value
        for release in ("v1.0", "v1.1")
        for e in entities(name, _cip(name), release)
        if e.part != "filename"
    }
    leaks = sorted(
        place for place, text in places.items() for v in values if occurrences(v, [text])
    )
    assert not leaks, f"original values found in: {sorted(set(leaks))}"


@pytest.mark.req("FR-43")
@pytest.mark.parametrize("name", ["ae-narrative.txt", "site-list.xlsx"])
def test_log_records_both_steps_without_file_or_study_name(runs: Runs, name: str) -> None:
    done = runs[name]
    log = runs.host.data / "logs" / "secretum.log"
    assert stat.S_IMODE(log.stat().st_mode) == 0o600
    lines = [line for line in runs.host.log_lines() if line.get("run_id") == done.run_id]
    assert len(lines) >= 2, "both steps are logged with the run ID"
    for line in lines:
        assert {"time", "user", "operation", "result", "message", "run_id"} <= set(line)
        assert line["operation"] == "neutralise"
        text = str(line)
        assert done.study not in text and name not in text and _source(name).stem not in text


# Default decisions (FR-40: a row without a decision is accepted) ----------------------

DEFAULT_PATH = ["patient-information-sheet.docx", CIP_SOURCE.name]
CIP_DEFAULT_CHECK_FAILS = pytest.mark.xfail(
    strict=True,
    reason="issue #37: with every proposal accepted, values are left and the check fails",
)


def _style_names(path: Path) -> set[str]:
    with zipfile.ZipFile(path) as package:
        styles = package.read("word/styles.xml").decode("utf-8")
    return set(re.findall(r'<w:name w:val="([^"]*)"', styles))


STYLE_NAMES_REPLACED = pytest.mark.xfail(
    strict=True, reason="issue #46: style names taken for names and places by Presidio"
)


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-50")
@pytest.mark.parametrize(
    "name", [pytest.param(n, marks=STYLE_NAMES_REPLACED) for n in DEFAULT_PATH]
)
def test_default_decisions_leave_names_without_data_unchanged(runs: Runs, name: str) -> None:
    """Every proposal accepted, as a person who writes no decision: the style names of
    the document, which hold no value of the ground truth, stay as they were."""
    done = runs[name]
    assert done.transformed is not None
    before, after = _style_names(_source(name)), _style_names(done.transformed)
    changed = sorted(before - after)
    assert not changed, f"{len(changed)} style names changed, for example {changed[:3]}"


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-47")
@pytest.mark.parametrize(
    "name",
    [
        pytest.param(n, marks=CIP_DEFAULT_CHECK_FAILS) if n == CIP_SOURCE.name else n
        for n in DEFAULT_PATH
    ],
)
def test_default_decisions_pass_the_check_and_export(runs: Runs, name: str) -> None:
    done = runs[name]
    assert done.second.status == OK, "every proposal accepted: the check passes"
    assert len(done.exported) == 1


# False positives seen by Fabien on his Mac (18/12/2026) --------------------------------

SYNOPSIS = "protocol-synopsis.docx"


@pytest.mark.xfail(
    strict=True, reason="issue #59: week numbers, a phase numeral, nouns and titles proposed"
)
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-07")
@pytest.mark.parametrize("name", [SYNOPSIS, "ae-narrative.md"])
def test_values_to_keep_are_not_proposed_for_review(runs: Runs, name: str) -> None:
    """The ``must_keep`` values (in the synopsis: week numbers S12 and S24, "phase I",
    common nouns, the title "Président"; in the Markdown narrative: the title "Dr"
    alone, before an investigator's name) are not proposed at all."""
    keep = {normalise(value).casefold() for _, value, _ in must_keep(name)}
    proposed = [
        row["Category"]
        for row in runs[name].review
        if normalise(str(row["Value"])).casefold() in keep
    ]
    assert not proposed, f"values to keep proposed, as: {sorted(proposed)}"


@STYLE_NAMES_REPLACED
@pytest.mark.req("FR-01")
@pytest.mark.req("FR-07")
def test_style_names_are_not_proposed_for_review(runs: Runs) -> None:
    """Word style names ("Footer Char", "No Spacing", "List") are layout, not data."""
    styles = {name.casefold() for name in _style_names(_source(SYNOPSIS))}
    words = {w for name in styles for w in name.split() if w.isalpha() and len(w) >= 3}
    proposed = [
        row["Category"]
        for row in runs[SYNOPSIS].review
        if str(row["Value"]).casefold() in styles | words
    ]
    assert not proposed, f"style names proposed, as: {sorted(proposed)}"
