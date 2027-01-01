# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The review of a document in the window: ``secretum window`` (FR-40, FR-87, FR-88).

The terms are fictitious. The language model is replaced by a fixed list of names, so
that some values need a decision (FR-40).
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from secretum import cli
from secretum.config import DataRootLayout, load_study_config
from secretum.detect.matching import Detection
from secretum.environment import EnvironmentRefused
from secretum.exitcodes import ExitStatus
from secretum.liststore import load_lists
from secretum.runlog import read_entries
from secretum.window import FRENCH
from tests.integration.test_neutralise_command import (  # noqa: F401
    home,
    outputs,
    run_folder,
)
from tests.integration.test_window import ask
from tests.unit.test_cli import FakeHost

ROOT = "IA/Secretum"
DOCUMENT = "IA/Confidentiel/letter.md"
TEXT = """\
\U0001f4c4 Letter about VLM-2817-202, 14 March 2027.

Reviewed by Théo Lambrecht before the visit. A Foley catheter was used.
Théo Lambrecht signed. Contact: Odile Marchetaux, Brivane Logistics.
"""
NAMES = ("Théo Lambrecht", "Foley")


class Names:
    """A language model that finds only :data:`NAMES`."""

    model_version = "names-1"

    def for_language(self, _language: str) -> "Names":
        return self

    def detect(self, text: str) -> list[Detection]:
        return [
            Detection(match.start(), match.end(), "PERSON", "presidio:PERSON")
            for name in NAMES
            for match in re.finditer(re.escape(name), text)
        ]


@pytest.fixture
def names(monkeypatch: pytest.MonkeyPatch, home: Path) -> Path:  # noqa: F811
    monkeypatch.setattr(cli, "_presidio", Names)
    (home / DOCUMENT).write_text(TEXT, encoding="utf-8")
    return home


def start(home: Path) -> dict[str, Any]:  # noqa: F811
    request = {"file": str(home / DOCUMENT), "study": "STUDY-99"}
    status, answer, err = ask(home, "neutralise", request)
    assert status == ExitStatus.OK, (answer, err)
    data: dict[str, Any] = answer["data"]
    return data


def shown(data: dict[str, Any], start_: int, length: int) -> str:
    """What stands at a position counted in UTF-16 units, as the window counts."""
    encoded = data["text"].encode("utf-16-le")
    return str(encoded[2 * start_ : 2 * (start_ + length)].decode("utf-16-le"))


def item(data: dict[str, Any], value: str) -> dict[str, Any]:
    (found,) = [item for item in data["items"] if item["value"] == value]
    return dict(found)


def decisions(data: dict[str, Any], **by_value: str) -> dict[str, str]:
    names_ = {"theo": "Théo Lambrecht", "foley": "Foley", "date": "14 March 2027"}
    return {str(item(data, names_[key])["id"]): choice for key, choice in by_value.items()}


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-40")
def test_the_window_shows_the_text_and_what_is_proposed(names: Path) -> None:
    data = start(names)
    assert data["text"].startswith("\U0001f4c4 Letter about")
    codes = {entry["code"]: entry["value"] for entry in data["items"]}
    places = [(m["code"], shown(data, m["start"], m["length"])) for m in data["marks"]]
    # The first line holds a character of two UTF-16 units: the positions follow.
    assert places and all(codes[code] == value for code, value in places)
    assert [value for _, value in places].count("Théo Lambrecht") == 2
    assert item(data, "Théo Lambrecht")["to_decide"] and item(data, "Foley")["to_decide"]
    assert not item(data, "14 March 2027")["to_decide"]
    assert item(data, "VLM-2817-202")["locked"]
    assert data["sections"][0] == {"start": 0, "part": "body"}
    assert "file-name" in {section["part"] for section in data["sections"]}
    # Nothing is replaced, and the review file is there too.
    assert outputs(names) == [] and (run_folder(names) / "review.xlsx").is_file()


