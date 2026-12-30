# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: the review file and the second step of ``neutralise`` (FR-40, FR-49).

The person's decisions are written in ``review.xlsx`` as the user guide describes,
then applied with ``neutralise --run`` at an (emulated) terminal, confirmed by the
(emulated) macOS authentication.
"""

from __future__ import annotations

import re
from pathlib import Path

import openpyxl
import pytest

from tests.acceptance.host import (
    CIP_FIXTURES,
    CIP_PATTERN,
    CIP_STUDY,
    FINDINGS,
    FIXTURES,
    OK,
    STUDY,
    Host,
    needs_emulated_person,
)
from tests.acceptance.oracle import (
    CIP_SOURCE,
    STUDY99_SOURCES,
    decide,
    entities,
    must_keep,
    normalise,
    occurrences,
    read_review,
    searchable_texts,
)

pytestmark = needs_emulated_person

NARRATIVE = FIXTURES / "source" / "ae-narrative.txt"


def _review(host: Host, run_id: str, study: str = STUDY) -> Path:
    return host.run_dir(run_id, study) / "review.xlsx"


def _exported(host: Host, run_id: str) -> Path:
    files = host.outputs_of(run_id)
    assert len(files) == 1, "one file exported"
    return files[0]


def _folder_state(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


# Decisions --------------------------------------------------------------------------


@pytest.mark.req("FR-36")
@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
def test_rejected_date_stays_unchanged_and_does_not_fail_the_check(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    rows = read_review(_review(host, run_id))
    dates = [str(r["Value"]) for r in rows if r["Category"] == "DATE"]
    assert len(dates) >= 2
    kept, replaced = dates[0], dates[1:]
    decide(_review(host, run_id), {kept: "reject"})
    result = host.second_step(run_id)
    assert result.status == OK, result.output
    texts = searchable_texts(_exported(host, run_id))
    assert occurrences(kept, texts) >= 1, "a rejected date is kept unchanged (FR-36)"
    assert all(occurrences(date, texts) == 0 for date in replaced)
    assert re.search(r"\{DATE_\d{4}\}", texts[-1]), "accepted dates become {DATE_nnnn}"


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-05")
def test_added_term_is_replaced_everywhere_even_if_allowlisted(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    review = _review(host, run_id)
    proposed = {str(r["Proposed code"]) for r in read_review(review)}
    assert not any(code.startswith("{TERM_") for code in proposed)
    decide(review, {}, additions=(("NT-proBNP", "TERM"),))  # allowlisted in STUDY-99
    result = host.second_step(run_id)
    assert result.status == OK, result.output
    texts = searchable_texts(_exported(host, run_id))
    assert occurrences("NT-proBNP", texts) == 0, "the allowlist does not apply to added terms"
    assert "{TERM_0001}" in texts[-1], "added terms take the next free number"


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    "change",
    ["reject a denylist match", "change a value", "unknown decision", "unknown added category"],
)
def test_invalid_review_file_stops_the_run(host: Host, change: str) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    review = _review(host, run_id)
    rows = read_review(review)
    denylisted = next(str(r["Value"]) for r in rows if r["Decision"] == "accept (denylist)")
    other = next(str(r["Value"]) for r in rows if r["Decision"] is None)
    if change == "reject a denylist match":
        decide(review, {denylisted: "reject"})
    elif change == "unknown decision":
        decide(review, {other: "maybe"})
    elif change == "unknown added category":
        decide(review, {}, additions=(("dyspnée", "SYMPTOM"),))
    else:
        book = openpyxl.load_workbook(review)
        sheet = book["Review"]
        sheet.cell(2, 5).value = "something else"
        book.save(review)
    result = host.second_step(run_id)
    assert result.status not in (OK, FINDINGS), "an invalid review file stops the run"
    assert host.outputs_of(run_id) == []
    assert denylisted not in result.output and other not in result.output


MODEL_ONLY = re.compile(r"presidio:(PERSON|LOCATION)")


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-04")
def test_names_found_by_the_model_alone_need_a_decision(host: Host) -> None:
    """FR-40 (decision of 30/12/2026): a person or place found only by the language
    model has a yellow decision cell; the first step gives their number, and the
    decisions are refused, without any value in the message, while one is empty. A
    row found by a pattern or the denylist may stay empty (accepted)."""
    source = host.add_source(NARRATIVE)
    first = host.run("neutralise", "--json", "--study", STUDY, source)
    assert first.status == OK, first.summary
    (run_id,) = host.run_ids()
    review = _review(host, run_id)
    rows = read_review(review)
    yellow = [r for r in rows if r["Needs decision"]]
    assert yellow, "precondition: the narrative has names found by the model alone"
    for row in rows:
        methods = str(row["Methods"]).split(", ")
        if all(MODEL_ONLY.fullmatch(m) for m in methods):
            assert row["Needs decision"], f"a {row['Category']} found by the model alone"
        if any(m.startswith(("pattern:", "denylist")) for m in methods):
            assert not row["Needs decision"], f"a {row['Category']} found by {methods}"
    assert str(len(yellow)) in first.output, "the first step gives the number to decide"
    before = review.read_bytes()
    refused = host.second_step(run_id, decide_yellow=False)
    assert refused.status not in (OK, FINDINGS), "an empty yellow cell refuses the review"
    assert host.outputs_of(run_id) == []
    assert review.read_bytes() == before
    for row in yellow:
        assert str(row["Value"]) not in refused.output, "no value in the message"
    assert host.second_step(run_id).status == OK, "once decided, the review is applied"


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-49")
@pytest.mark.parametrize("change", ["lists", "source copy", "participant pattern"])
def test_decisions_are_refused_when_what_they_depend_on_changed(host: Host, change: str) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    if change == "lists":
        with (host.study_dir() / "allowlist.txt").open("a", encoding="utf-8") as handle:
            handle.write("dyspnée\n")
    elif change == "participant pattern":
        (host.study_dir() / "study.toml").write_text(
            'participant_pattern = "202-NNN-NN"\n', encoding="utf-8"
        )
    else:
        copies = [p for p in (host.run_dir(run_id) / "source").rglob("*") if p.is_file()]
        assert len(copies) == 1, "the run folder keeps a copy of the source"
        copies[0].write_bytes(copies[0].read_bytes() + b"\n")
    result = host.second_step(run_id)
    assert result.status not in (OK, FINDINGS)
    assert host.outputs_of(run_id) == []


@pytest.mark.req("FR-40")
def test_decisions_are_applied_once(host: Host) -> None:
    run_id = host.first_step(host.add_source(NARRATIVE))
    assert host.second_step(run_id).status == OK
    exported = _exported(host, run_id).read_bytes()
    again = host.second_step(run_id)
    assert again.status not in (OK, FINDINGS), "decisions already applied are refused"
    assert _exported(host, run_id).read_bytes() == exported


# Replay -----------------------------------------------------------------------------


@pytest.mark.req("FR-08")
@pytest.mark.req("FR-49")
@pytest.mark.parametrize("name", ["ae-narrative.md", "protocol-synopsis.docx", "site-list.xlsx"])
def test_replay_gives_the_same_proposals_codes_and_text(host: Host, name: str) -> None:
    results = []
    for copy in ("a", "b"):
        source = host.add_source(FIXTURES / "source" / name, f"{copy}-{name}")
        run_id = host.first_step(source)
        rows = read_review(_review(host, run_id))
        assert host.second_step(run_id).status == OK
        texts = searchable_texts(_exported(host, run_id))[2:]  # without the file name
        results.append((rows, [t.replace(run_id, "RUN") for t in texts]))
    assert results[0][0] == results[1][0], "same detections and codes (FR-08)"
    assert results[0][1] == results[1][1], "same transformed text (FR-49)"


# Human review reaches 100 % (VMP section 7.1) ----------------------------------------


def _is_data(proposal: str, truth_value: str) -> bool:
    """What a careful reviewer accepts: the value itself, a longer span holding it, or
    a part of it made of whole words with at least one word of three letters
    ("place des Glycines" in an address). A fragment such as "M", "Is" or "Char" is
    rejected: accepted, it would be replaced everywhere in the file (#37)."""
    p, t = normalise(proposal).casefold(), normalise(truth_value).casefold()
    if t in p:
        return True
    whole = re.search(rf"(?<![^\W_]){re.escape(p)}(?![^\W_])", t)
    return bool(whole) and bool(re.search(r"[^\W\d_]{3,}", p))


def _covered(value: str, kept: list[str]) -> bool:
    """A careful reviewer adds a value unless the kept rows cover it whole: one of them
    is data of the value, and each word of three letters or more of the value is in a
    kept row ("Dupont" kept does not cover "Jean-Marie Dupont")."""
    if not any(_is_data(v, value) for v in kept):
        return False
    rows = [normalise(v).casefold() for v in kept]
    return all(
        any(re.search(rf"(?<![^\W_]){re.escape(word)}(?![^\W_])", row) for row in rows)
        for word in re.findall(r"[^\W\d_]{3,}", normalise(value).casefold())
    )


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
@pytest.mark.req("TR-11")
@pytest.mark.parametrize(
    "name",
    [
        *STUDY99_SOURCES,
        CIP_SOURCE.name,
    ],
)
def test_after_human_review_every_value_is_replaced_and_kept_values_stay(
    tmp_path: Path, name: str
) -> None:
    cip = name == CIP_SOURCE.name
    study = CIP_STUDY if cip else STUDY
    host = Host(tmp_path)
    host.install_study()
    host.install_study(CIP_STUDY, lists=CIP_FIXTURES / "lists", pattern=CIP_PATTERN)
    run_id = host.first_step(
        host.add_source(CIP_SOURCE if cip else FIXTURES / "source" / name), study
    )
    review = _review(host, run_id, study)
    rows = read_review(review)
    truth = entities(name, cip)
    every_value = [e.value for release in ("v1.0", "v1.1") for e in entities(name, cip, release)]
    # The reviewer rejects what is not data, and adds what was missed.
    rejected = {
        str(r["Value"]): "reject"
        for r in rows
        if r["Decision"] is None and not any(_is_data(str(r["Value"]), v) for v in every_value)
    }
    missed = []
    for e in truth:
        kept = [str(r["Value"]) for r in rows if str(r["Value"]) not in rejected]
        if e.method == "detection" and not _covered(e.value, kept):
            if (e.value, e.category) not in missed:
                missed.append((e.value, e.category))
    decide(review, rejected, additions=tuple(missed))
    result = host.second_step(run_id)
    folder = host.run_dir(run_id, study)
    transformed = host.outputs_of(run_id) or [
        p for p in folder.iterdir() if p.is_file() and run_id in p.name
    ]
    assert transformed, result.output
    texts = searchable_texts(transformed[0])
    left = sorted(
        {e.category for e in truth if occurrences(e.value, texts, e.method == "denylist")}
    )
    assert not left, f"values left after review, by category: {left}"
    lost = [
        part for part, value, count in must_keep(name, cip) if occurrences(value, texts) < count
    ]
    assert not lost, f"values to keep were replaced after review, in parts: {lost}"
    assert result.status == OK, "after a complete review the check passes and the file is exported"
