# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The neutralise and check commands end to end (FR-41, FR-45, FR-47, SR-11)."""

import io
import json
import shutil
from pathlib import Path

import pytest

from secretum import cli, runner
from secretum.check import CheckResult, Finding
from secretum.cli import main
from secretum.exitcodes import ExitStatus
from tests.support.study99 import FIXTURE_ROOT
from tests.unit.test_cli import FakeHost

SOURCE = FIXTURE_ROOT / "source"
LISTS = FIXTURE_ROOT / "lists"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A data root with the STUDY-99 lists, and NER switched off for speed."""
    study = tmp_path / "IA/Secretum/STUDY-99"
    study.mkdir(parents=True)
    for folder in (tmp_path / "IA/Secretum", study):
        folder.chmod(0o700)
    for name in ("denylist.txt", "allowlist.txt"):
        shutil.copy(LISTS / name, study / name)
    (study / "study.toml").write_text('participant_pattern = "202-NN-NNN"\n')
    sources = tmp_path / "IA/Confidentiel"
    sources.mkdir(parents=True)
    for name in ("ae-narrative.txt", "site-list.xlsx", "word-fragmentation-traps.docx"):
        shutil.copy(SOURCE / name, sources / name)
    monkeypatch.setattr(cli, "_presidio", lambda: None)
    return tmp_path


class Terminal(io.StringIO):
    """Standard input of an interactive terminal, with what the user types."""

    def isatty(self) -> bool:
        return True


def run(
    argv: list[str], home: Path, stdin: io.StringIO | None = None, host: FakeHost | None = None
) -> tuple[int, dict[str, object], str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        [*argv, "--json"],
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=FakeHost() if host is None else host,
        stdout=out,
        stderr=err,
        stdin=io.StringIO() if stdin is None else stdin,
    )
    return status, json.loads(out.getvalue()), err.getvalue()


def prepare(source: Path, home: Path) -> str:
    """Step 1: the run ID of a new run with its review file."""
    status, summary, err = run(["neutralise", "--study", "STUDY-99", str(source)], home)
    assert status == ExitStatus.OK, err
    run_id = run_folder(home).name
    assert run_id in str(summary["message"])
    return run_id


def apply(run_id: str, home: Path) -> tuple[int, dict[str, object], str]:
    """Step 2, confirmed by the user in a terminal."""
    return run(["neutralise", "--run", run_id], home, Terminal(run_id + "\n"))


def neutralise(source: Path, home: Path) -> tuple[int, dict[str, object], str]:
    """Both steps, every proposal accepted."""
    return apply(prepare(source, home), home)


def outputs(home: Path) -> list[Path]:
    folder = home / "IA/Sorties-IA"
    return sorted(folder.iterdir()) if folder.exists() else []


def run_folder(home: Path) -> Path:
    (folder,) = (home / "IA/Secretum/STUDY-99/runs").iterdir()
    return folder


@pytest.mark.req("FR-47")
@pytest.mark.req("FR-41")
@pytest.mark.parametrize(
    "name", ["ae-narrative.txt", "site-list.xlsx", "word-fragmentation-traps.docx"]
)
def test_neutralise_checks_then_exports(name: str, home: Path) -> None:
    source = home / "IA/Confidentiel" / name
    run_id = prepare(source, home)
    folder = run_folder(home)
    # Step 1 replaces nothing: a copy of the source and the review file only.
    assert outputs(home) == []
    assert sorted(p.name for p in folder.iterdir()) == [
        "review.xlsx",
        "run.json",
        "source",
        "state.json",
    ]
    status, summary, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    (exported,) = outputs(home)
    assert exported.name.endswith(f".{folder.name}{Path(name).suffix}")
    assert exported.stat().st_mode & 0o777 == 0o600
    # FR-47: the transformed file and the copy of the source leave the run folder.
    assert sorted(p.name for p in folder.iterdir()) == [
        "mapping.json",
        "report.md",
        "review.xlsx",
        "run.json",
        "state.json",
    ]
    assert "Velmorance" not in str(summary) + err
    # U4 on the exported file passes; on the source it fails.
    assert run(["check", "--study", "STUDY-99", str(exported)], home)[0] == ExitStatus.OK
    status, summary, _ = run(["check", "--study", "STUDY-99", str(source)], home)
    assert status == ExitStatus.FINDINGS and summary["status"] == "findings"


@pytest.mark.req("FR-47")
@pytest.mark.req("SR-11")
def test_failed_check_blocks_the_export(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    failing = CheckResult((Finding("denylist", "SPONSOR", "text", "denylist"),), (), 0, {})
    monkeypatch.setattr(runner, "check_file", lambda *args, **kwargs: failing)
    status, summary, _ = neutralise(home / "IA/Confidentiel/ae-narrative.txt", home)
    assert status == ExitStatus.FINDINGS
    assert "nothing was exported" in str(summary["message"])
    assert outputs(home) == []
    names = [p.name for p in run_folder(home).iterdir()]
    assert any(n.endswith(".txt") for n in names)
    assert "report.md" in names
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    assert "Check: FAILED" in report and "blocked by the check" in report


@pytest.mark.req("SR-11")
def test_unsupported_file_is_refused_and_nothing_is_written(home: Path) -> None:
    pdf = home / "IA/Confidentiel/notes.pdf"
    pdf.write_bytes(b"%PDF-1.7")
    status, _, _ = run(["neutralise", "--study", "STUDY-99", str(pdf)], home)
    assert status == ExitStatus.REFUSED
    assert outputs(home) == []
    assert not (home / "IA/Secretum/STUDY-99/runs").exists()


@pytest.mark.req("SR-11")
def test_file_in_the_outputs_folder_is_refused(home: Path) -> None:
    folder = home / "IA/Sorties-IA"
    folder.mkdir(parents=True)
    copy = folder / "ae-narrative.txt"
    shutil.copy(SOURCE / "ae-narrative.txt", copy)
    status, _, _ = run(["neutralise", "--study", "STUDY-99", str(copy)], home)
    assert status == ExitStatus.REFUSED


@pytest.mark.req("FR-78")
@pytest.mark.req("SR-04")
def test_a_document_in_icloud_gives_a_warning_that_does_not_stop(home: Path) -> None:
    class DocumentInICloud(FakeHost):
        def is_cloud_synchronised(self, path: Path) -> bool:
            return "Documents" in path.parts

    source = home / "Documents/Zylophane.txt"
    source.parent.mkdir()
    source.write_text("Texte sans valeur.\n", encoding="utf-8")
    argv = ["neutralise", "--study", "STUDY-99", str(source)]
    status, summary, _ = run(argv, home, host=DocumentInICloud())
    assert status == ExitStatus.OK
    assert "Warning: the source document is in a folder" in str(summary["message"])
    assert "Zylophane" not in str(summary)
    out = io.StringIO()
    status = main(
        argv, environ={}, home=home, host=DocumentInICloud(), stdout=out, stderr=io.StringIO()
    )
    assert status == ExitStatus.OK
    assert out.getvalue().startswith("Warning: the source document") and "Zyl" not in out.getvalue()
    _, summary, _ = run(argv, home)
    assert "Warning" not in str(summary["message"])


@pytest.mark.req("SR-13")
def test_the_confidential_folder_is_not_created_by_neutralise(home: Path) -> None:
    source = home / "elsewhere.txt"
    source.write_text("Texte sans valeur.\n", encoding="utf-8")
    shutil.rmtree(home / "IA/Confidentiel", ignore_errors=True)
    assert neutralise(source, home)[0] == ExitStatus.OK
    assert not (home / "IA/Confidentiel").exists()


@pytest.mark.req("FR-61")
@pytest.mark.req("FR-43")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    ("suffix", "advice"),
    [("pages", "Export To > Word"), ("NUMBERS", "Export To > Excel"), ("pdf", ".docx and .xlsx")],
)
@pytest.mark.parametrize("command", ["neutralise", "check", "restore"])
def test_unsupported_documents_are_refused_before_touch_id(
    command: str, suffix: str, advice: str, home: Path
) -> None:
    file = home / f"Zylophane.2026-12-28_R0001.{suffix}"
    file.mkdir()  # a Pages document may be a folder
    host = FakeHost()
    out, screen = io.StringIO(), Terminal()
    option = ["--run", "2026-12-28_R0001"] if command == "restore" else ["--study", "STUDY-99"]
    status = main(
        [command, *option, str(file)],
        environ={},
        home=home,
        host=host,
        stdout=out,
        stderr=screen,
        stdin=Terminal(),
    )
    assert status == ExitStatus.REFUSED and host.reasons == []
    shown = screen.getvalue()
    assert f"secretum {command} – unsupported file format" in shown and advice in shown
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    assert "unsupported file format" in log and "Zylophane" not in log + shown
    assert ("2026-12-28_R0001" in log) is (command == "restore")
