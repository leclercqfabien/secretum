# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Documents restored and checked in the window: ``secretum window`` (FR-90).

The terms are fictitious; the language model is replaced by a fixed list of names.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from secretum.exitcodes import ExitStatus
from secretum.runlog import read_entries
from secretum.window import FRENCH
from tests.integration.test_neutralise_command import home, outputs, run_folder  # noqa: F401
from tests.integration.test_window import ask
from tests.integration.test_window_review import (
    DOCUMENT,
    ROOT,
    TEXT,
    decisions,
    names,  # noqa: F401
    start,
)
from tests.unit.test_cli import FakeHost


@pytest.fixture
def exported(names: Path) -> tuple[Path, str, Path]:  # noqa: F811
    """A home, a run whose document is exported, and the exported file."""
    data = start(names)
    choices = decisions(data, foley="reject", theo="accept")
    assert ask(names, "apply", {"run": data["run"], "decisions": choices})[0] == ExitStatus.OK
    (file,) = outputs(names)
    return names, data["run"], file


def _log(home: Path) -> str:  # noqa: F811
    entries = list(read_entries(home / ROOT / "logs"))
    return json.dumps(entries, ensure_ascii=False, default=str)


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-23")
@pytest.mark.req("SR-06")
@pytest.mark.req("SR-13")
def test_a_returned_document_is_restored(exported: tuple[Path, str, Path]) -> None:
    home, run, file = exported  # noqa: F811
    returned = home / f"Downloads/summary.{run}.md"
    returned.parent.mkdir(exist_ok=True)
    returned.write_bytes(file.read_bytes())
    _, answer, _ = ask(home, "document", {"file": str(returned)})
    origin = answer["data"]
    assert origin["run"] == run and not origin["checked_as_run"]
    assert origin["runs"] == [{"run": run, "study": "STUDY-99"}]

    request = {"file": str(returned), "run": run}
    refused = FakeHost(authenticated=False)
    assert ask(home, "restore", request, host=refused)[0] == ExitStatus.NOT_CONFIRMED
    host = FakeHost()
    status, answer, err = ask(home, "restore", request, host=host)
    assert status == ExitStatus.OK, (answer, err)
    (reason,) = host.reasons
    assert run in reason and "STUDY-99" in reason and "summary" not in reason
    data = answer["data"]
    assert Path(data["shown"]).read_text(encoding="utf-8") == TEXT
    assert Path(data["shown"]).parent.name == "restored" and Path(data["report"]).is_file()
    assert data["restored"] >= 4 and data["anomalies"] == []
    assert "Lambrecht" not in json.dumps(answer, ensure_ascii=False) + _log(home) + err

    # The same document is not restored twice, and nobody confirms for nothing.
    host = FakeHost()
    status, answer, _ = ask(home, "restore", request, host=host)
    assert status == ExitStatus.REFUSED and answer["message"] in FRENCH and host.reasons == []


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-23")
def test_a_changed_code_is_shown(exported: tuple[Path, str, Path]) -> None:
    home, run, file = exported  # noqa: F811
    returned = home / "returned.md"  # its name does not say the run
    text = file.read_text(encoding="utf-8").replace("{DATE_0001}", "{Date_0001}")
    returned.write_text(text + "\n{SITE_77}\n", encoding="utf-8")
    assert ask(home, "document", {"file": str(returned)})[1]["data"]["run"] == ""
    status, answer, _ = ask(home, "restore", {"file": str(returned), "run": run})
    assert status == ExitStatus.FINDINGS
    found = {(a["kind"], a["code"], a["found"]) for a in answer["data"]["anomalies"]}
    assert ("altered", "{DATE_0001}", "{Date_0001}") in found
    assert ("unknown", "", "{SITE_77}") in found
    assert "file restored, some codes to look at" in _log(home)


