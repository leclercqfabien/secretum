# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Creation of a study: answers, codes and files (FR-79). Names are fictitious."""

import os
import stat
from collections.abc import Callable
from pathlib import Path

import pytest

from secretum import studies
from secretum.config import DataRootLayout, load_study_config
from secretum.environment import EnvironmentRefused, ensure_private_dir
from secretum.liststore import load_lists
from secretum.studies import (
    InvalidAnswer,
    StudyDraft,
    ask_study,
    check_new_name,
    create_study,
    find_studies,
    summary,
)

ANSWERS = [
    "STUDY-77",
    "77\u2013nn-NNN",
    "Orvance Pharma | Orvance",
    "ORV-12 ; orvatinib",
    "",
    "Clinique du Lac ; H\u00f4pital des Pins\nCentre Vauban",
    "Anne Tessier | Dr Tessier",
]


@pytest.fixture
def layout(tmp_path: Path) -> DataRootLayout:
    root = tmp_path / "root"
    for folder in (root, root / "common", root / "logs"):
        ensure_private_dir(folder, "test folder")
    return DataRootLayout(root)


def _answering(answers: list[str], asked: list[str] | None = None) -> Callable[[str], str]:
    remaining = iter(answers)

    def ask(question: str) -> str:
        if asked is not None:
            asked.append(question)
        return next(remaining)

    return ask


@pytest.mark.req("FR-79")
@pytest.mark.req("SR-02")
def test_a_study_is_created_ready_for_use(layout: DataRootLayout) -> None:
    asked: list[str] = []
    draft = ask_study(layout, _answering(ANSWERS, asked))
    assert len(asked) == 7 and asked[-1].startswith("New study (7 of 7)")
    assert create_study(layout, draft) == 7
    folder = layout.study("STUDY-77")
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for name in ("denylist.txt", "allowlist.txt", "study.toml"):
        assert stat.S_IMODE((folder / name).stat().st_mode) == 0o600
    lists = load_lists(layout, "STUDY-77")
    assert [(e.term, e.code, e.variants) for e in lists.denylist.entries] == [
        ("Orvance Pharma", "{SPONSOR}", ("Orvance",)),
        ("ORV-12", "{PRODUCT_0001}", ()),
        ("orvatinib", "{PRODUCT_0002}", ()),
        ("Clinique du Lac", "{SITE_01}", ()),
        ("H\u00f4pital des Pins", "{SITE_02}", ()),
        ("Centre Vauban", "{SITE_03}", ()),
        ("Anne Tessier", "{INVESTIGATOR_01}", ("Dr Tessier",)),
    ]
    assert lists.allowlist.terms == () and lists.warnings == ()
    assert load_study_config(layout, "STUDY-77").participant_pattern == "77-NN-NNN"
    # Created through Secretum: the first version is in the history (FR-11), once.
    changes = (folder / "history/changes.tsv").read_text(encoding="utf-8").splitlines()
    assert [line.split("\t")[2] for line in changes[1:]] == [
        "STUDY-77/denylist.txt",
        "STUDY-77/allowlist.txt",
    ]
    assert find_studies(layout) == (["STUDY-77"], 0)


@pytest.mark.req("FR-79")
@pytest.mark.req("SR-04")
def test_the_summary_gives_counts_and_no_term(layout: DataRootLayout) -> None:
    text = "\n".join(summary(ask_study(layout, _answering(ANSWERS))))
    assert "1 sponsor, 2 product, 0 study, 3 site, 1 investigator" in text
    assert "77-NN-NNN" in text and "Orvance" not in text and "Tessier" not in text
    assert "NOT detected" in "\n".join(summary(StudyDraft("S", None, ())))


@pytest.mark.req("FR-79")
@pytest.mark.parametrize("name", ["", "Study 77", "\u00c9tude", "common", "LOGS", "../x", ".x"])
def test_an_invalid_name_is_explained(layout: DataRootLayout, name: str) -> None:
    with pytest.raises(InvalidAnswer, match="1 to 64 letters without accent"):
        check_new_name(layout, name)


@pytest.mark.req("FR-79")
def test_an_existing_folder_is_never_changed(layout: DataRootLayout) -> None:
    existing = layout.root / "Study-77"
    existing.mkdir()
    (existing / "note.txt").write_text("kept", encoding="utf-8")
    with pytest.raises(InvalidAnswer, match="already exists"):
        check_new_name(layout, "STUDY-77")
    with pytest.raises(EnvironmentRefused, match="already exists"):
        create_study(layout, StudyDraft("STUDY-77", None, ()))
    with pytest.raises(EnvironmentRefused, match="already exists"):
        ask_study(layout, _answering([]), "STUDY-77")
    assert [entry.name for entry in existing.iterdir()] == ["note.txt"]


