# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: the window of ``Secretum.app``, through ``secretum window ACTION``.

Written from the interface specification (``docs/validation/window-interface.md``,
SRS section 6.5) and the SRS (FR-14, FR-40, FR-75, FR-84 to FR-88, FR-90, SR-04,
SR-06, SR-07) only. The window holds no rule of its own, so its rules are tested here
without it: one JSON request on the standard input, one JSON answer on the standard
output. What only the window shows (layout, marks, dialogs) is checked by hand in OQ.
"""

from __future__ import annotations

import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.acceptance.host import (
    FIXTURES,
    OK,
    STUDY,
    TIMEOUT,
    Host,
    Result,
    needs_emulated_person,
)
from tests.acceptance.oracle import read_review

NOT_CONFIRMED = 7
REFUSED = 3
NARRATIVE = FIXTURES / "source" / "ae-narrative.txt"
ANSWER_KEYS = {"secretum_version", "command", "exit_status", "status", "message"}


def _window(host: Host, action: str, request: dict, **env: str) -> tuple[Result, dict]:
    """Run ``secretum window ACTION`` as the window does: JSON in, JSON out, no terminal."""
    done = subprocess.run(
        [sys.executable, "-m", "secretum", "window", action],
        input=json.dumps(request).encode("utf-8"),
        capture_output=True,
        env=host.env(**env),
        timeout=TIMEOUT,
        check=False,
        cwd=host.root,
    )
    result = Result(
        done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8")
    )
    answer = json.loads(result.stdout) if result.stdout.strip() else {}
    if answer:
        assert ANSWER_KEYS <= set(answer), "one JSON answer of the documented form"
        assert answer["exit_status"] == result.status
    return result, answer


def _data(result: Result, answer: dict, status: int = OK) -> dict:
    assert result.status == status, answer.get("message", result.stderr)
    assert "data" in answer
    return answer["data"]


def _files_but_log(host: Host) -> dict[Path, bytes]:
    return {
        p: p.read_bytes() for p in host.data.rglob("*") if p.is_file() and "logs" not in p.parts
    }


def _lists(host: Host, study: str = STUDY) -> dict[str, bytes]:
    folder = host.study_dir(study)
    return {name: (folder / name).read_bytes() for name in ("denylist.txt", "allowlist.txt")}


# Answers and refusals --------------------------------------------------------------------


@pytest.mark.req("SR-04")
@pytest.mark.req("SR-07")
def test_the_window_command_does_not_answer_at_a_terminal(host: Host) -> None:
    result = host.run_at_terminal("window", "studies")
    assert result.status == 2
    assert "Velmorance" not in result.output, "no value of the study at a terminal"


@pytest.mark.req("FR-86")
@pytest.mark.req("FR-80")
def test_studies_lists_the_studies_and_counts_the_other_folders(host: Host) -> None:
    (host.data / "not a study").mkdir(mode=0o700)
    (host.data / "STUDY-98").mkdir(mode=0o700)  # no denylist.txt
    data = _data(*_window(host, "studies", {}))
    names = {s["name"]: s for s in data["studies"]}
    assert STUDY in names and names[STUDY]["readable"] is True
    assert names[STUDY]["families"].get("SPONSOR", 0) >= 1, "number of terms by family"
    assert data["set_aside"] >= 1, "folders that are not studies are counted"
    assert "notice" in data


@pytest.mark.req("FR-86")
def test_study_gives_its_terms_with_their_codes(host: Host) -> None:
    data = _data(*_window(host, "study", {"name": STUDY}))
    assert data["name"] == STUDY and data["version"]
    sponsor = [t for t in data["terms"] if t["code"] == "{SPONSOR}"]
    assert len(sponsor) == 1 and "Velmorance Pharma" in sponsor[0]["forms"]


# Creation and completion of a study (FR-84 to FR-86) ------------------------------------

PROTOCOL = """Synopsis

