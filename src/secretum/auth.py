# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Confirmation of human-only operations (SR-06, SR-07).

A human-only operation (applying the review decisions, overriding a check,
restore, purge, list validation) runs only if all three hold:

1. the standard input is an interactive terminal: an agent skill or a script
   that pipes its input is refused (SR-07);
2. Secretum shows what is about to be done (operation, run, details), so that
   the user knows what the authentication approves (decision of 16/12/2026);
3. macOS authenticates the user, by Touch ID or the session password (SR-06).

An agent running inside a pseudo-terminal could pass check 1; the macOS
authentication is the barrier it cannot pass.

Any failure refuses the operation before it reads or changes anything.
"""

from collections.abc import Sequence
from typing import TextIO

from secretum.host import Host

__all__ = ["HumanConfirmationRefused", "ask_human", "confirm_human", "require_terminal"]


class HumanConfirmationRefused(Exception):
    """The operation was not confirmed by a person. The message quotes no value."""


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
    prompt.write(question)
    prompt.flush()
    try:
        line = stdin.readline()
    except (OSError, ValueError):  # terminal closed while typing
        raise HumanConfirmationRefused(
            f"{operation} not confirmed: the answer could not be read from the terminal"
        ) from None
    return line.rstrip("\r\n")


def confirm_human(
    operation: str,
    run_id: str,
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
    lines = [f"Secretum is about to {operation} for run {run_id}.", *details]
    prompt.write("\n".join(lines) + "\nConfirm with Touch ID or your session password.\n")
    prompt.flush()
    if not host.authenticate_user(f"Secretum: {operation} for run {run_id}"):
        raise HumanConfirmationRefused(
            f"{operation} not confirmed: macOS authentication failed or was cancelled (SR-06)"
        )