@pytest.mark.req("FR-79")
def test_an_answer_that_cannot_be_used_is_asked_again(layout: DataRootLayout) -> None:
    asked: list[str] = []
    answers = ["Study 77", "STUDY-77", "patients", "", "", "# x", "", "", "", ""]
    draft = ask_study(layout, _answering(answers, asked))
    assert draft == StudyDraft("STUDY-77", None, ())
    again = [question for question in asked if question.startswith("Not accepted: ")]
    assert len(again) == 3 and not any("patients" in question for question in again)
    with pytest.raises(EnvironmentRefused, match="no study was created"):
        ask_study(layout, _answering([""] * 3))


@pytest.mark.req("FR-79")
@pytest.mark.req("FR-16")
def test_the_first_denylist_agrees_with_the_common_one(layout: DataRootLayout) -> None:
    layout.denylist().write_text(
        "Orvance Pharma ; SPONSOR ; {SPONSOR}\nClinique du Lac ; SITE ; {SITE_01}\n",
        encoding="utf-8",
    )
    draft = StudyDraft(
        "STUDY-77",
        None,
        (
            ("SPONSOR", "orvance pharma", ()),  # already in the common denylist
            ("SPONSOR", "Lumbert SA", ("Lumbert", "lumbert")),
            ("SITE", "Centre Vauban", ()),
        ),
    )
    assert create_study(layout, draft) == 2
    entries = load_lists(layout, "STUDY-77").denylist.entries
    assert [(e.term, e.code, e.variants) for e in entries[2:]] == [
        ("Lumbert SA", "{SPONSOR_0001}", ("Lumbert",)),
        ("Centre Vauban", "{SITE_02}", ()),
    ]


@pytest.mark.req("FR-79")
@pytest.mark.req("FR-16")
def test_a_spelling_of_two_terms_is_refused_never_dropped(layout: DataRootLayout) -> None:
    """Restore would put back the wrong name."""
    layout.denylist().write_text("Lumbert SA ; SPONSOR ; {SPONSOR}\n", encoding="utf-8")
    asked: list[str] = []
    answers = ["STUDY-77", "", "Lumbert SA | Lumbert", "Orvance", "", "", ""]
    answers += ["Anne Petit | Dr Petit ; Luc Petit | Dr Petit", "Anne Petit ; Luc Petit"]
    draft = ask_study(layout, _answering(answers, asked))
    assert [term for _, term, _ in draft.terms] == ["Orvance", "Anne Petit", "Luc Petit"]
    refused = [question for question in asked if "a spelling is given for two terms" in question]
    assert len(refused) == 2 and not any("Lumbert" in question for question in refused)


@pytest.mark.req("FR-79")
@pytest.mark.parametrize(
    ("number", "answer"),
    [
        (6, "Jean Petit | Dr Petit ; Dr Petit"),
        (6, "Dr Petit ; Dr Petit"),
        (3, "Orvance"),  # the sponsor given as the product too
    ],
)
def test_a_spelling_given_again_is_refused(
    layout: DataRootLayout, number: int, answer: str
) -> None:
    """Independent review of PR 3: the second term was merged without a word."""
    answers = ["STUDY-77", "", "Orvance Pharma | Orvance", "", "", "", ""]
    answers[number:number] = [answer]
    asked: list[str] = []
    draft = ask_study(layout, _answering(answers, asked))
    assert "a spelling is given for two terms" in asked[number + 1]
    assert [term for _, term, _ in draft.terms] == ["Orvance Pharma"]
    two = StudyDraft("STUDY-77", None, (("SITE", "Centre A", ()), ("SITE", "centre a", ())))
    with pytest.raises(EnvironmentRefused, match="one spelling for two terms"):
        create_study(layout, two)


@pytest.mark.req("FR-79")
@pytest.mark.req("FR-67")
@pytest.mark.parametrize(
    "answer", ["N/A", "NA", "n/a", "NON", "Aucun", "n\u00e9ant", "INCONNU", "UNKNOWN", "N", "202-N"]
)
def test_an_answer_without_a_format_is_never_a_format(layout: DataRootLayout, answer: str) -> None:
    asked: list[str] = []
    draft = ask_study(layout, _answering(["STUDY-77", answer, *[""] * 6], asked))
    assert draft.participant_pattern is None and asked[2].startswith("Not accepted: ")


