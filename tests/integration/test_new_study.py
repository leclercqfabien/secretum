# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``new-study``, in a terminal and from the list of Neutralise (FR-79, FR-80)."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from secretum.config import ConfigError, DataRootLayout, load_study_config
from secretum.exitcodes import ExitStatus
from secretum.runlog import read_entries
from tests.integration.test_neutralise_command import Terminal, home, run  # noqa: F401
from tests.integration.test_quick_actions import NARRATIVE, FakeDialogs, _finder
from tests.unit.test_cli import FakeHost

ROOT = "IA/Secretum"
SEEDS = ["Velmorance Pharma | Velmorance", "tirvoplatide", "", "", "Jean-Baptiste Petit"]


class Answers(FakeDialogs):
    """A person who chooses New study, then answers each question."""

    def __init__(self, answers: Sequence[str], *, confirm: bool = True) -> None:
        super().__init__(confirm=confirm, choice="New study\u2026")
        self.answers = iter(answers)

    def ask(self, title: str, question: str) -> str | None:
        self.shown.append(question)
        return next(self.answers, None)


@pytest.mark.req("FR-79")
@pytest.mark.req("SR-06")
@pytest.mark.req("SR-07")
def test_new_study_in_a_terminal(home: Path) -> None:  # noqa: F811
    typed = Terminal("\n".join(["STUDY-77", "77-NN-NNN", *SEEDS]) + "\n")
    host = FakeHost()
    status, summary, err = run(["new-study"], home, typed, host)
    assert status == ExitStatus.OK, err
    assert "3 term(s)" in str(summary["message"]) and "STUDY-77" not in str(summary)
    assert host.reasons == ["Secretum: create a study"]
    assert "Study folder: STUDY-77" in err and "Velmorance Pharma." not in err
    assert (home / ROOT / "STUDY-77/study.toml").is_file()
    entry = read_entries(home / ROOT / "logs")[-1]
    assert entry.message == "success"
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    assert "new-study" in log and "STUDY-77" not in log and "Velmorance" not in log


@pytest.mark.req("SR-07")
@pytest.mark.req("SR-06")
def test_only_a_person_creates_a_study(home: Path) -> None:  # noqa: F811
    status, _, _ = run(["new-study", "--study", "STUDY-77"], home)
    assert status == ExitStatus.NOT_CONFIRMED
    typed = Terminal("\n" * 6)
    refused = FakeHost(authenticated=False)
    status, _, _ = run(["new-study", "--study", "STUDY-77"], home, typed, refused)
    assert status == ExitStatus.NOT_CONFIRMED
    dialogs = Answers(["", *SEEDS], confirm=False)
    status, _ = _finder(["new-study", "--study", "STUDY-77"], home, dialogs)
    assert status == ExitStatus.NOT_CONFIRMED
    assert not (home / ROOT / "STUDY-77").exists()


@pytest.mark.req("FR-79")
def test_new_study_from_the_finder_shows_the_denylist(home: Path) -> None:  # noqa: F811
    dialogs = Answers(["STUDY-77", "", *SEEDS])
    status, summary = _finder(["new-study"], home, dialogs)
    assert status == ExitStatus.OK, summary
    assert dialogs.revealed == [home / ROOT / "STUDY-77/denylist.txt"]
    assert "Next: read and complete" in dialogs.reports[0][0]


@pytest.mark.req("FR-79")
@pytest.mark.req("FR-80")
def test_neutralise_goes_on_with_the_new_study(home: Path) -> None:  # noqa: F811
    dialogs, host = Answers(["STUDY-77", "", *SEEDS]), FakeHost()
    status, summary = _finder(["neutralise", str(home / NARRATIVE)], home, dialogs, host)
    assert status == ExitStatus.OK, summary
    assert host.reasons == ["Secretum: create a study"]
    (run_dir,) = (home / ROOT / "STUDY-77/runs").glob("*_R*")
    assert dialogs.revealed == [run_dir / "review.xlsx"]
    assert "participant numbers are not detected" in dialogs.reports[0][0]
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    assert "new-study" in log.splitlines()[-2] and "neutralise" in log.splitlines()[-1]


