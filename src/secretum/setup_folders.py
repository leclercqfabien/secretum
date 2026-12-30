# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Choice of the folders during the installation (TR-02, TR-08).

``scripts/install.sh`` runs ``python -m secretum.setup_folders``. In a terminal,
it asks for one working folder, which holds the three folders of SR-03. With
``--data-root``, ``--sources`` or ``--outputs`` it asks nothing. The choice passes
the same checks as every command (:func:`secretum.environment.check_folder_layout`)
and is recorded in the configuration file. No folder is created, moved or read.

An existing configuration is kept unless the user chooses otherwise; it is then
saved beside the new one.
"""

import argparse
import json
import os
import re
import shlex
import sys
import unicodedata
from collections.abc import Callable, Mapping
from pathlib import Path

from secretum.config import (
    DEFAULT_CONFIG_FILE,
    DEFAULT_DATA_ROOT,
    DEFAULT_OUTPUTS,
    DEFAULT_SOURCES,
    ConfigError,
    load_config,
)
from secretum.environment import EnvironmentRefused, check_folder_layout
from secretum.host import Host, current_host
from secretum.notice import Language, select_language
from secretum.storage import atomic_write_bytes
from secretum.terminal import is_terminal, terminal_width, wrap

__all__ = ["choose", "main", "record", "under", "working_folder"]

DEFAULTS = {
    "sources": DEFAULT_SOURCES,
    "data_root": DEFAULT_DATA_ROOT,
    "outputs": DEFAULT_OUTPUTS,
}
TEXTS: dict[Language, dict[str, str]] = {
    "en": {
        "sources": "restored files, confidential",
        "data_root": "Secretum data (lists, runs)",
        "outputs": "outputs, ready to send",
        "colon": ":",
        "recorded": "folders recorded in {file}:",
        "previous": "the former configuration is kept in {file}.previous; files already in the"
        " former folders are not moved.",
        "unusable": "the present configuration is not usable: {error}",
        "present": "Secretum is already configured with these folders:",
        "keep": "Keep them? [Y/n] ",
        "kept": "configuration kept, unchanged.",
        "intro": "Secretum keeps three separate folders inside one working folder:",
        "enter": "Press Enter for {default}, or type another folder.",
        "documents": "Your own documents can stay where they are. The folders are created when they"
        " are first needed.",
        "question": "Working folder [{default}]: ",
        "refused": "not possible: {error}. Choose another folder.",
        "no terminal": "no terminal to ask for the folders: the default folders under ~/IA are"
        " used.",
        "error": "error: folders not recorded: {error}",
        "unwritable": "the configuration file cannot be written",
        "no answer": "no answer",
    },
    "fr": {
        "sources": "fichiers rétablis, confidentiels",
        "data_root": "données de Secretum (listes, traitements)",
        "outputs": "sorties, prêtes à envoyer",
        "colon": " :",
        "recorded": "dossiers enregistrés dans {file} :",
        "previous": "l'ancienne configuration est gardée dans {file}.previous ; les fichiers des"
        " anciens dossiers ne sont pas déplacés.",
        "unusable": "la configuration actuelle est inutilisable : {error}",
        "present": "Secretum est déjà configuré avec ces dossiers :",
        "keep": "Les garder ? [O/n] ",
        "kept": "configuration gardée, sans changement.",
        "intro": "Secretum range ses fichiers dans trois dossiers séparés, à l'intérieur d'un"
        " dossier de travail :",
        "enter": "Appuyez sur Entrée pour {default}, ou tapez un autre dossier.",
        "documents": "Vos documents peuvent rester où ils sont. Les dossiers sont créés au moment"
        " où ils servent.",
        "question": "Dossier de travail [{default}] : ",
        "refused": "impossible : {error}. Choisissez un autre dossier.",
        "no terminal": "pas de terminal pour demander les dossiers : les dossiers par défaut,"
        " dans ~/IA, sont utilisés.",
        "error": "erreur : dossiers non enregistrés : {error}",
        "unwritable": "le fichier de configuration ne peut pas être écrit",
        "no answer": "aucune réponse",
    },
}
"""Messages of the installer, in the language of the system (FR-76, decision of 28/12/2026)."""

FRENCH_REFUSALS = (
    (r"the data root is inside a folder synchronised by iCloud Drive (\(SR-03\))",
     r"le dossier de données est dans un dossier synchronisé par iCloud Drive \1"),
    (r"the .+ is the same as, or inside, the .+; the three folders must be separate (\(SR-03\))",
     r"deux des trois dossiers sont identiques ou l'un dans l'autre ; ils doivent être séparés \1"),
    (r"the .+ must be an absolute path", "il faut un chemin complet, qui commence par / ou ~/"),
    (r"a folder name holds a control character",
     "un nom de dossier contient un caractère invisible"),
    (r"the configuration file cannot be read", "le fichier de configuration est illisible"),
    (r"the configuration file has unknown keys: (.+)",
     r"le fichier de configuration contient des clés inconnues : \1"),
    (r"the configuration key (\w+) must be a non-empty string",
     r"la clé \1 du fichier de configuration doit être un texte non vide"),
)  # fmt: skip
"""The refusals that the choice of folders can meet; any other one stays in English."""
DEFAULT_WORKING_FOLDER = "~/IA"

Say = Callable[[str], None]
Ask = Callable[[str], str]


def _refusal(error: Exception, language: Language) -> str:
    """The reason of a refusal; like the original message, it quotes no path."""
    text = str(error)
    if language == "fr":
        for pattern, french in FRENCH_REFUSALS:
            if (match := re.fullmatch(pattern, text)) is not None:
                return match.expand(french)
    return text


def under(folder: str) -> dict[str, str]:
    """The three folders inside the working *folder*, with their usual names."""
    base = folder.rstrip("/")
    return {key: f"{base}/{Path(default).name}" for key, default in DEFAULTS.items()}


def working_folder(typed: str) -> str:
    """The folder typed, or dragged from the Finder into the terminal.

    A dragged folder arrives with its spaces escaped (``My\\ folder``) or in quotes.
    """
    text = typed.strip()
    if "\\" in text or text[:1] in ("'", '"'):
        try:
            words = shlex.split(text)
        except ValueError:
            return text
        if len(words) == 1:
            return words[0]
    return text


def _config_file(home: Path) -> Path:
    return home / DEFAULT_CONFIG_FILE.removeprefix("~/")


def _current(home: Path) -> dict[str, str]:
    """The folders in use: the configuration file, else the defaults."""
    return {key: str(path) for key, path in load_config({}, home).folders().items()}


def _checked(folders: dict[str, str], home: Path, host: Host) -> None:
    """Refuse folders that a command would refuse (SR-03)."""
    if any(unicodedata.category(char) == "Cc" for value in folders.values() for char in value):
        raise ConfigError("a folder name holds a control character")
    # Resolved by the reader of the configuration, through its environment variables and
    # with an empty file: the present one may be unusable, and is about to be replaced.
    environ = {f"SECRETUM_{key.upper()}": value for key, value in folders.items()}
    environ["SECRETUM_CONFIG"] = os.devnull
    check_folder_layout(load_config(environ, home), host)


def record(folders: dict[str, str], home: Path, host: Host) -> Path | None:
    """Check *folders* and write the configuration file.

    An existing file is first copied to ``config.toml.previous``; the path of the
    copy is returned.
    """
    _checked(folders, home, host)
    path = _config_file(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    previous = None
    if path.exists():
        previous = path.with_name(f"{path.name}.previous")
        atomic_write_bytes(previous, path.read_bytes())
    lines = [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in folders.items()]
    text = "# Folders of Secretum, written by scripts/install.sh (TR-08)\n" + "\n".join(lines)
    atomic_write_bytes(path, (text + "\n").encode("utf-8"))
    return previous


def _show(folders: dict[str, str], say: Say, texts: dict[str, str]) -> None:
    for key in DEFAULTS:
        say(f"  {texts[key]}{texts['colon']} {folders[key]}")


def _save(folders: dict[str, str], home: Path, host: Host, say: Say, texts: dict[str, str]) -> None:
    previous = record(folders, home, host)
    say(texts["recorded"].format(file=DEFAULT_CONFIG_FILE))
    _show(folders, say, texts)
    if previous is not None:
        say(texts["previous"].format(file=DEFAULT_CONFIG_FILE))


def _say(text: str) -> None:
    if is_terminal(sys.stdout):
        text = wrap(text[:1].upper() + text[1:], terminal_width(sys.stdout))
    print(text)


def choose(home: Path, host: Host, ask: Ask, say: Say, language: Language = "en") -> None:
    """Ask for the working folder until it is accepted, and record it."""
    texts = TEXTS[language]
    if _config_file(home).exists():
        try:
            folders = _current(home)
        except ConfigError as error:
            say(texts["unusable"].format(error=_refusal(error, language)))
        else:
            say(texts["present"])
            _show(folders, say, texts)
            if ask(texts["keep"]).strip().casefold() not in ("n", "no", "non"):
                say(texts["kept"])
                return
    say(texts["intro"])
    say(f"  {', '.join(Path(folder).name for folder in DEFAULTS.values())}.")
    say(texts["documents"])
    say(texts["enter"].format(default=DEFAULT_WORKING_FOLDER))
    while True:
        typed = working_folder(ask(texts["question"].format(default=DEFAULT_WORKING_FOLDER)))
        folders = under(typed or DEFAULT_WORKING_FOLDER)
        try:
            _save(folders, home, host, say, texts)
        except (ConfigError, EnvironmentRefused) as error:
            say(texts["refused"].format(error=_refusal(error, language)))
        else:
            return


def main(
    argv: list[str],
    *,
    home: Path | None = None,
    host: Host | None = None,
    ask: Ask | None = None,
    say: Say = _say,
    environ: Mapping[str, str] | None = None,
) -> int:
    """0 when the folders are recorded or kept, 1 when the choice is refused."""
    parser = argparse.ArgumentParser(prog="scripts/install.sh")
    parser.add_argument("--data-root")
    parser.add_argument("--sources")
    parser.add_argument("--outputs")
    options = {key: value for key, value in vars(parser.parse_args(argv)).items() if value}
    home = home or Path.home()
    host = host or current_host(home)
    language = select_language(os.environ if environ is None else environ)
    texts = TEXTS[language]
    if ask is None and sys.stdin.isatty():
        ask = input
    try:
        if options:
            # All the folders given: the present file, perhaps unusable, is not read.
            present = {} if options.keys() == DEFAULTS.keys() else _current(home)
            _save({**present, **options}, home, host, say, texts)
        elif ask is not None:
            choose(home, host, ask, say, language)
        elif not _config_file(home).exists():
            say(texts["no terminal"])
        else:
            _current(home)  # kept as it is, but only if the commands can read it
    except (ConfigError, EnvironmentRefused) as error:
        say(texts["error"].format(error=_refusal(error, language)))
        return 1
    except OSError:
        say(texts["error"].format(error=texts["unwritable"]))
        return 1
    except (EOFError, KeyboardInterrupt):
        say(texts["error"].format(error=texts["no answer"]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
