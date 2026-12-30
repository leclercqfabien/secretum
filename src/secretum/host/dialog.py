# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS dialogs for the Finder Quick Actions (SR-06, SR-07; decision of 17/12/2026).

A Quick Action has no terminal. With ``--dialog``, Secretum shows what a human-only
operation will do in a macOS dialog, reads typed text (an override justification)
in a dialog, lets the user choose a study, and reports the result in a notification
or an alert. The dialogs are shown by macOS (``osascript``); the text is passed as
arguments, never put into the script, so it cannot change what the script does.

The dialog is not the barrier: the macOS authentication that follows it is
(SR-06). A cancel, or a dialog left open too long, counts as a refusal that needs no
message; a dialog that macOS cannot show raises DialogError, a refusal that the
person must be told about (FR-81).
"""

import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

__all__ = [
    "DIALOG_SECONDS",
    "DialogError",
    "Dialogs",
    "MacOSDialogs",
    "reveal_in_finder",
    "run_osascript",
]

OSASCRIPT = "/usr/bin/osascript"
OPEN = "/usr/bin/open"
DIALOG_SECONDS = 300

CANCELLED = "(-128)"
"""Error number that ``osascript`` writes when the person cancels a dialog."""

LEFT_OPEN = "(left open)"
"""Answer of a dialog left open too long: a list has no time limit of its own."""

Runner = Callable[[Sequence[str]], str | None]


class DialogError(Exception):
    """macOS could not show a dialog: nobody was asked. The message is fixed text."""

    def __init__(self) -> None:
        super().__init__("macOS could not show the dialog; nothing was done")


class Dialogs(Protocol):
    """What Secretum shows to a person when it runs from a Quick Action."""

    def confirm(self, title: str, text: str) -> bool:
        """Show *text*; True only if the person chose Continue."""
        ...

    def ask(self, title: str, question: str) -> str | None:
        """Ask for a line of text; None if cancelled."""
        ...

    def choose(self, title: str, prompt: str, items: Sequence[str]) -> str | None:
        """Let the person choose one of *items*; None if cancelled."""
        ...

    def report(self, title: str, text: str, *, success: bool) -> bool:
        """Show the result: a notification on success, an alert otherwise. False if
        macOS could not show it."""
        ...

    def reveal(self, path: Path) -> None:
        """Open a Finder window on the folder of *path*, with *path* selected."""
        ...

    def open_window(self, document: Path) -> bool:
        """Open the window of Secretum.app, for a new study that starts from *document*;
        False if the application is not there."""
        ...


def reveal_in_finder(path: Path) -> None:
    """``open -R``: a Finder window with *path* selected; a failure is ignored."""
    try:
        subprocess.run(  # noqa: S603 - fixed program, absolute path, no shell
            [OPEN, "-R", str(path)],
            capture_output=True,
            timeout=30,
            check=False,
            env={"PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError):
        return


APPLICATION = "io.github.leclercqfabien.secretum"


def open_in_application(document: Path) -> bool:
    """``open -b``: *document* in Secretum.app. False if it is not installed, or is the
    earlier application that only installed Secretum and opens no document."""
    try:
        completed = subprocess.run(  # noqa: S603 - fixed program, absolute path, no shell
            [OPEN, "-b", APPLICATION, str(document)],
            capture_output=True,
            timeout=30,
            check=False,
            env={"PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def run_osascript(arguments: Sequence[str]) -> str | None:
    """Run ``osascript`` with *arguments*; its output, "" if the person cancelled the
    dialog, LEFT_OPEN if it was left open too long, None on any failure."""
    try:
        completed = subprocess.run(  # noqa: S603 - fixed program, absolute path, no shell
            [OSASCRIPT, *arguments],
            capture_output=True,
            text=True,
            timeout=DIALOG_SECONDS + 30,
            check=False,
            env={"LC_ALL": "en_GB.UTF-8", "PATH": "/usr/bin:/bin"},
        )
    except subprocess.TimeoutExpired:
        return LEFT_OPEN
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return "" if CANCELLED in completed.stderr else None
    return completed.stdout.rstrip("\n")


def _script(*lines: str) -> list[str]:
    """``osascript`` arguments for a script whose values arrive as ``argv``."""
    arguments = ["-e", "on run argv"]
    for line in lines:
        arguments += ["-e", line]
    return [*arguments, "-e", "end run", "--"]


_GIVING_UP = f"giving up after {DIALOG_SECONDS}"


class MacOSDialogs:
    """Dialogs shown by macOS through ``osascript``."""

    def __init__(
        self,
        runner: Runner = run_osascript,
        revealer: Callable[[Path], None] = reveal_in_finder,
        opener: Callable[[Path], bool] = open_in_application,
    ) -> None:
        self._runner = runner
        self._revealer = revealer
        self._opener = opener

    def _answer(self, arguments: Sequence[str]) -> str:
        output = self._runner(arguments)
        if output is None:
            raise DialogError
        return output

    def confirm(self, title: str, text: str) -> bool:
        output = self._answer(
            [
                *_script(
                    "set answer to display dialog (item 1 of argv) with title (item 2 of argv)"
                    ' buttons {"Cancel", "Continue"} default button "Continue"'
                    f' cancel button "Cancel" with icon caution {_GIVING_UP}',
                    'if gave up of answer then return ""',
                    "return button returned of answer",
                ),
                text,
                title,
            ]
        )
        return output == "Continue"

    def ask(self, title: str, question: str) -> str | None:
        output = self._answer(
            [
                *_script(
                    "set answer to display dialog (item 1 of argv) with title (item 2 of argv)"
                    ' default answer "" buttons {"Cancel", "OK"} default button "OK"'
                    f' cancel button "Cancel" {_GIVING_UP}',
                    'if gave up of answer then return ""',
                    'return "=" & (text returned of answer)',
                ),
                question,
                title,
            ]
        )
        if not output.startswith("="):
            return None
        return output[1:]

    def choose(self, title: str, prompt: str, items: Sequence[str]) -> str | None:
        if not items:
            return None
        output = self._answer(
            [
                *_script(
                    "set choice to choose from list (items 3 thru -1 of argv)"
                    " with title (item 1 of argv) with prompt (item 2 of argv)",
                    'if choice is false then return ""',
                    'return "=" & (item 1 of choice)',
                ),
                title,
                prompt,
                *items,
            ]
        )
        if not output.startswith("="):
            return None
        chosen = output[1:]
        if chosen not in items:  # never read as a cancel, which shows no message
            raise DialogError
        return chosen

    def report(self, title: str, text: str, *, success: bool) -> bool:
        if success:
            line = "display notification (item 1 of argv) with title (item 2 of argv)"
        else:
            line = (
                f"display alert (item 2 of argv) message (item 1 of argv) as warning {_GIVING_UP}"
            )
        return self._runner([*_script(line), text, title]) not in (None, LEFT_OPEN)

    def reveal(self, path: Path) -> None:
        self._revealer(path)

    def open_window(self, document: Path) -> bool:
        return self._opener(document)
