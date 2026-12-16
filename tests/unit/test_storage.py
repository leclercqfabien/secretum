# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Writing files whole or not at all (FR-47)."""

import errno
import os
from pathlib import Path

import pytest

import secretum.storage
from secretum.storage import write_new_bytes


@pytest.mark.req("FR-47")
def test_without_hard_links_the_file_is_still_written_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_link(*args: object, **kwargs: object) -> None:
        raise OSError(errno.EPERM, "hard links not supported")

    monkeypatch.setattr(secretum.storage.os, "link", no_link)
    write_new_bytes(tmp_path, "out.txt", b"data")
    assert (tmp_path / "out.txt").read_bytes() == b"data"
    assert [p.name for p in tmp_path.iterdir()] == ["out.txt"]
    assert (tmp_path / "out.txt").stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_new_bytes(tmp_path, "out.txt", b"other")
    assert os.listdir(tmp_path) == ["out.txt"]