@pytest.mark.req("FR-87")
@pytest.mark.req("FR-81")
def test_a_document_goes_on_in_the_window(home: Path) -> None:  # noqa: F811
    dialogs = Answers([])
    dialogs.has_window = True
    status, _ = _finder(["neutralise", str(home / NARRATIVE)], home, dialogs)
    assert status == ExitStatus.OK
    assert dialogs.opened == [home / NARRATIVE]
    assert dialogs.shown == [] and dialogs.reports == []  # the window is the answer
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    assert "not processed yet" in log.splitlines()[-1]
    # A document that Secretum does not read is refused at once, with what to do.
    dialogs.opened.clear()
    status, _ = _finder(["neutralise", str(home / "notes.pages")], home, dialogs)
    assert status == ExitStatus.REFUSED and dialogs.opened == []
    assert "choose File > Export To" in dialogs.reports[0][0]


@pytest.mark.req("FR-79")
def test_an_empty_denylist_stops_before_the_document(home: Path) -> None:  # noqa: F811
    dialogs = Answers(["STUDY-77", "77-NN-NNN", "", "", "", "", ""])
    status, _ = _finder(["neutralise", str(home / NARRATIVE)], home, dialogs)
    assert status == ExitStatus.OK
    assert dialogs.revealed == [home / ROOT / "STUDY-77/denylist.txt"]
    assert not (home / ROOT / "STUDY-77/runs").exists()
    log = (home / ROOT / "logs/secretum.log").read_text(encoding="utf-8")
    assert "study created, document not processed" in log.splitlines()[-1]


@pytest.mark.req("FR-79")
def test_terms_of_the_common_denylist_are_enough_to_go_on(home: Path) -> None:  # noqa: F811
    common = home / ROOT / "common"
    common.mkdir(mode=0o700, exist_ok=True)
    (common / "denylist.txt").write_text("Velmorance ; SPONSOR ; {SPONSOR}\n", encoding="utf-8")
    dialogs = Answers(["STUDY-77", "77-NN-NNN", "Velmorance", "", "", "", ""])
    status, summary = _finder(["neutralise", str(home / NARRATIVE)], home, dialogs)
    assert status == ExitStatus.OK, summary
    assert (home / ROOT / "STUDY-77/runs").exists()


@pytest.mark.req("FR-80")
def test_folders_left_out_of_the_list_are_announced(home: Path) -> None:  # noqa: F811
    (home / ROOT / "Study 78").mkdir()
    prompts: list[str] = []

    class Reading(FakeDialogs):
        def choose(self, title: str, prompt: str, items: Sequence[str]) -> str | None:
            prompts.append(prompt)
            return super().choose(title, prompt, items)

    dialogs = Reading()
    _finder(["check", str(home / NARRATIVE)], home, dialogs)
    assert "1 folder(s) of the data folder not listed: no denylist.txt" in prompts[0]
    assert dialogs.choices == [["STUDY-99"]]  # a study is created only from Neutralise
    (home / ROOT / "STUDY-99").rename(home / ROOT / "STUDY 99")
    status, summary = _finder(["check", str(home / NARRATIVE)], home, dialogs)
    assert status == ExitStatus.REFUSED
    assert "2 folder(s) of the data folder not listed" in str(summary["message"])


@pytest.mark.req("SR-02")
def test_a_study_folder_made_in_the_finder_is_restricted(home: Path) -> None:  # noqa: F811
    folder = home / ROOT / "STUDY-99"
    folder.chmod(0o755)
    status, _, err = run(["neutralise", "--study", "STUDY-99", str(home / NARRATIVE)], home)
    assert status == ExitStatus.OK, err
    assert folder.stat().st_mode & 0o777 == 0o700


@pytest.mark.req("FR-80")
@pytest.mark.req("FR-67")
def test_a_refused_study_configuration_is_explained(home: Path) -> None:  # noqa: F811
    layout = DataRootLayout(home / ROOT)
    path = layout.study_config("STUDY-99")
    path.write_text("participant_pattern = \u201c202-NN-NNN\u201d\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="straight quotes"):
        load_study_config(layout, "STUDY-99")
    path.write_text('participant_pattern = "patients"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="N for each digit"):
        load_study_config(layout, "STUDY-99")