Promoteur : Castelrive Clinical Research
Produit : ALB-4410
Investigateur coordonnateur : Dr Hélène Vasseur
Le laboratoires Velmorance Pharma fournit le comparateur.
"""


@pytest.mark.req("FR-84")
def test_propose_reads_documents_and_writes_nothing(host: Host) -> None:
    document = host.sources / "synopsis.txt"
    document.write_text(PROTOCOL, encoding="utf-8")
    before = _files_but_log(host)
    data = _data(*_window(host, "propose", {"files": [str(document)], "study": STUDY}))
    assert _files_but_log(host) == before, "propose writes nothing (the log only, FR-43)"
    assert data["languages"] == ["fr"]
    sponsors = [t for t in data["terms"] if t["category"] == "SPONSOR"]
    assert any("Castelrive" in t["term"] for t in sponsors)
    terms = [form for t in data["terms"] for form in t["forms"] if not t["known"]]
    assert "Velmorance Pharma" not in terms, "a term of the study is not proposed again"
    assert all(isinstance(t["ticked"], bool) for t in data["terms"])


def _create_request(name: str = "STUDY-97") -> dict:
    return {
        "name": name,
        "participant_pattern": "301-NN-NNN",
        "sites_in_france": True,
        "terms": [
            {"category": "SPONSOR", "forms": ["Castelrive Clinical Research", "Castelrive"]},
            {"category": "INVESTIGATOR", "forms": ["Hélène Vasseur", "Dr Vasseur"]},
        ],
    }


@needs_emulated_person
@pytest.mark.req("FR-85")
@pytest.mark.req("FR-79")
@pytest.mark.req("SR-02")
@pytest.mark.req("SR-06")
def test_create_writes_a_private_study_after_authentication(host: Host) -> None:
    result, answer = _window(host, "create", _create_request(), ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status == NOT_CONFIRMED and answer["cancelled"] is True
    assert not (host.data / "STUDY-97").exists(), "nothing is created without authentication"
    data = _data(*_window(host, "create", _create_request()))
    assert data["terms"] == 2
    folder = host.data / "STUDY-97"
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    denylist = (folder / "denylist.txt").read_text("utf-8")
    assert "{SPONSOR}" in denylist and "Dr Vasseur" in denylist
    assert "301-NN-NNN" in (folder / "study.toml").read_text("utf-8")


@needs_emulated_person
@pytest.mark.req("FR-85")
@pytest.mark.req("FR-79")
@pytest.mark.parametrize("change", ["existing name", "term with a separator"])
def test_create_refuses_before_the_authentication(host: Host, change: str) -> None:
    request = _create_request(STUDY if change == "existing name" else "STUDY-97")
    if change == "term with a separator":
        request["terms"][0]["forms"] = ["Castelrive ; Norvane"]
    before = _lists(host)
    result, answer = _window(host, "create", request, ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status == REFUSED, "refused before the authentication, not cancelled"
    assert "data" not in answer
    assert "Castelrive" not in answer["message"] and "Norvane" not in answer["message"]
    assert _lists(host) == before
    assert not (host.data / "STUDY-97").exists()


@needs_emulated_person
@pytest.mark.req("FR-86")
@pytest.mark.req("FR-75")
def test_complete_adds_spellings_and_allowlist_terms_and_keeps_the_codes(host: Host) -> None:
    study = _data(*_window(host, "study", {"name": STUDY}))
    codes = {t["code"]: t["forms"] for t in study["terms"]}
    denylist_before = (host.study_dir() / "denylist.txt").read_text("utf-8")
    request = {
        "name": STUDY,
        "version": study["version"],
        "terms": [
            {"category": "SPONSOR", "forms": ["Velmorance Labs"], "known": "Velmorance Pharma"},
            {"category": "SITE", "forms": ["Clinique des Aubépines"], "known": ""},
        ],
        "allowed": ["score de Glasgow"],
    }
    _data(*_window(host, "complete", request))
    after = _data(*_window(host, "study", {"name": STUDY}))
    by_code = {t["code"]: t["forms"] for t in after["terms"]}
    for code, forms in codes.items():
        assert by_code[code][: len(forms)] == forms, "lines and codes already there never change"
    assert "Velmorance Labs" in by_code["{SPONSOR}"], "a new spelling takes the code of its term"
    new = [c for c in by_code if c not in codes]
    assert len(new) == 1 and new[0].startswith("{SITE_"), "a new term takes a free code"
    denylist_after = (host.study_dir() / "denylist.txt").read_text("utf-8").splitlines()
    old = [line for line in denylist_before.splitlines() if line and not line.startswith("#")]
    assert all(any(new.startswith(line) for new in denylist_after) for line in old), (
        "no term, spelling or code of the denylist is changed or removed"
    )
    allowlist = (host.study_dir() / "allowlist.txt").read_text("utf-8")
    assert "score de Glasgow" in allowlist, "FR-75: a kept value enters the allowlist"
    stale = _window(host, "complete", request, ACCEPTANCE_TOUCH_ID="cancel")[0]
    assert stale.status == REFUSED, "a study changed since it was read is refused"


@needs_emulated_person
@pytest.mark.req("FR-86")
@pytest.mark.req("FR-75")
def test_complete_refuses_a_term_both_in_the_denylist_and_the_allowlist(host: Host) -> None:
    study = _data(*_window(host, "study", {"name": STUDY}))
    request = {
        "name": STUDY,
        "version": study["version"],
        "terms": [{"category": "SITE", "forms": ["Clinique des Aubépines"], "known": ""}],
        "allowed": ["Clinique des Aubépines"],
    }
    before = _lists(host)
    result, _ = _window(host, "complete", request, ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status in (2, REFUSED)
    assert _lists(host) == before


# Review of a document (FR-40, FR-87, FR-88, FR-14, FR-75) ---------------------------------


def _neutralise(host: Host) -> dict:
    source = host.add_source(NARRATIVE)
    return _data(*_window(host, "neutralise", {"file": str(source), "study": STUDY}))


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-40")
def test_the_review_of_the_window_is_the_review_file(host: Host) -> None:
    review = _neutralise(host)
    assert review["in_icloud"] is False and review["no_pattern"] is False
    assert host.outputs_of(review["run"]) == [], "nothing is replaced at the first step"
    rows = read_review(host.run_dir(review["run"]) / "review.xlsx")
    items = review["items"]
    assert len(items) == len(rows)
    by_id = {str(row["ID"]): row for row in rows}
    for item in items:  # ``id`` names the row of review.xlsx, used by decide and apply
        row = by_id[str(item["id"])]
        assert item["code"] == row["Proposed code"] and item["value"] == row["Value"]
        assert item["to_decide"] == row["Needs decision"], "same values to decide (FR-40)"
        assert item["locked"] == (row["Decision"] == "accept (denylist)")
    for mark in review["marks"]:
        shown = review["text"][mark["start"] : mark["start"] + mark["length"]]
        assert shown.strip(), "each mark stands on text of the document"
    again = _data(*_window(host, "review", {"run": review["run"]}))
    assert again["items"] == items


@needs_emulated_person
@pytest.mark.req("FR-87")
@pytest.mark.req("FR-40")
@pytest.mark.req("SR-06")
def test_apply_is_refused_before_authentication_while_a_value_has_no_decision(
    host: Host,
) -> None:
    review = _neutralise(host)
    assert any(i["to_decide"] for i in review["items"]), "precondition: values to decide"
    result, answer = _window(host, "apply", {"run": review["run"]}, ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status == REFUSED, "refused before the authentication"
    for item in review["items"]:
        assert str(item["value"]) not in answer["message"]
    assert host.outputs_of(review["run"]) == []


@needs_emulated_person
@pytest.mark.req("FR-87")
@pytest.mark.req("FR-88")
@pytest.mark.req("FR-14")
@pytest.mark.req("FR-75")
def test_apply_exports_and_proposes_additions_without_writing_a_list(host: Host) -> None:
    review = _neutralise(host)
    undecided = [i for i in review["items"] if i["to_decide"]]
    rejected = undecided[0]
    decisions = {str(i["id"]): "accept" for i in undecided[1:]}
    decisions[str(rejected["id"])] = "reject"
    kept = _data(*_window(host, "decide", {"run": review["run"], "decisions": decisions}))
    assert kept["undecided"] == 0
    before = _lists(host)
    data = _data(*_window(host, "apply", {"run": review["run"], "decisions": decisions}))
    assert data["exported"] is True and host.outputs_of(review["run"])
    assert _lists(host) == before, "nothing enters a list by apply"
    known = {
        form
        for term in _data(*_window(host, "study", {"name": STUDY}))["terms"]
        for form in term["forms"]
    }
    proposed = [form for t in data["terms"] for form in t["forms"]]
    assert not any(form in known for form in proposed), "a term of the study is not proposed"
    accepted = {str(i["value"]) for i in undecided[1:]}
    assert all(any(form in accepted for form in t["forms"]) or t["known"] for t in data["terms"]), (
        "denylist proposals come from values neutralised by a decision"
    )
    assert [k["term"] for k in data["kept"]] == [str(rejected["value"])], (
        "FR-75: the value rejected in the review is proposed for the allowlist, alone"
    )
    assert data["version"]


@needs_emulated_person
@pytest.mark.req("FR-87")
@pytest.mark.req("FR-24")
def test_discard_deletes_a_review_not_applied_and_only_that(host: Host) -> None:
    review = _neutralise(host)
    run = review["run"]
    result, answer = _window(host, "discard", {"run": run}, ACCEPTANCE_TOUCH_ID="cancel")
    assert result.status == NOT_CONFIRMED and answer["cancelled"] is True
    assert (host.run_dir(run) / "review.xlsx").exists()
    _data(*_window(host, "discard", {"run": run}))
    assert not (host.run_dir(run) / "review.xlsx").exists()
    assert not (host.run_dir(run) / "source").exists(), "with its copies"


# Restore and check from the home screen (FR-90) -----------------------------------------


def _exported(host: Host) -> tuple[str, Path]:
    review = _neutralise(host)
    decisions = {str(i["id"]): "accept" for i in review["items"] if i["to_decide"]}
    data = _data(*_window(host, "apply", {"run": review["run"], "decisions": decisions}))
    return review["run"], Path(data["shown"])


@needs_emulated_person
@pytest.mark.req("FR-90")
@pytest.mark.req("FR-23")
@pytest.mark.req("SR-06")
def test_restore_from_the_window_reads_the_run_in_the_name(host: Host) -> None:
    run, exported = _exported(host)
    returned = host.add_source(exported, f"returned-{exported.name}")
    document = _data(*_window(host, "document", {"file": str(returned)}))
    assert document["run"] == run
    assert {"run": run, "study": STUDY} in document["runs"]
    result, answer = _window(
        host, "restore", {"file": str(returned), "run": run}, ACCEPTANCE_TOUCH_ID="cancel"
    )
    assert result.status == NOT_CONFIRMED and answer["cancelled"] is True
    data = _data(*_window(host, "restore", {"file": str(returned), "run": run}))
    assert data["restored"] > 0 and data["anomalies"] == []
    restored = Path(data["shown"]).read_text("utf-8")
    assert restored == NARRATIVE.read_text("utf-8"), "the values are put back"


@needs_emulated_person
@pytest.mark.req("FR-90")
@pytest.mark.req("FR-45")
def test_check_from_the_window_uses_the_run_of_an_exported_file(host: Host) -> None:
    run, exported = _exported(host)
    document = _data(*_window(host, "document", {"file": str(exported)}))
    assert document["checked_as_run"] is True
    data = _data(*_window(host, "check", {"file": str(exported), "study": ""}))
    assert data["run"] == run and data["passed"] is True
    source = host.add_source(NARRATIVE, "plain.txt")
    result, answer = _window(host, "check", {"file": str(source), "study": STUDY})
    plain = _data(result, answer, status=1)
    assert plain["run"] == "" and plain["passed"] is False
    assert all(set(f) == {"category", "part"} for f in plain["findings"]), "never a value"
