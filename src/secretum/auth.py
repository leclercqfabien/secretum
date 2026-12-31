# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Confirmation of human-only operations (SR-06, SR-07).

A human-only operation (applying the review decisions, overriding a check,
restore, purge, list validation, creating a study) runs only if all three hold:

1. the standard input is an interactive terminal, or Secretum was started from
   a Finder Quick Action and shows a macOS dialog (decision of 17/12/2026): an
   agent skill or a script that pipes its input is refused (SR-07);
2. Secretum shows what is about to be done (operation, run, details), so that
   the user knows what the authentication approves (decision of 16/12/2026);
3. macOS authenticates the user, by Touch ID or the session password (SR-06).

An agent running inside a pseudo-terminal could pass check 1; the macOS
authentication is the barrier it cannot pass.

Any failure refuses the operation before it reads or changes anything.
"""

from collections.abc import Sequence
from typing import TextIO

from secretum.host import AuthenticationCancelled, Host
from secretum.host.dialog import Dialogs
from secretum.terminal import block, is_terminal, terminal_width, wrap

__all__ = [
    "HumanCancelled",
    "HumanConfirmationRefused",
    "ask_human",
    "ask_in_dialog",
    "confirm_human",
    "confirm_in_dialog",
    "confirm_in_window",
    "require_terminal",
]

DIALOG_TITLE = "Secretum"


class HumanConfirmationRefused(Exception):
    """The operation was not confirmed by a person. The message quotes no value."""


class HumanCancelled(HumanConfirmationRefused):
    """The person cancelled: they know it, so a Quick Action shows no message (FR-81)."""


def _authenticate(operation: str, subject: str, host: Host) -> None:
    try:
        authenticated = host.authenticate_user(f"Secretum: {subject}")
    except AuthenticationCancelled:
        raise HumanCancelled(f"{operation} not confirmed: authentication cancelled") from None
    if not authenticated:
        raise HumanConfirmationRefused(
            f"{operation} not confirmed: macOS authentication failed or was cancelled (SR-06)"
        )


def require_terminal(operation: str, stdin: TextIO) -> None:
    """Refuse *operation* unless the standard input is an interactive terminal (SR-07)."""
    try:
        interactive = stdin.isatty()
    except (AttributeError, OSError, ValueError):
        interactive = False
    if not interactive:
        raise HumanConfirmationRefused(
            f"{operation} is a human-only operation: it needs an interactive terminal and "
            "is never available to an agent or a script (SR-07)"
        )


def ask_human(operation: str, question: str, *, stdin: TextIO, prompt: TextIO) -> str:
    """Ask *question* on the interactive terminal and return the line typed.

    Text that may hold values (the justification of an override, FR-46) is read
    here rather than from the command line, so that it never reaches the shell
    history or the process list.
    """
    require_terminal(operation, stdin)
    prompt.write(wrap(question, terminal_width(prompt)) if is_terminal(prompt) else question)
    prompt.flush()
    try:
        line = stdin.readline()
    except (OSError, ValueError):  # terminal closed while typing
        raise HumanConfirmationRefused(
            f"{operation} not confirmed: the answer could not be read from the terminal"
        ) from None
    return line.rstrip("\r\n")


def _subject(operation: str, run_id: str | None) -> str:
    return operation if run_id is None else f"{operation} for run {run_id}"


def confirm_human(
    operation: str,
    run_id: str | None,
    details: Sequence[str] = (),
    *,
    stdin: TextIO,
    prompt: TextIO,
    host: Host,
) -> None:
    """Confirm the human-only *operation* on *run_id*, or raise.

    *details* are shown before the authentication. They are fixed text, counts,
    names of Secretum's own files or text typed by the user, never a value read
    from a document.
    """
    require_terminal(operation, stdin)
    subject = _subject(operation, run_id)
    lines = [f"Secretum is about to {subject}.", *details]
    lines.append("Confirm with Touch ID or your session password.")
    text = "\n".join(lines)
    if is_terminal(prompt):
        text = block("Secretum – Confirmation", text, terminal_width(prompt))
    else:
        text += "\n"
    prompt.write(text)
    prompt.flush()
    _authenticate(operation, subject, host)


def confirm_in_dialog(
    operation: str,
    run_id: str | None,
    details: Sequence[str],
    *,
    dialogs: Dialogs,
    host: Host,
) -> None:
    """Confirm the human-only *operation* from a Quick Action, or raise.

    The macOS dialog shows what is about to be done, as the terminal does; the
    person chooses Continue, then macOS authenticates them (SR-06). The dialog is
    not the barrier, the authentication is.
    """
    subject = _subject(operation, run_id)
    lines = [f"Secretum is about to {subject}.", *details]
    text = "\n".join(lines) + "\n\nContinue, then confirm with Touch ID or your password."
    if not dialogs.confirm(DIALOG_TITLE, text):
        raise HumanCancelled(f"{operation} not confirmed: cancelled in the dialog")
    _authenticate(operation, subject, host)


def confirm_in_window(operation: str, reason: str, *, host: Host) -> None:
    """Confirm the human-only *operation* from the window of Secretum.app, or raise.

    The window has shown the person what they typed and ticked. The request of macOS
    says it again (*reason*: name of the study and number of terms), because a program
    could send the same request without a window: the authentication is the barrier
    (SR-06, SR-07).
    """
    _authenticate(operation, reason, host)


def ask_in_dialog(operation: str, question: str, *, dialogs: Dialogs) -> str:
    """Ask *question* in a macOS dialog and return the text typed (FR-46)."""
    answer = dialogs.ask(DIALOG_TITLE, question.strip())
    if answer is None:
        raise HumanCancelled(f"{operation} not confirmed: cancelled in the dialog")
    return answer