@pytest.mark.req("FR-79")
@pytest.mark.parametrize(
    "answer", ["N/A", "aucun", "Aucun.", "n.a.", "None", "Orvance | n/a", "-", ".", "a ; -"]
)
def test_an_answer_without_a_term_is_never_a_term(layout: DataRootLayout, answer: str) -> None:
    asked: list[str] = []
    draft = ask_study(layout, _answering(["STUDY-77", "", answer, *[""] * 5], asked))
    assert draft.terms == () and asked[3].startswith("Not accepted: ")


@pytest.mark.req("FR-79")
def test_the_summary_counts_what_is_written(layout: DataRootLayout) -> None:
    layout.denylist().write_text("Orvance ; SPONSOR ; {SPONSOR}\n", encoding="utf-8")
    answers = ["STUDY-77", "", "Orvance ; Lumbert SA", "", "", "", ""]
    draft = ask_study(layout, _answering(answers))
    text = "\n".join(summary(draft))
    assert "1 sponsor," in text and "common denylist, not written again: 1 term(s)" in text
    assert create_study(layout, draft) == 1


@pytest.mark.req("FR-79")
def test_the_folder_left_by_a_crash_is_removed(layout: DataRootLayout) -> None:
    old, recent = layout.root / ".new-study-old", layout.root / ".new-study-recent"
    for folder in (old, recent):
        folder.mkdir()
        (folder / "denylist.txt").touch()
    os.utime(old, (0, 0))
    create_study(layout, StudyDraft("STUDY-77", None, ()))
    assert not old.exists() and recent.exists()


@pytest.mark.req("FR-79")
def test_an_old_folder_that_cannot_be_removed_does_not_stop_the_creation(
    layout: DataRootLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = layout.root / ".new-study-old"
    old.mkdir()
    os.utime(old, (0, 0))

    def failing(*args: object, **kwargs: object) -> None:
        raise OSError("busy")

    monkeypatch.setattr(studies.shutil, "rmtree", failing)
    assert create_study(layout, StudyDraft("STUDY-77", None, ())) == 0


@pytest.mark.req("FR-79")
def test_too_many_sites_are_refused(layout: DataRootLayout) -> None:
    terms = tuple(("SITE", f"Centre {number}", ()) for number in range(100))
    with pytest.raises(EnvironmentRefused, match="too many terms"):
        create_study(layout, StudyDraft("STUDY-77", None, terms))
    assert find_studies(layout) == ([], 0)


@pytest.mark.req("FR-79")
def test_nothing_is_left_when_the_study_cannot_be_written(
    layout: DataRootLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(studies, "atomic_write_bytes", failing)
    with pytest.raises(EnvironmentRefused, match="cannot be created"):
        create_study(layout, StudyDraft("STUDY-77", None, ()))
    assert sorted(os.listdir(layout.root)) == ["common", "logs"]


@pytest.mark.req("FR-79")
def test_errors_of_the_disk_are_refusals(
    layout: DataRootLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft = StudyDraft("STUDY-77", None, ())
    layout.denylist().mkdir()  # cannot be read as a file
    with pytest.raises(EnvironmentRefused, match="common denylist cannot be read"):
        create_study(layout, draft)
    layout.denylist().rmdir()

    def failing(*args: object, **kwargs: object) -> str:
        raise OSError("disk full")

    monkeypatch.setattr(studies.tempfile, "mkdtemp", failing)
    with pytest.raises(EnvironmentRefused, match="cannot be created"):
        create_study(layout, draft)


@pytest.mark.req("FR-79")
def test_a_folder_created_meanwhile_is_not_replaced(
    layout: DataRootLayout, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(studies, "check_new_name", lambda layout, name: name)
    layout.study("STUDY-77").mkdir()
    with pytest.raises(EnvironmentRefused, match="cannot be created"):
        create_study(layout, StudyDraft("STUDY-77", None, ()))
    assert sorted(os.listdir(layout.root)) == ["STUDY-77", "common", "logs"]


@pytest.mark.req("FR-80")
def test_folders_that_are_not_studies_are_counted(layout: DataRootLayout) -> None:
    create_study(layout, StudyDraft("STUDY-77", None, ()))
    (layout.root / "Study 78").mkdir()
    (layout.root / "Study 78" / "denylist.txt").touch()
    (layout.root / "STUDY-79").mkdir()
    (layout.root / ".DS_Store").touch()
    (layout.root / "note.txt").touch()
    assert find_studies(layout) == (["STUDY-77"], 2)
