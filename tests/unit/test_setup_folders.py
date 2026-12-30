# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Choice of the folders during the installation (TR-02, TR-08, SR-03)."""

import io
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from secretum.config import ConfigError, load_config
from secretum.host.macos import MacOSHost
from secretum.setup_folders import TEXTS, _refusal, main, working_folder

CONFIG = ".config/secretum/config.toml"


def _answers(*answers: str) -> Callable[[str], str]:
    left = list(answers)

    def ask(_question: str) -> str:
        if not left:
            raise EOFError
        return left.pop(0)

    return ask


def _run(
    home: Path, *argv: str, answers: tuple[str, ...] | None = None, lang: str = "en_GB.UTF-8"
) -> tuple[int, str]:
    said: list[str] = []
    ask = None if answers is None else _answers(*answers)
    status = main(
        list(argv),
        home=home,
        host=MacOSHost(home),
        ask=ask,
        say=said.append,
        environ={"LANG": lang},
    )
    return status, "\n".join(said)


def _folders(home: Path) -> list[Path]:
    config = load_config({}, home)
    return [config.sources, config.data_root, config.outputs]


@pytest.mark.req("TR-02")
@pytest.mark.req("TR-08")
def test_enter_accepts_the_default_folders(tmp_path: Path) -> None:
    status, said = _run(tmp_path, answers=("",))
    assert status == 0 and "~/IA/Secretum" in said
    ia = tmp_path / "IA"
    assert _folders(tmp_path) == [ia / "Confidentiel", ia / "Secretum", ia / "Sorties-IA"]
    assert (tmp_path / CONFIG).stat().st_mode & 0o777 == 0o600
    assert not ia.exists(), "no folder is created by the installer"


@pytest.mark.req("TR-02")
@pytest.mark.req("TR-08")
def test_a_folder_dragged_from_the_finder(tmp_path: Path) -> None:
    folder = tmp_path / 'Études "A" été'
    typed = str(folder).replace(" ", "\\ ").replace('"', '\\"') + " "
    assert _run(tmp_path, answers=(typed,))[0] == 0
    assert _folders(tmp_path)[1] == folder / "Secretum"


def test_working_folder_as_typed() -> None:
    assert working_folder(" ~/My work ") == "~/My work"
    assert working_folder("'/a b/c'") == "/a b/c"
    assert working_folder("'/a b/c") == "'/a b/c"  # unclosed quote: refused later
    assert working_folder("/a\\ b /c") == "/a\\ b /c"


@pytest.mark.req("SR-03")
@pytest.mark.req("TR-02")
def test_refused_folders_are_asked_again(tmp_path: Path) -> None:
    # "Desktop & Documents Folders" synchronised by iCloud Drive.
    (tmp_path / "Library/Mobile Documents/com~apple~CloudDocs/Documents").mkdir(parents=True)
    status, said = _run(
        tmp_path,
        answers=("~/Documents/IA", "~/Library/Mobile Documents/IA", "work", "~/a\tb", "~/Work"),
    )
    assert status == 0
    assert said.count("not possible") == 4
    assert "iCloud Drive" in said and "absolute path" in said and "control character" in said
    assert _folders(tmp_path)[1] == tmp_path / "Work/Secretum"


@pytest.mark.req("TR-02")
def test_an_existing_configuration_is_kept_or_saved(tmp_path: Path) -> None:
    assert _run(tmp_path, answers=("~/First",))[0] == 0
    before = (tmp_path / CONFIG).read_bytes()
    status, said = _run(tmp_path, answers=("",))
    assert status == 0 and "already configured" in said and "kept, unchanged" in said
    assert _run(tmp_path)[0] == 0  # no terminal: nothing asked, nothing changed
    assert (tmp_path / CONFIG).read_bytes() == before
    status, said = _run(tmp_path, answers=("n", "~/Second"))
    assert status == 0 and "config.toml.previous" in said and "not moved" in said
    assert (tmp_path / f"{CONFIG}.previous").read_bytes() == before
    assert _folders(tmp_path)[1] == tmp_path / "Second/Secretum"