@pytest.mark.req("FR-87")
@pytest.mark.req("SR-04")
def test_a_review_can_be_left_and_opened_again(names: Path) -> None:
    data = start(names)
    additions = [{"term": "Odile Marchetaux", "category": "PERSON"}]
    host = FakeHost()
    request = {
        "run": data["run"],
        "decisions": decisions(data, foley="reject"),
        "additions": additions,
    }
    status, answer, err = ask(names, "decide", request, host=host)
    assert status == ExitStatus.OK, answer
    assert answer["data"] == {"undecided": 1} and host.reasons == []
    status, answer, _ = ask(names, "studies")
    waiting = {"run": data["run"], "study": "STUDY-99", "document": "letter.md", "undecided": 1}
    waiting |= {"to_export": False, "outdated": False, "copy": ""}
    assert answer["data"]["reviews"] == [waiting]
    status, answer, _ = ask(names, "review", {"run": data["run"]})
    again = answer["data"]
    assert item(again, "Foley")["decision"] == "reject"
    assert item(again, "Théo Lambrecht")["decision"] == ""
    (added,) = again["additions"]
    assert added["term"] == "Odile Marchetaux" and len(added["places"]) == 1
    assert again["text"] == data["text"] and again["marks"] == data["marks"]
    log = json.dumps(list(read_entries(names / ROOT / "logs")), ensure_ascii=False, default=str)
    assert "Foley" not in log and "Marchetaux" not in log and "letter" not in log + err


@pytest.mark.req("FR-87")
@pytest.mark.req("SR-06")
@pytest.mark.req("SR-07")
@pytest.mark.req("FR-47")
def test_the_decisions_are_applied_after_touch_id(names: Path) -> None:
    data = start(names)
    additions = [
        {"term": "Odile Marchetaux", "category": "PERSON"},
        {"term": "Brivane Logistics", "category": "VENDOR"},
    ]
    host = FakeHost()
    request = {"run": data["run"], "decisions": decisions(data, foley="reject"), "additions": []}
    status, answer, _ = ask(names, "apply", request, host=host, language="fr_FR.UTF-8")
    assert status == ExitStatus.REFUSED and "décision" in answer["message"]
    assert host.reasons == []  # nobody confirms for nothing

    request["decisions"] = decisions(data, foley="reject", theo="accept")
    request["additions"] = additions
    refused = FakeHost(authenticated=False)
    status, _, _ = ask(names, "apply", request, host=refused)
    assert status == ExitStatus.NOT_CONFIRMED and outputs(names) == []

    status, answer, err = ask(names, "apply", request, host=host)
    assert status == ExitStatus.OK, (answer, err)
    (reason,) = host.reasons
    assert data["run"] in reason and "1 kept in clear text" in reason
    (exported,) = outputs(names)
    text = exported.read_text(encoding="utf-8")
    assert "Lambrecht" not in text and "Marchetaux" not in text and "Brivane" not in text
    assert "A Foley catheter" in text
    result = answer["data"]
    assert result["exported"] and result["shown"] == str(exported) and result["findings"] == []
    # What was decided is proposed for the lists of the study (FR-14, FR-75).
    forms = {tuple(term["forms"]): term["category"] for term in result["terms"]}
    assert forms == {
        ("Théo Lambrecht",): "PERSON",
        ("Odile Marchetaux",): "PERSON",
        ("Brivane Logistics",): "VENDOR",
    }
    assert result["kept"] == [{"category": "PERSON", "term": "Foley"}]
    status, answer, _ = ask(names, "studies")
    assert answer["data"]["reviews"] == []


