# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Documented exit statuses of the ``secretum`` command (FR-48).

The values are part of the interface used by the Finder Quick Actions and the
agent skills. A value is never reused for another meaning.
"""

from enum import IntEnum


class ExitStatus(IntEnum):
    """Exit status of every ``secretum`` command."""

    OK = 0
    """The command succeeded."""

    FINDINGS = 1
    """A check found denylist terms, detections or other blocking elements."""

    USAGE = 2
    """The command line is invalid (unknown option, missing argument)."""

    REFUSED = 3
    """The configuration or the environment is refused: FileVault off, folders
    not separated, data root inside iCloud Drive, data root permissions too broad,
    invalid configuration file."""

    NETWORK_BLOCKED = 4
    """A network connection to a non-loopback address was attempted and blocked."""

    NOT_IMPLEMENTED = 5
    """The command is recognised but not available in this build."""

    INTERNAL_ERROR = 6
    """Unexpected error. The export is blocked; no detail is shown so that no
    original value can be quoted."""

    NOT_CONFIRMED = 7
    """A human-only operation was not confirmed: no interactive terminal, run ID not
    typed, or macOS authentication failed or cancelled (SR-06, SR-07)."""
    INTERRUPTED = 130
    """Interrupted by the user (Ctrl-C)."""


DESCRIPTIONS: dict[ExitStatus, str] = {
    ExitStatus.OK: "success",
    ExitStatus.FINDINGS: "check found blocking elements",
    ExitStatus.USAGE: "invalid command line",
    ExitStatus.REFUSED: "configuration or environment refused",
    ExitStatus.NETWORK_BLOCKED: "network connection blocked",
    ExitStatus.NOT_IMPLEMENTED: "command not available in this build",
    ExitStatus.INTERNAL_ERROR: "internal error, export blocked",
    ExitStatus.NOT_CONFIRMED: "human-only operation not confirmed",
    ExitStatus.INTERRUPTED: "interrupted by the user",
}


UNSUPPORTED_FILE = "unsupported file format"
FILE_RESTORED = "file restored, some codes to look at"
STUDY_ONLY = "study created, document not processed"
WINDOW_OPENED = "new study opened in the window, document not processed"
"""Logged when Neutralise hands over to the window of Secretum.app (FR-85)."""

SPECIFIC_DESCRIPTIONS = frozenset({UNSUPPORTED_FILE, FILE_RESTORED, STUDY_ONLY})
"""Shown and logged instead of the description of the status, where it would mislead:
fixed text too, never data (SR-04)."""


RESULT_SHOWN = "secretum: nothing more to show"
"""Last line of the error output with ``--dialog``, once the person has seen the result
in an alert or has cancelled: the Quick Action then shows no other message (FR-81)."""


def help_table() -> str:
    """Return the exit statuses as lines for ``--help``."""
    return "\n".join(f"  {int(status):>3}  {DESCRIPTIONS[status]}" for status in ExitStatus)
