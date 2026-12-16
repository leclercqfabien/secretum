# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Confirmation of human-only operations (SR-06, SR-07).

A human-only operation (applying the review decisions, overriding a check,
restore, purge, list validation) runs only if all three hold:

1. the standard input is an interactive terminal: an agent skill or a script
   that pipes its input is refused (SR-07);
2. the user types the run ID shown in the prompt (interactive confirmation);
3. macOS authenticates the user, by Touch ID or the session password (SR-06).

Any failure refuses the operation before it reads or changes anything.
"""

from typing import TextIO

from secretum.host import Host

__all__ = ["HumanConfirmationRefused", "confirm_human"]


class HumanConfirmationRefused(Exception):
    """The operation was not confirmed by a person. The message quotes no value."""


def confirm_human(
    operation: str, run_id: str, *, stdin: TextIO, prompt: TextIO, host: Host
) -> None:
    """Confirm the human-only *operation* on *run_id*, or raise.

    *operation* and *run_id* are fixed text and a run ID, never a value of a file.
    """
    try:
        interactive = stdin.isatty()
    except (AttributeError, OSError, ValueError):
        interactive = False
    if not interactive:
        raise HumanConfirmationRefused(
            f"{operation} is a human-only operation: it needs an interactive terminal and "
            "is never available to an agent or a script (SR-07)"
        )
    prompt.write(f"{operation} for run {run_id}. Type the run ID to confirm: ")
    prompt.flush()
    try:
        answer = stdin.readline()
    except (OSError, ValueError):
        answer = ""
    if answer.strip() != run_id:
        raise HumanConfirmationRefused(f"{operation} not confirmed: the run ID typed differs")
    if not host.authenticate_user(f"Secretum: {operation} for run {run_id}"):
        raise HumanConfirmationRefused(
            f"{operation} not confirmed: macOS authentication failed or was cancelled (SR-06)"
        )