@pytest.mark.req("FR-14")
@pytest.mark.req("FR-75")
@pytest.mark.req("FR-88")
@pytest.mark.req("SR-06")
def test_the_lists_of_the_study_are_completed_from_the_review(names: Path) -> None:
    data = start(names)
    choices = decisions(data, foley="reject", theo="accept", date="reject")
    _, answer, _ = ask(names, "apply", {"run": data["run"], "decisions": choices})
    result = answer["data"]
    assert [kept["term"] for kept in result["kept"]] == ["Foley"]  # never a date
    assert "CRO" in result["empty"] or "VENDOR" in result["empty"]
    missing = result["empty"][0]
    host = FakeHost()
    request = {
        "name": "STUDY-99",
        "version": result["version"],
        "terms": [{"category": "PERSON", "forms": ["Théo Lambrecht"], "known": ""}],
        "allowed": ["Foley"],
        "not_applicable": [missing],
    }
    status, answer, _ = ask(names, "complete", request, host=host)
    assert status == ExitStatus.OK, answer
    assert host.reasons == [
        "Secretum: complete the study STUDY-99: 1 term(s) added or completed, and 1 always"
        " kept in clear text"
    ]
    layout = DataRootLayout(names / ROOT)
    lists = load_lists(layout, "STUDY-99")
    assert "Foley" in lists.allowlist.terms
    assert "Théo Lambrecht" in {entry.term for entry in lists.denylist.entries}
    assert load_study_config(layout, "STUDY-99").not_applicable == (missing,)
    # The next document needs no decision, and the family is not recalled any more.
    again = start(names)
    assert not any(entry["to_decide"] for entry in again["items"])
    assert "Foley" not in {entry["value"] for entry in again["items"]}
    status, answer, _ = ask(names, "studies")
    (study,) = [s for s in answer["data"]["studies"] if s["name"] == "STUDY-99"]
    assert study["not_applicable"] == [missing]


@pytest.mark.req("FR-75")
@pytest.mark.parametrize(
    "allowed", [["Théo Lambrecht"], ["theo lambrecht"], ["a; b"], ["# x"], ["-"]]
)
def test_a_wrong_term_for_the_allowlist_changes_nothing(names: Path, allowed: list[str]) -> None:
    _, answer, _ = ask(names, "study", {"name": "STUDY-99"})
    before = {p.name: p.read_bytes() for p in (names / ROOT / "STUDY-99").glob("*.t*")}
    host = FakeHost()
    request = {
        "name": "STUDY-99",
        "version": answer["data"]["version"],
        "terms": [{"category": "PERSON", "forms": ["Théo Lambrecht"]}],
        "allowed": allowed,
    }
    status, answer, _ = ask(names, "complete", request, host=host)
    assert status == ExitStatus.REFUSED and answer["message"] in FRENCH
    assert host.reasons == []
    assert {p.name: p.read_bytes() for p in (names / ROOT / "STUDY-99").glob("*.t*")} == before


@pytest.mark.req("FR-87")
def test_a_term_selected_in_the_text_is_located(names: Path) -> None:
    data = start(names)
    status, answer, _ = ask(names, "locate", {"text": data["text"], "term": " théo  lambrecht "})
    assert status == ExitStatus.OK and answer["data"]["term"] == "théo lambrecht"
    places = [shown(data, *place) for place in answer["data"]["places"]]
    assert places == ["Théo Lambrecht", "Théo Lambrecht"]
    for term in ("Lambre", "used.\nThéo", "", "{X}", "x" * 201):
        status, answer, _ = ask(names, "locate", {"text": data["text"], "term": term})
        assert status == ExitStatus.REFUSED and answer["message"] in FRENCH, term


@pytest.mark.req("FR-87")
@pytest.mark.parametrize(
    "change",
    [
        {"decisions": {"999": "accept"}},
        {"decisions": {"LOCKED": "reject"}},
        {"decisions": {"1": "maybe"}},
        {"additions": [{"term": "a{b", "category": "PERSON"}]},
        {"additions": [{"term": "Odile", "category": "OTHER"}]},
        {"additions": [{"term": "Odile", "category": "PERSON"}] * 2},
    ],
)
def test_a_wrong_decision_is_not_kept(names: Path, change: dict[str, Any]) -> None:
    data = start(names)
    review = run_folder(names) / "review.xlsx"
    before = review.read_bytes()
    if "LOCKED" in change.get("decisions", {}):
        change = {"decisions": {str(item(data, "VLM-2817-202")["id"]): "reject"}}
    status, answer, _ = ask(names, "decide", {"run": data["run"], **change})
    assert status == ExitStatus.REFUSED, answer
    assert review.read_bytes() == before and "Odile" not in str(answer)


