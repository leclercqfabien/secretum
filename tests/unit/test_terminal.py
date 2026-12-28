# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Messages shown to a person in a terminal (FR-76)."""

import fcntl
import io
import os
import pty
import struct
import termios
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO

import pytest

from secretum import auth
from secretum.cli import main
from secretum.notice import NOTICE
from secretum.terminal import block, is_terminal, sentences, terminal_width, wrap
from tests.unit.test_cli import FakeHost


class Screen(io.StringIO):
    """A terminal that does not give its width."""

    def isatty(self) -> bool:
        return True


@pytest.fixture
def screen() -> Iterator[TextIO]:
    primary, secondary = pty.openpty()
    with os.fdopen(secondary, "w") as stream:
        yield stream
    os.close(primary)


@pytest.mark.req("FR-76")
@pytest.mark.parametrize(("columns", "width"), [(60, 60), (200, 88), (10, 40), (0, None)])
def test_width_of_a_terminal(screen: TextIO, columns: int, width: int | None) -> None:
    fcntl.ioctl(screen, termios.TIOCSWINSZ, struct.pack("HHHH", 24, columns, 0, 0))
    assert is_terminal(screen)
    assert terminal_width(screen) == width


@pytest.mark.req("FR-76")
def test_a_stream_that_is_not_a_terminal(tmp_path: Path) -> None:
    assert not is_terminal(io.StringIO())
    assert terminal_width(io.StringIO()) is None
    closed = (tmp_path / "x").open("w")
    closed.close()
    assert not is_terminal(closed)


@pytest.mark.req("FR-76")
def test_text_is_wrapped_on_whole_words() -> None:
    path = "/a/very/long/path/that-is-not-cut/anywhere/whatever-its-length"
    text = f"- one two three four five six\n\nsee {path} now"
    assert wrap(text, 16) == f"- one two three\n  four five six\n\nsee\n{path}\nnow"
    assert wrap(text, None) == text


@pytest.mark.req("FR-76")
def test_a_block_has_its_title_between_two_lines() -> None:
    assert block("Title", "One. Two.", 40) == f"\n{'-' * 40}\nTitle\n{'-' * 40}\nOne. Two.\n\n"
    assert sentences("One. Two (FR-1). Three 1.5.") == "One.\nTwo (FR-1).\nThree 1.5."


def _launch(tmp_path: Path, stream: io.StringIO, *argv: str) -> str:
    main(
        list(argv),
        environ={"LANG": "fr_FR.UTF-8"},
        home=tmp_path,
        host=FakeHost(),
        stdout=io.StringIO(),
        stderr=stream,
        stdin=io.StringIO(),
    )
    return stream.getvalue()


@pytest.mark.req("FR-76")
@pytest.mark.req("FR-63")
def test_notice_and_result_are_blocks_in_a_terminal_and_plain_elsewhere(tmp_path: Path) -> None:
    shown = _launch(tmp_path, Screen(), "purge")
    rule = "-" * 72
    assert f"{rule}\nSecretum – Avertissement\n{rule}\nSecretum aide" in shown
    assert " ".join(shown.split()).count(NOTICE["fr"]) == 1
    assert f"{rule}\nsecretum purge – invalid command line\n{rule}\npurge needs --run\n" in shown
    plain = _launch(tmp_path, io.StringIO(), "purge")
    assert plain.splitlines()[1:] == ["secretum purge: purge needs --run"]


@pytest.mark.req("FR-76")
@pytest.mark.req("SR-07")
def test_a_confirmation_is_a_block_in_a_terminal() -> None:
    prompt = Screen()
    auth.confirm_human("purge", "R", ["- Detail"], stdin=Screen(), prompt=prompt, host=FakeHost())
    lines = prompt.getvalue().split("\n")
    assert lines[2] == "Secretum – Confirmation" and lines[5] == "- Detail"
