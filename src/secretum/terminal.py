# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Layout of the messages shown to a person in a terminal (FR-76).

A block has a title between two lines of dashes, then text wrapped at the width of
the terminal, on whole words: a path or a command is never cut. Only the layout is
decided here; callers keep the plain text when the stream is not a terminal
(scripts, agent skills, Quick Actions, tests).
"""

import os
import re
import textwrap
from typing import TextIO

__all__ = ["block", "is_terminal", "sentences", "terminal_width", "wrap"]

MAX_WIDTH = 88
"""Longer lines are hard to read, even in a wide window."""
MIN_WIDTH = 40
_RULE = 80
_INDENT = re.compile(r"\s*(?:- )?")


def is_terminal(stream: TextIO) -> bool:
    """True if *stream* is shown to a person in a terminal."""
    try:
        return stream.isatty()
    except (AttributeError, OSError, ValueError):
        return False


def terminal_width(stream: TextIO) -> int | None:
    """Width to wrap at, or None when the terminal does not give one."""
    try:
        columns = os.get_terminal_size(stream.fileno()).columns
    except (AttributeError, OSError, ValueError):
        return None
    return min(max(columns, MIN_WIDTH), MAX_WIDTH) if columns else None


def wrap(text: str, width: int | None) -> str:
    """Wrap each line of *text*; the next lines of a list item are aligned with it."""
    if width is None:
        return text
    lines: list[str] = []
    for line in text.splitlines():
        found = _INDENT.match(line)
        indent = " " * (found.end() if found else 0)
        lines += textwrap.wrap(
            line,
            width,
            subsequent_indent=indent,
            break_long_words=False,
            break_on_hyphens=False,
        ) or [""]
    return "\n".join(lines)


def sentences(text: str) -> str:
    """One sentence per line."""
    return re.sub(r"(?<=\.) (?=[A-Z])", "\n", text)


def alert_text(text: str) -> str:
    """*text* for a macOS alert: one short sentence per line, without the numbers of
    the requirements, which mean nothing to the person."""
    text = re.sub(r" \((?:[FST]R-\d+(?:, )?)+\)", "", text)
    parts = [part.strip() for part in text.replace("; ", "\n").split("\n")]
    lines = [
        # A file name or a command at the start keeps its spelling.
        (part[:1].upper() + part[1:] if re.match(r"[a-z]+[ ,:]", part) else part).rstrip(".") + "."
        for part in parts
        if part
    ]
    return sentences("\n".join(lines))


def block(title: str, text: str, width: int | None) -> str:
    """*title* between two lines of dashes, then *text*; a blank line before and after."""
    rule = "-" * (width or _RULE)
    return f"\n{rule}\n{wrap(title, width)}\n{rule}\n{wrap(text, width)}\n\n"
