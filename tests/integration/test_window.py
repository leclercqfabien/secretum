# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``secretum window``: what the window of Secretum.app asks for (FR-84, FR-85).

The terms are fictitious. No language model here: see ``tests/unit/test_propose_document``.
"""

import io
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from secretum.cli import main
from secretum.config import DataRootLayout, load_study_config
from secretum.detect.lists import sha256_hex
from secretum.exitcodes import ExitStatus
from secretum.liststore import load_lists
from secretum.window import FRENCH
from tests.integration.test_neutralise_command import Terminal, home  # noqa: F401
from tests.unit.test_cli import FakeHost

FIXTURES = Path(__file__).parents[1] / "fixtures"
SYNOPSIS = FIXTURES / "calanque/source/protocol-synopsis-en.docx"
ROOT = "IA/Secretum"
SPONSOR = {"category": "SPONSOR", "forms": ["Orvance Pharma", "Orvance"]}
SITE = {"category": "SITE", "forms": ["Clinique du Lac"]}


def ask(
    home: Path,  # noqa: F811
    action: str,
    request: object = None,
    *,
    host: FakeHost | None = None,
    language: str = "en_GB.UTF-8",
    stdin: str | None = None,
    stdout: io.StringIO | None = None,
) -> tuple[int, dict[str, Any], str]:
    out, err = stdout or io.StringIO(), io.StringIO()
    status = main(
        ["window", action],
        environ={"LANG": language},
        home=home,
        host=host or FakeHost(),
        stdout=out,
        stderr=err,
        stdin=io.StringIO(json.dumps(request or {}) if stdin is None else stdin),
    )
    return status, json.loads(out.getvalue()), err.getvalue()


def layout(home: Path) -> DataRootLayout:  # noqa: F811
    return DataRootLayout(home / ROOT)


def create(home: Path, **request: object) -> tuple[int, dict[str, Any], str]:  # noqa: F811
    return ask(home, "create", {"name": "STUDY-77", "terms": [SPONSOR, SITE], **request})


@pytest.mark.req("FR-85")
@pytest.mark.req("SR-06")
@pytest.mark.req("SR-04")
def test_the_window_creates_a_study(home: Path) -> None:  # noqa: F811
    host = FakeHost()
    request = {
        "name": "STUDY-77",
        "participant_pattern": "77-NN-NNN",
        "sites_in_france": False,
        "terms": [SPONSOR, SITE],
    }
    status, answer, err = ask(home, "create", request, host=host)
    assert status == ExitStatus.OK, answer
    assert answer["data"] == {"name": "STUDY-77", "terms": 2}
    # The request of macOS says what is about to be written, whoever sent the request.
    assert host.reasons == ["Secretum: create the study STUDY-77, with 2 term(s) in its denylist"]
    entries = load_lists(layout(home), "STUDY-77").denylist.entries
    assert [(e.code, e.forms) for e in entries] == [
        ("{SPONSOR}", ("Orvance Pharma", "Orvance")),
        ("{SITE_01}", ("Clinique du Lac",)),
    ]
    settings = load_study_config(layout(home), "STUDY-77")
    assert (settings.participant_pattern, settings.sites_in_france) == ("77-NN-NNN", False)
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    assert "window-create" in log
    for text in (log, err):
        assert "STUDY-77" not in text and "Orvance" not in text


@pytest.mark.req("FR-85")
def test_only_the_name_is_required(home: Path) -> None:  # noqa: F811
    status, answer, _ = ask(home, "create", {"name": "STUDY-78"})
    assert status == ExitStatus.OK, answer
    study = ask(home, "study", {"name": "STUDY-78"})[1]["data"]
    assert study["terms"] == [] and study["participant_pattern"] == ""
    assert study["sites_in_france"] is True  # not asked: the lists are used (FR-82)


@pytest.mark.req("SR-06")
@pytest.mark.req("SR-07")
def test_nothing_is_written_without_the_person(home: Path) -> None:  # noqa: F811
    refused = FakeHost(authenticated=False)
    status, answer, _ = ask(home, "create", {"name": "STUDY-77", "terms": [SITE]}, host=refused)
    assert status == ExitStatus.NOT_CONFIRMED and "data" not in answer
    assert not (home / ROOT / "STUDY-77").exists()
    assert create(home)[0] == ExitStatus.OK
    study = ask(home, "study", {"name": "STUDY-77"})[1]["data"]
    before = (home / ROOT / "STUDY-77/denylist.txt").read_bytes()
    change = {
        "name": "STUDY-77",
        "version": study["version"],
        "terms": [{"category": "SITE", "forms": ["Centre Vauban"]}],
    }
    status, _, _ = ask(home, "complete", change, host=refused)
    assert status == ExitStatus.NOT_CONFIRMED
    assert (home / ROOT / "STUDY-77/denylist.txt").read_bytes() == before


@pytest.mark.req("FR-86")
def test_a_study_is_completed_and_its_codes_never_change(home: Path) -> None:  # noqa: F811
    create(home, participant_pattern="77-NN-NNN")
    study = ask(home, "study", {"name": "STUDY-77"})[1]["data"]
    host = FakeHost()
    change = {
        "name": "STUDY-77",
        "version": study["version"],
        "sites_in_france": False,
        "terms": [
            {"category": "SITE", "forms": ["Centre Vauban"]},
            {"category": "SPONSOR", "forms": ["Orvance Group"]},
            {
                "category": "SITE",
                "forms": ["Clinique du Lac", "Lac Clinic"],
                "known": "Clinique du Lac",
            },
        ],
    }
    status, answer, _ = ask(home, "complete", change, host=host, language="fr_FR.UTF-8")
    assert status == ExitStatus.OK, answer
    assert host.reasons == [
        "Secretum: compléter l'étude STUDY-77 : 3 terme(s) ajouté(s) ou complété(s)"
    ]
    entries = load_lists(layout(home), "STUDY-77").denylist.entries
    assert [(e.code, e.forms) for e in entries] == [
        ("{SPONSOR}", ("Orvance Pharma", "Orvance")),
        ("{SITE_01}", ("Clinique du Lac", "Lac Clinic")),
        ("{SITE_02}", ("Centre Vauban",)),
        ("{SPONSOR_0001}", ("Orvance Group",)),
    ]
    settings = load_study_config(layout(home), "STUDY-77")
    assert (settings.participant_pattern, settings.sites_in_france) == ("77-NN-NNN", False)
    changes = (home / ROOT / "STUDY-77/history/changes.tsv").read_text(encoding="utf-8")
    assert len(changes.splitlines()) >= 2
    # The list has changed: a window still open on the older one is refused, before Touch ID.
    late = FakeHost()
    status, answer, _ = ask(home, "complete", change, host=late, language="fr_FR.UTF-8")
    assert status == ExitStatus.REFUSED and "rouvrez-la" in answer["message"]
    assert late.reasons == []


@pytest.mark.req("FR-85")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    "request_",
    [
        {"name": "STUDY-99"},
        {"name": "with space"},
        {"participant_pattern": "none"},
        {"terms": [{"category": "SITE", "forms": ["Vauban; Lac"]}]},
        {"terms": [{"category": "SITE", "forms": ["# Vauban"]}]},
        {"terms": [{"category": "SITE", "forms": ["-"]}]},
        {"terms": [SITE, {"category": "SITE", "forms": ["Centre Vauban", "Clinique du Lac"]}]},
    ],
)
def test_a_refusal_comes_before_touch_id_and_quotes_no_term(
    request_: dict[str, object],
    home: Path,  # noqa: F811
) -> None:
    host = FakeHost()
    request = {"name": "STUDY-77", **request_}
    for language in ("en_GB.UTF-8", "fr_FR.UTF-8"):
        status, answer, err = ask(home, "create", request, host=host, language=language)
        assert status == ExitStatus.REFUSED, answer
        assert "Vauban" not in str(answer) + err and "Lac" not in str(answer) + err
        known = FRENCH.values() if language.startswith("fr") else FRENCH.keys()
        assert answer["message"] in known
    assert host.reasons == []
    assert not (home / ROOT / "STUDY-77").exists()


@pytest.mark.req("FR-85")
@pytest.mark.parametrize(
    ("action", "stdin"),
    [
        ("studies", "{"),
        ("studies", "[]"),
        ("studies", " " * (4 * 1024 * 1024 + 1)),
        ("create", '{"name": 1}'),
        ("create", '{"name": "S-1", "terms": 1}'),
        ("create", '{"name": "S-1", "terms": [1]}'),
        ("create", '{"name": "S-1", "terms": [{"category": "OTHER"}]}'),
        ("create", '{"name": "S-1", "terms": [{"category": "SITE", "forms": [1]}]}'),
        (
            "create",
            '{"name": "S-1", "terms": [{"category": "SITE", "forms": ["A1"], "known": "B"}]}',
        ),
        ("create", '{"name": "S-1", "sites_in_france": "yes"}'),
        ("propose", '{"files": "a.docx"}'),
    ],
)
def test_a_malformed_request_is_refused(action: str, stdin: str, home: Path) -> None:  # noqa: F811
    status, answer, _ = ask(home, action, stdin=stdin)
    assert status == ExitStatus.USAGE and "data" not in answer


@pytest.mark.req("SR-04")
def test_the_answer_never_goes_to_a_terminal(home: Path) -> None:  # noqa: F811
    status, answer, _ = ask(home, "study", {"name": "STUDY-99"}, stdout=Terminal())
    assert status == ExitStatus.USAGE and "data" not in answer


@pytest.mark.req("FR-86")
def test_my_studies(home: Path) -> None:  # noqa: F811
    create(home)
    broken = home / ROOT / "STUDY-98"
    broken.mkdir(mode=0o700)
    (broken / "denylist.txt").write_text("one field only\n", encoding="utf-8")
    status, answer, _ = ask(home, "studies", language="fr_FR.UTF-8")
    assert status == ExitStatus.OK, answer
    studies = {item["name"]: item for item in answer["data"]["studies"]}
    assert studies["STUDY-77"]["families"] == {"SPONSOR": 1, "SITE": 1}
    assert studies["STUDY-98"]["readable"] is False and studies["STUDY-99"]["readable"]
    assert answer["data"]["notice"].startswith("Secretum aide")
    status, answer, _ = ask(home, "study", {"name": "STUDY-76"})
    assert status == ExitStatus.REFUSED


@pytest.mark.req("FR-84")
@pytest.mark.req("SR-04")
def test_terms_are_proposed_and_nothing_is_written(home: Path) -> None:  # noqa: F811
    source = home / "IA/Confidentiel/protocol-synopsis.docx"
    shutil.copy(SYNOPSIS, source)
    ask(home, "studies")  # the folders common to every study are made at the first command
    before = {p for p in (home / ROOT).rglob("*") if "logs" not in p.parts}
    status, answer, err = ask(home, "propose", {"files": [str(source)]})
    assert status == ExitStatus.OK, answer
    data = answer["data"]
    assert data["participant_pattern"] and data["languages"] == ["en"]
    families = {term["category"] for term in data["terms"]}
    assert {"SPONSOR", "CRO", "PRODUCT", "SITE", "INVESTIGATOR"} <= families
    assert {p for p in (home / ROOT).rglob("*") if "logs" not in p.parts} == before
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    sponsor = next(t["term"] for t in data["terms"] if t["category"] == "SPONSOR")
    assert sponsor not in log + err and "synopsis" not in log + err
    # For a study that exists, the terms it already has say so.
    request = {"name": "STUDY-77", "terms": [{"category": "SPONSOR", "forms": [sponsor]}]}
    assert ask(home, "create", request)[0] == ExitStatus.OK
    answer = ask(home, "propose", {"files": [str(source)], "study": "STUDY-77"})[1]
    assert sponsor in {term["known"] for term in answer["data"]["terms"]}


@pytest.mark.req("FR-85")
def test_the_name_is_checked_before_the_documents_are_read(home: Path) -> None:  # noqa: F811
    status, answer, _ = ask(home, "propose", {"files": [], "new_name": "STUDY-77"})
    assert status == ExitStatus.OK and answer["data"]["terms"] == []  # no document yet
    status, answer, _ = ask(home, "propose", {"files": ["none.docx"], "new_name": "STUDY-99"})
    assert status == ExitStatus.REFUSED and "already exists" in answer["message"]
    status, answer, _ = ask(home, "propose", {"files": ["a.txt"] * 21})
    assert status == ExitStatus.REFUSED and "too many" in answer["message"]


@pytest.mark.req("FR-84")
def test_a_document_that_cannot_be_read_is_refused(home: Path) -> None:  # noqa: F811
    for name in ("missing.docx", "notes.pages"):
        status, answer, err = ask(home, "propose", {"files": [str(home / name)]})
        assert status == ExitStatus.REFUSED and name not in str(answer) + err


@pytest.mark.req("FR-84")
@pytest.mark.req("FR-85")
@pytest.mark.req("FR-86")
@pytest.mark.parametrize("new", [True, False])
def test_what_is_proposed_can_be_saved_with_a_common_list(new: bool, home: Path) -> None:  # noqa: F811
    ask(home, "studies")  # makes the folders common to every study
    common = home / ROOT / "common/denylist.txt"
    common.write_text("Velmorance Pharma ; SPONSOR ; {SPONSOR}\n", encoding="utf-8")
    document = home / "synopsis.txt"
    document.write_text(
        "Sponsor: Velmorance Pharma SAS\nVelmorance Pharma and Velmorance pay.\n"
        "Site: Clinique du Lac, Vauban\n",
        encoding="utf-8",
    )
    request: dict[str, object] = {"files": [str(document)]}
    if not new:
        create(home, terms=[])
        request["study"] = "STUDY-77"
    status, answer, _ = ask(home, "propose", request)
    assert status == ExitStatus.OK, answer
    terms = [item for item in answer["data"]["terms"] if item["ticked"]]
    forms = [form for item in terms for form in item["forms"]]
    assert "Velmorance Pharma" not in forms and "Velmorance Pharma SAS" in forms
    if new:
        status, answer, _ = create(home, terms=terms)
    else:
        version = ask(home, "study", {"name": "STUDY-77"})[1]["data"]["version"]
        change = {"name": "STUDY-77", "version": version, "terms": terms}
        status, answer, _ = ask(home, "complete", change)
    assert status == ExitStatus.OK, answer
    entries = load_lists(layout(home), "STUDY-77").denylist.entries
    assert {"Velmorance Pharma SAS", "Clinique du Lac"} <= {f for e in entries for f in e.forms}


@pytest.mark.req("FR-86")
@pytest.mark.parametrize("settings", ['"participant_pattern" = "11-NN-NNN"\n', "[other]\na = 1\n"])
def test_settings_that_would_be_unreadable_are_refused_before_anything_is_written(
    settings: str,
    home: Path,  # noqa: F811
) -> None:
    create(home)
    folder = home / ROOT / "STUDY-77"
    version = sha256_hex((folder / "denylist.txt").read_bytes())
    (folder / "study.toml").write_text(settings, encoding="utf-8")
    before = (folder / "denylist.txt").read_bytes()
    host = FakeHost()
    change = {
        "name": "STUDY-77",
        "version": version,
        "participant_pattern": "77-NN-NNN",
        "terms": [{"category": "SITE", "forms": ["Centre Vauban"]}],
    }
    status, answer, _ = ask(home, "complete", change, host=host, language="fr_FR.UTF-8")
    assert status != ExitStatus.OK, answer
    assert host.reasons == []
    assert (folder / "denylist.txt").read_bytes() == before
    assert (folder / "study.toml").read_text(encoding="utf-8") == settings