@pytest.mark.req("FR-87")
@pytest.mark.parametrize("decisions_", [[], {"a": "accept"}, {"1": 1}])
def test_malformed_decisions_are_refused(names: Path, decisions_: object) -> None:
    data = start(names)
    status, _, _ = ask(names, "decide", {"run": data["run"], "decisions": decisions_})
    assert status == ExitStatus.USAGE


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-24")
@pytest.mark.req("SR-06")
def test_a_review_can_be_given_up(names: Path) -> None:
    data = start(names)
    folder = run_folder(names)
    refused = FakeHost(authenticated=False)
    assert ask(names, "discard", {"run": data["run"]}, host=refused)[0] == ExitStatus.NOT_CONFIRMED
    assert (folder / "review.xlsx").exists()
    assert ask(names, "discard", {"run": data["run"]})[0] == ExitStatus.OK
    assert not (folder / "review.xlsx").exists() and not (folder / "source").exists()
    assert ask(names, "studies")[1]["data"]["reviews"] == []


@pytest.mark.req("FR-87")
@pytest.mark.req("SR-07")
def test_a_run_already_applied_is_never_given_up_in_the_window(names: Path) -> None:
    data = start(names)
    choices = decisions(data, foley="reject", theo="accept")
    assert ask(names, "apply", {"run": data["run"], "decisions": choices})[0] == ExitStatus.OK
    host = FakeHost()
    status, answer, _ = ask(names, "discard", {"run": data["run"]}, host=host)
    assert status == ExitStatus.REFUSED and answer["message"] in FRENCH and host.reasons == []
    assert (run_folder(names) / "mapping.json").exists()  # restore stays possible
    for action in ("review", "decide", "apply"):
        assert ask(names, action, {"run": data["run"]}, host=host)[0] == ExitStatus.REFUSED
    assert host.reasons == []


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-41")
def test_a_failed_check_is_shown_without_any_value(
    names: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from secretum import runner
    from secretum.check import CheckResult, Finding

    found = CheckResult((Finding("denylist", "PERSON", "body", "denylist"),), (), 0, {})
    data = start(names)
    monkeypatch.setattr(runner, "check_file", lambda *_a, **_k: found)
    choices = decisions(data, foley="reject", theo="accept")
    status, answer, err = ask(names, "apply", {"run": data["run"], "decisions": choices})
    assert status == ExitStatus.FINDINGS and outputs(names) == [], err
    assert answer["data"]["exported"] is False
    assert answer["data"]["findings"] == [{"category": "PERSON", "part": "body"}]
    assert Path(answer["data"]["shown"]).name == "report.md"


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-40")
def test_an_export_that_failed_is_tried_again(names: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from secretum import runner

    def refuse(*_args: object) -> None:
        raise EnvironmentRefused("the outputs folder cannot be written")

    data = start(names)
    choices = decisions(data, foley="reject", theo="accept")
    request = {"run": data["run"], "decisions": choices}
    with monkeypatch.context() as patch:
        patch.setattr(runner, "_export", refuse)
        assert ask(names, "apply", request)[0] == ExitStatus.REFUSED
    # It waits on the home screen, to be exported only: nothing of it can be deleted there.
    (waiting,) = ask(names, "studies")[1]["data"]["reviews"]
    assert waiting["run"] == data["run"] and waiting["to_export"] and waiting["undecided"] == 0
    host = FakeHost()
    assert ask(names, "discard", {"run": data["run"]}, host=host)[0] == ExitStatus.REFUSED
    assert host.reasons == [] and (run_folder(names) / "mapping.json").exists()
    request = {"run": data["run"]}
    status, answer, _ = ask(names, "apply", request, host=host)
    assert status == ExitStatus.OK and answer["data"]["exported"]
    assert "export the neutralised document" in host.reasons[0] and len(outputs(names)) == 1


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-49")
def test_a_review_out_of_date_is_shown_and_can_start_again(names: Path) -> None:
    data = start(names)
    denylist = names / ROOT / "STUDY-99/denylist.txt"
    before = denylist.read_bytes()
    denylist.write_bytes(b"a line that cannot be read\n")
    # The study cannot be read: the reason is given when the review is opened.
    (waiting,) = ask(names, "studies")[1]["data"]["reviews"]
    assert not waiting["outdated"]
    denylist.write_bytes(before + b"Brivane ; VENDOR ; {VENDOR_0044}\n")
    (waiting,) = ask(names, "studies")[1]["data"]["reviews"]
    assert waiting["outdated"] and waiting["run"] == data["run"]
    status, answer, _ = ask(
        names, "neutralise", {"file": waiting["copy"], "study": waiting["study"]}
    )
    assert status == ExitStatus.OK, answer
    assert answer["data"]["run"] != data["run"] and answer["data"]["document"] == "letter.md"
    reviews = ask(names, "studies")[1]["data"]["reviews"]
    assert [r["outdated"] for r in reviews] == [False, True]  # the old one can be deleted


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-49")
def test_a_review_is_not_opened_again_after_a_change_of_the_lists(names: Path) -> None:
    data = start(names)
    denylist = names / ROOT / "STUDY-99/denylist.txt"
    denylist.write_bytes(denylist.read_bytes() + b"Brivane ; VENDOR ; {VENDOR_0044}\n")
    status, answer, _ = ask(names, "review", {"run": data["run"]}, language="fr_FR.UTF-8")
    assert status == ExitStatus.REFUSED and answer["message"] in FRENCH.values()


@pytest.mark.req("FR-87")
@pytest.mark.parametrize("language", ["en_GB.UTF-8", "fr_FR.UTF-8"])
def test_a_document_already_neutralised_is_refused(names: Path, language: str) -> None:
    (names / DOCUMENT).write_text("Signed by {PERSON_0001}.", encoding="utf-8")
    request = {"file": str(names / DOCUMENT), "study": "STUDY-99"}
    status, answer, _ = ask(names, "neutralise", request, language=language)
    known = FRENCH.values() if language.startswith("fr") else FRENCH.keys()
    assert status == ExitStatus.REFUSED and answer["message"] in known


def set_names(home: Path, monkeypatch: pytest.MonkeyPatch, text: str, *found: str) -> None:  # noqa: F811
    (home / DOCUMENT).write_text(text, encoding="utf-8")
    monkeypatch.setattr("tests.integration.test_window_review.NAMES", found)


@pytest.mark.req("FR-14")
@pytest.mark.req("FR-88")
@pytest.mark.req("FR-20")
def test_two_people_keep_two_codes_in_the_next_document(
    names: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    denylist = names / ROOT / "STUDY-99" / "denylist.txt"
    with denylist.open("a", encoding="utf-8") as lines:
        lines.write("Jean Petitjean ; INVESTIGATOR ; {INVESTIGATOR_90}\n")
    text = "Jean Petitjean came. Then Dr Petitjean left. Later Anne Petitjean called.\n"
    set_names(names, monkeypatch, text, "Dr Petitjean", "Anne Petitjean")
    data = start(names)
    choices = {str(i["id"]): "accept" for i in data["items"] if not i["locked"]}
    _, answer, _ = ask(names, "apply", {"run": data["run"], "decisions": choices})
    result = answer["data"]
    assert [(t["forms"], t["ticked"]) for t in result["terms"]] == [
        (["Anne Petitjean"], True),
        (["Dr Petitjean"], False),
    ]
    ticked = [
        {"category": t["category"], "forms": t["forms"], "known": t["known"]}
        for t in result["terms"]
        if t["ticked"]
    ]
    request = {"name": "STUDY-99", "version": result["version"], "terms": ticked}
    assert ask(names, "complete", request)[0] == ExitStatus.OK
    again = start(names)
    short, anne = item(again, "Dr Petitjean"), item(again, "Anne Petitjean")
    assert short["to_decide"] and anne["locked"] and short["code"] != anne["code"]


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-40")
def test_a_value_inside_a_longer_one_is_shown_and_follows_its_own_decision(
    names: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Partial(Names):
        """Finds the long name in one line, and only its end in the next."""

        def detect(self, text: str) -> list[Detection]:
            long, short = text.find("Laurent Ferrand"), text.rfind("Ferrand Valcourt")
            if not 0 <= long < short:
                return []
            return [
                Detection(long, long + 24, "PERSON", "presidio:PERSON"),
                Detection(short, short + 16, "PERSON", "presidio:PERSON"),
            ]

    monkeypatch.setattr(cli, "_presidio", Partial)
    text = "Seen by Laurent Ferrand Valcourt.\n\nThen Laurent Ferrand Valcourt left.\n"
    (names / DOCUMENT).write_text(text, encoding="utf-8")
    data = start(names)
    long, short = item(data, "Laurent Ferrand Valcourt"), item(data, "Ferrand Valcourt")
    assert short["to_decide"]
    assert [m["code"] for m in data["marks"]] == [long["code"]] * 2
    (inside,) = data["inside"]
    assert inside["code"] == short["code"]
    assert shown(data, inside["start"], inside["length"]) == "Ferrand Valcourt"
    choices = {str(long["id"]): "reject", str(short["id"]): "accept"}
    ask(names, "apply", {"run": data["run"], "decisions": choices})
    (exported,) = outputs(names)
    assert "Laurent {PERSON_" in exported.read_text(encoding="utf-8")


@pytest.mark.req("FR-87")
@pytest.mark.req("SR-06")
@pytest.mark.parametrize("change", ["lists", "copy"])
def test_nobody_confirms_a_review_that_would_be_refused(names: Path, change: str) -> None:
    data = start(names)
    if change == "lists":
        allowlist = names / ROOT / "STUDY-99" / "allowlist.txt"
        allowlist.write_text(allowlist.read_text("utf-8") + "Foley\n", "utf-8")
    else:
        copy = run_folder(names) / "review copy.xlsx"
        copy.write_bytes(b"")
        os.utime(copy, (4e9, 4e9))
    host = FakeHost()
    request = {"run": data["run"], "decisions": decisions(data, foley="reject", theo="accept")}
    status, answer, _ = ask(names, "apply", request, host=host)
    assert status == ExitStatus.REFUSED and answer["message"] in FRENCH
    assert host.reasons == [] and outputs(names) == []


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-24")
@pytest.mark.req("SR-07")
def test_a_purged_run_is_not_a_review_any_more(names: Path) -> None:
    data = start(names)
    assert ask(names, "discard", {"run": data["run"]})[0] == ExitStatus.OK
    status, answer, _ = ask(names, "review", {"run": data["run"]})
    assert status == ExitStatus.REFUSED and "purged" in answer["message"]


@pytest.mark.req("FR-87")
def test_a_run_that_cannot_be_read_does_not_hide_the_others(names: Path) -> None:
    data = start(names)
    folder = run_folder(names)
    runs = folder.parent
    (runs / "not-a-run").mkdir()
    (runs / "not-a-run" / "state.json").write_text("{}", encoding="utf-8")
    broken = runs / "2026-12-30_R0098"
    broken.mkdir()
    (broken / "state.json").write_text("{", encoding="utf-8")
    (folder / "source" / "other.md").write_text("x", encoding="utf-8")
    assert ask(names, "studies")[1]["data"]["reviews"] == []  # two sources: not a review
    (folder / "source" / "other.md").unlink()
    (waiting,) = ask(names, "studies")[1]["data"]["reviews"]
    assert waiting["run"] == data["run"]


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-88")
@pytest.mark.req("FR-40")
def test_the_family_of_a_value_can_be_changed(names: Path) -> None:
    data = start(names)
    request = {
        "run": data["run"],
        "decisions": decisions(data, foley="reject", theo="reject"),
        "additions": [{"term": "Foley", "category": "PRODUCT"}],
    }
    assert ask(names, "decide", request)[0] == ExitStatus.OK
    again = ask(names, "review", {"run": data["run"]})[1]["data"]
    assert item(again, "Foley")["moved"] and not item(again, "Théo Lambrecht")["moved"]
    host = FakeHost()
    status, answer, _ = ask(names, "apply", request, host=host)
    assert status == ExitStatus.OK, answer
    assert "1 kept in clear text" in host.reasons[0]  # the value moved is replaced
    (exported,) = outputs(names)
    text = exported.read_text(encoding="utf-8")
    assert re.search(r"A \{PRODUCT_\d+\} catheter", text) and "Théo Lambrecht" in text
    result = answer["data"]
    assert [(t["category"], t["forms"]) for t in result["terms"]] == [("PRODUCT", ["Foley"])]
    assert [kept["term"] for kept in result["kept"]] == ["Théo Lambrecht"]
