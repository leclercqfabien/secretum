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
import shlex
import sys
import unicodedata
from collections.abc import Callable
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
from secretum.storage import atomic_write_bytes

__all__ = ["choose", "main", "record", "under", "working_folder"]

DEFAULTS = {
    "sources": DEFAULT_SOURCES,
    "data_root": DEFAULT_DATA_ROOT,
    "outputs": DEFAULT_OUTPUTS,
}
LABELS = {
    "sources": "confidential sources",
    "data_root": "Secretum data (lists, runs)",
    "outputs": "outputs, ready to send",
}
DEFAULT_WORKING_FOLDER = "~/IA"

Say = Callable[[str], None]
Ask = Callable[[str], str]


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


def _show(folders: dict[str, str], say: Say) -> None:
    for key in DEFAULTS:
        say(f"  {LABELS[key]}: {folders[key]}")


def _save(folders: dict[str, str], home: Path, host: Host, say: Say) -> None:
    previous = record(folders, home, host)
    say(f"folders recorded in {DEFAULT_CONFIG_FILE}:")
    _show(folders, say)
    if previous is not None:
        say(f"the former configuration is kept in {DEFAULT_CONFIG_FILE}.previous;")
        say("files already in the former folders are not moved.")


def choose(home: Path, host: Host, ask: Ask, say: Say) -> None:
    """Ask for the working folder until it is accepted, and record it."""
    if _config_file(home).exists():
        try:
            folders = _current(home)
        except ConfigError as error:
            say(f"the present configuration is not usable: {error}")
        else:
            say("Secretum is already configured with these folders:")
            _show(folders, say)
            if ask("Keep them? [Y/n] ").strip().casefold() not in ("n", "no", "non"):
                say("configuration kept, unchanged.")
                return
    say("Secretum keeps three separate folders inside one working folder.")
    while True:
        typed = working_folder(ask(f"Working folder [{DEFAULT_WORKING_FOLDER}]: "))
        folders = under(typed or DEFAULT_WORKING_FOLDER)
        try:
            _save(folders, home, host, say)
        except (ConfigError, EnvironmentRefused) as error:
            say(f"not possible: {error}. Choose another folder.")
        else:
            return


def main(
    argv: list[str],
    *,
    home: Path | None = None,
    host: Host | None = None,
    ask: Ask | None = None,
    say: Say = print,
) -> int:
    """0 when the folders are recorded or kept, 1 when the choice is refused."""
    parser = argparse.ArgumentParser(prog="scripts/install.sh")
    parser.add_argument("--data-root")
    parser.add_argument("--sources")
    parser.add_argument("--outputs")
    options = {key: value for key, value in vars(parser.parse_args(argv)).items() if value}
    home = home or Path.home()
    host = host or current_host(home)
    if ask is None and sys.stdin.isatty():
        ask = input
    try:
        if options:
            _save({**_current(home), **options}, home, host, say)
        elif ask is not None:
            choose(home, host, ask, say)
        elif not _config_file(home).exists():
            say("no terminal to ask for the folders: the default folders under ~/IA are used.")
    except (ConfigError, EnvironmentRefused) as error:
        say(f"error: folders not recorded: {error}")
        return 1
    except OSError:
        say("error: folders not recorded: the configuration file cannot be written")
        return 1
    except (EOFError, KeyboardInterrupt):
        say("error: folders not recorded: no answer")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