@pytest.mark.req("FR-90")
@pytest.mark.req("SR-06")
def test_what_cannot_be_restored_is_refused_before_touch_id(
    names: Path,  # noqa: F811
) -> None:
    run = start(names)["run"]
    returned = names / f"back.{run}.md"
    returned.write_text("x", encoding="utf-8")
    requests: list[tuple[dict[str, Any], int]] = [
        ({"file": str(returned), "run": run}, ExitStatus.REFUSED),  # review not applied
        ({"file": str(returned), "run": "2026-01-01_R0099"}, ExitStatus.REFUSED),
        ({"file": str(names / "back.pages"), "run": run}, ExitStatus.REFUSED),
    ]
    host = FakeHost()
    for request, expected in requests:
        assert ask(names, "restore", request, host=host)[0] == expected
    assert host.reasons == []
    origin = ask(names, "document", {"file": str(returned)})[1]["data"]
    assert origin == {"run": "", "checked_as_run": False, "runs": []}


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-45")
@pytest.mark.req("SR-04")
def test_a_document_is_checked_with_a_study(names: Path) -> None:  # noqa: F811
    host = FakeHost()
    request = {"file": str(names / DOCUMENT), "study": "STUDY-99"}
    status, answer, err = ask(names, "check", request, host=host)
    assert status == ExitStatus.FINDINGS, err
    data = answer["data"]
    assert not data["passed"] and data["run"] == "" and data["study"] == "STUDY-99"
    assert {"PERSON", "STUDY"} & {finding["category"] for finding in data["findings"]}
    text = json.dumps(answer, ensure_ascii=False)
    assert "Lambrecht" not in text and "VLM" not in text
    assert host.reasons == [] and not (names / ROOT / "STUDY-99/runs").exists()
    clean = names / "clean.txt"
    clean.write_text("Nothing to see.\n", encoding="utf-8")
    status, answer, _ = ask(names, "check", {"file": str(clean), "study": "STUDY-99"})
    assert status == ExitStatus.OK and answer["data"]["passed"]


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-45")
def test_an_exported_file_is_checked_as_the_file_of_its_run(
    exported: tuple[Path, str, Path],
) -> None:
    home, run, file = exported  # noqa: F811
    assert ask(home, "document", {"file": str(file)})[1]["data"]["checked_as_run"]
    status, answer, _ = ask(home, "check", {"file": str(file), "study": ""})
    assert status == ExitStatus.OK, answer
    data = answer["data"]
    # "Foley" was kept in clear text by a person: it is only shown for information.
    assert data["run"] == run and data["passed"] and data["findings"] == []
    assert "PERSON" in {finding["category"] for finding in data["to_look_at"]}


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-61")
@pytest.mark.parametrize("name", ["a.pdf", "a.pages"])
def test_an_unsupported_document_is_refused(names: Path, name: str) -> None:  # noqa: F811
    (names / name).write_bytes(b"x")
    for action in ("document", "check"):
        request = {"file": str(names / name), "study": "STUDY-99"}
        status, answer, _ = ask(names, action, request, language="fr_FR.UTF-8")
        assert status == ExitStatus.REFUSED and answer["message"]


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-24")
def test_a_purged_run_is_not_offered(exported: tuple[Path, str, Path]) -> None:
    home, _, file = exported  # noqa: F811
    (run_folder(home) / "mapping.json").unlink()
    origin = ask(home, "document", {"file": str(file)})[1]["data"]
    assert origin["runs"] == [] and origin["run"] == ""


@pytest.mark.req("FR-90")
@pytest.mark.req("FR-45")
@pytest.mark.parametrize("state", ["purged", "review", "unreadable"])
def test_a_file_whose_run_cannot_check_it_is_checked_with_a_study(
    exported: tuple[Path, str, Path], state: str
) -> None:
    home, _, file = exported  # noqa: F811
    path = run_folder(home) / "state.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    path.write_text("{" if state == "unreadable" else json.dumps({**content, "stage": state}))
    assert not ask(home, "document", {"file": str(file)})[1]["data"]["checked_as_run"]
    _, answer, _ = ask(home, "check", {"file": str(file), "study": "STUDY-99"})
    assert answer["data"]["run"] == "" and "passed" in answer["data"]


@pytest.mark.req("FR-90")
def test_two_files_of_one_run_are_explained(exported: tuple[Path, str, Path]) -> None:
    home, run, file = exported  # noqa: F811
    (file.parent / f"copy.{run}.md").write_bytes(file.read_bytes())
    request = {"file": str(file), "study": ""}
    status, answer, _ = ask(home, "check", request, language="fr_FR.UTF-8")
    assert status == ExitStatus.REFUSED and "recommencez" in answer["message"]
