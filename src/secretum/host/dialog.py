# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS dialogs for the Finder Quick Actions (SR-06, SR-07; decision of 17/12/2026).

A Quick Action has no terminal. With ``--dialog``, Secretum shows what a human-only
operation will do in a macOS dialog, reads typed text (an override justification)
in a dialog, lets the user choose a study, and reports the result in a notification
or an alert. The dialogs are shown by macOS (``osascript``); the text is passed as
arguments, never put into the script, so it cannot change what the script does.

The dialog is not the barrier: the macOS authentication that follows it is
(SR-06). Any failure of a dialog (cancel, timeout, error) counts as a refusal.
"""

import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

__all__ = ["DIALOG_SECONDS", "Dialogs", "MacOSDialogs", "reveal_in_finder", "run_osascript"]

OSASCRIPT = "/usr/bin/osascript"
OPEN = "/usr/bin/open"
DIALOG_SECONDS = 300

Runner = Callable[[Sequence[str]], str | None]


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

    def report(self, title: str, text: str, *, success: bool) -> None:
        """Show the result: a notification on success, an alert otherwise."""
        ...

    def reveal(self, path: Path) -> None:
        """Open a Finder window on the folder of *path*, with *path* selected."""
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


def run_osascript(arguments: Sequence[str]) -> str | None:
    """Run ``osascript`` with *arguments*; its output, or None on any failure."""
    try:
        completed = subprocess.run(  # noqa: S603 - fixed program, absolute path, no shell
            [OSASCRIPT, *arguments],
            capture_output=True,
            text=True,
            timeout=DIALOG_SECONDS + 30,
            check=False,
            env={"LC_ALL": "en_GB.UTF-8", "PATH": "/usr/bin:/bin"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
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
    ) -> None:
        self._runner = runner
        self._revealer = revealer

    def confirm(self, title: str, text: str) -> bool:
        output = self._runner(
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
        output = self._runner(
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
        if output is None or not output.startswith("="):
            return None
        return output[1:]

    def choose(self, title: str, prompt: str, items: Sequence[str]) -> str | None:
        if not items:
            return None
        output = self._runner(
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
        if output is None or not output.startswith("="):
            return None
        chosen = output[1:]
        return chosen if chosen in items else None

    def report(self, title: str, text: str, *, success: bool) -> None:
        if success:
            line = "display notification (item 1 of argv) with title (item 2 of argv)"
        else:
            line = (
                f"display alert (item 2 of argv) message (item 1 of argv) as warning {_GIVING_UP}"
            )
        self._runner([*_script(line), text, title])

    def reveal(self, path: Path) -> None:
        self._revealer(path)