@pytest.mark.req("TR-02")
def test_an_unusable_configuration_is_replaced_and_saved(tmp_path: Path) -> None:
    path = tmp_path / CONFIG
    path.parent.mkdir(parents=True)
    path.write_text("not toml")
    status, said = _run(tmp_path, answers=("",))
    assert status == 0 and "not usable" in said
    assert (path.parent / "config.toml.previous").read_text() == "not toml"


@pytest.mark.req("TR-02")
@pytest.mark.req("SR-03")
def test_options_ask_nothing_and_are_checked(tmp_path: Path) -> None:
    assert _run(tmp_path, "--outputs", "~/Out")[0] == 0
    ia = tmp_path / "IA"
    assert _folders(tmp_path) == [ia / "Confidentiel", ia / "Secretum", tmp_path / "Out"]
    before = (tmp_path / CONFIG).read_bytes()
    status, said = _run(tmp_path, "--outputs", "~/IA/Secretum/out")
    assert status == 1 and "must be separate" in said
    assert (tmp_path / CONFIG).read_bytes() == before


@pytest.mark.req("TR-02")
def test_an_unusable_configuration_without_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Secretum.app asks nothing here: it keeps the folders, or gives all of them."""
    path = tmp_path / CONFIG
    path.parent.mkdir(parents=True)
    path.write_text('unknown = "x"')
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    assert main([]) == 1
    assert "unknown keys" in capsys.readouterr().out
    assert path.read_text() == 'unknown = "x"'
    chosen = [f"--{name}=~/New/{name}" for name in ("data-root", "sources", "outputs")]
    assert main(chosen) == 0
    assert _folders(tmp_path)[1] == tmp_path / "New/data-root"
    assert path.with_name("config.toml.previous").read_text() == 'unknown = "x"'


@pytest.mark.req("TR-02")
def test_without_an_answer_or_a_writable_file_nothing_is_recorded(tmp_path: Path) -> None:
    status, said = _run(tmp_path, answers=())
    assert status == 1 and "no answer" in said
    assert not (tmp_path / CONFIG).exists()
    (tmp_path / ".config").write_text("a file, not a folder")
    status, said = _run(tmp_path, answers=("",))
    assert status == 1 and "folders not recorded" in said


@pytest.mark.req("TR-02")
def test_no_terminal_uses_the_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    assert main([]) == 0
    assert "default folders under ~/IA" in capsys.readouterr().out
    assert not (tmp_path / CONFIG).exists()


@pytest.mark.req("FR-76")
def test_messages_follow_the_language_of_the_system(tmp_path: Path) -> None:
    assert TEXTS["en"].keys() == TEXTS["fr"].keys()
    (tmp_path / "Library/Mobile Documents/com~apple~CloudDocs/Documents").mkdir(parents=True)
    answers = ("~/Documents/IA", "work", "~/a\tb", "~/Work")
    status, said = _run(tmp_path, answers=answers, lang="fr_FR.UTF-8")
    assert (
        status == 0
        and "dossiers enregistrés" in said
        and "fichiers rétablis, confidentiels :" in said
    )
    assert "Vos documents peuvent rester où ils sont" in said
    for reason in ("synchronisé par iCloud", "un chemin complet", "caractère invisible"):
        assert reason in said
    assert said.count("impossible : ") == 3
    status, said = _run(tmp_path, "--outputs", "~/Work/Secretum/x", lang="fr_FR.UTF-8")
    assert status == 1 and "ils doivent être séparés (SR-03)" in said
    for content, reason in (
        ("not toml", "est illisible"),
        ("other = 1", "clés inconnues : other"),
        ("sources = 1", "la clé sources"),
    ):
        (tmp_path / CONFIG).write_text(content)
        assert reason in _run(tmp_path, answers=("",), lang="fr_FR.UTF-8")[1]


@pytest.mark.req("FR-76")
def test_a_refusal_without_translation_stays_as_it_is() -> None:
    assert _refusal(ConfigError("something else"), "fr") == "something else"
