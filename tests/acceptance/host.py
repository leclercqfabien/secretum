# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""A Mac for the acceptance tests: folders, lists and the ``secretum`` command.

The acceptance tests use only what a user of Secretum has: the command line, the
files it writes and the user guide. They never import Secretum. Each command runs in
its own process, with its own folders (sources, data root, outputs) and a home folder
of its own, so that no configuration of the machine is read.

Off macOS, the process sees an emulated macOS host (``emulation/``): FileVault on,
LocalAuthentication answering for the person at the Mac. On a real Mac, nothing is
emulated; the tests that need the person's authentication are skipped there, because
a real Touch ID dialog would open (they are run by hand during OQ).
"""

from __future__ import annotations

import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import openpyxl
import pytest

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "study99"
CIP_FIXTURES = REPO / "tests" / "fixtures" / "ortolan"
EMULATION = Path(__file__).resolve().parent / "emulation"
REAL_MACOS = sys.platform == "darwin"
TIMEOUT = 600

STUDY = "STUDY-99"
CIP_STUDY = "STUDY-98"  # second fictitious study, fixtures in ortolan/ (ORTOLAN)
CIP_PATTERN = "301-NN-NNN"
PARTICIPANT_PATTERN = "202-NN-NNN"
RUN_ID = re.compile(r"\b\d{4}-\d{2}-\d{2}_R\d{4}\b")

# Documented exit statuses (user guide, command line).
OK, FINDINGS, USAGE, REFUSED, NETWORK_BLOCKED = 0, 1, 2, 3, 4
NOT_IMPLEMENTED, INTERNAL_ERROR, NOT_CONFIRMED = 5, 6, 7

needs_emulated_person = pytest.mark.skipif(
    REAL_MACOS,
    reason="needs the person's macOS authentication: run by hand during OQ",
)


@dataclass
class Result:
    status: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return self.stdout + self.stderr

    @property
    def summary(self) -> dict[str, object]:
        """The one-line JSON summary printed with ``--json``."""
        lines = [line for line in self.stdout.splitlines() if line.strip().startswith("{")]
        assert len(lines) == 1, "expected exactly one JSON line on the standard output"
        value = json.loads(lines[0])
        assert isinstance(value, dict)
        return value


class Host:
    """Folders and environment of one emulated user."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.home = root / "home"
        self.data = root / "data"
        self.sources = root / "sources"
        self.outputs = root / "outputs"
        for folder in (self.home, self.sources, self.outputs):
            folder.mkdir(parents=True, exist_ok=True)
        self.extra_env: dict[str, str] = {}
        self.folders_in_env = True  # False: the folders come from the configuration file

    # Environment -----------------------------------------------------------------

    def env(self, **extra: str) -> dict[str, str]:
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("SECRETUM_", "ACCEPTANCE_", "LC_", "LANG"))
            and key not in {"PYTHONPATH", "HOME"}
        }
        env.update(
            HOME=str(self.home),
            LANG="C.UTF-8",
            LC_ALL="C.UTF-8",
            SECRETUM_CONFIG=str(self.config_file),
            PYTHONDONTWRITEBYTECODE="1",
        )
        if self.folders_in_env:
            env.update(
                SECRETUM_DATA_ROOT=str(self.data),
                SECRETUM_SOURCES=str(self.sources),
                SECRETUM_OUTPUTS=str(self.outputs),
            )
        if not REAL_MACOS:
            env["PYTHONPATH"] = str(EMULATION)
        env.update(self.extra_env)
        env.update(extra)
        return env

    @property
    def config_file(self) -> Path:
        return self.home / ".config" / "secretum" / "config.toml"

    # Commands --------------------------------------------------------------------

    def run(self, *args: str | Path, env: dict[str, str] | None = None) -> Result:
        """Run ``secretum`` as an agent or a script would: no terminal."""
        done = subprocess.run(
            [sys.executable, "-m", "secretum", *map(str, args)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=self.env(**(env or {})),
            timeout=TIMEOUT,
            check=False,
            cwd=self.root,
        )
        return Result(
            done.returncode,
            done.stdout.decode("utf-8", "replace"),
            done.stderr.decode("utf-8", "replace"),
        )

    def run_at_terminal(
        self, *args: str | Path, typed: str = "", env: dict[str, str] | None = None
    ) -> Result:
        """Run ``secretum`` at an interactive terminal, as the person at the Mac.

        ``typed`` is what the person types (each answer ends with a new line). The
        standard output and error share the terminal and are returned together.
        """
        primary, secondary = pty.openpty()
        process = subprocess.Popen(
            [sys.executable, "-m", "secretum", *map(str, args)],
            stdin=secondary,
            stdout=secondary,
            stderr=secondary,
            env=self.env(**(env or {})),
            cwd=self.root,
            start_new_session=True,
        )
        os.close(secondary)
        if typed:
            os.write(primary, typed.encode("utf-8"))
        chunks: list[bytes] = []
        deadline = time.monotonic() + TIMEOUT
        while (remaining := deadline - time.monotonic()) > 0:
            ready, _, _ = select.select([primary], [], [], remaining)
            if not ready:
                process.kill()  # silent until the deadline: stopped, the test fails
                break
            try:
                chunk = os.read(primary, 65536)
            except OSError:
                break
            if not chunk:
                break
            chunks.append(chunk)
        os.close(primary)
        status = process.wait(timeout=TIMEOUT)
        return Result(status, b"".join(chunks).decode("utf-8", "replace"), "")

    # Data ------------------------------------------------------------------------

    def study_dir(self, study: str = STUDY) -> Path:
        return self.data / study

    def run_dir(self, run_id: str, study: str = STUDY) -> Path:
        return self.study_dir(study) / "runs" / run_id

    def install_study(
        self,
        study: str = STUDY,
        lists: Path = FIXTURES / "lists",
        pattern: str | None = PARTICIPANT_PATTERN,
    ) -> None:
        """Write the lists and the study settings, as the user guide describes."""
        common = self.data / "common"
        folder = self.study_dir(study)
        for path in (self.data, common, folder):
            path.mkdir(parents=True, exist_ok=True)
            path.chmod(0o700)
        shutil.copyfile(FIXTURES / "lists" / "common-allowlist.txt", common / "allowlist.txt")
        shutil.copyfile(lists / "denylist.txt", folder / "denylist.txt")
        shutil.copyfile(lists / "allowlist.txt", folder / "allowlist.txt")
        if pattern is not None:
            (folder / "study.toml").write_text(
                f'participant_pattern = "{pattern}"\n', encoding="utf-8"
            )
        for path in (*common.iterdir(), *folder.iterdir()):
            if path.is_file():
                path.chmod(0o600)

    def add_source(self, source: Path, name: str | None = None) -> Path:
        target = self.sources / (name or source.name)
        shutil.copyfile(source, target)
        return target

    def run_ids(self, study: str = STUDY) -> set[str]:
        runs = self.study_dir(study) / "runs"
        return {path.name for path in runs.iterdir()} if runs.is_dir() else set()

    def first_step(self, source: Path, study: str = STUDY) -> str:
        """``neutralise --study``: detection and review file. Returns the new run ID."""
        before = self.run_ids(study)
        result = self.run("neutralise", "--json", "--study", study, source)
        assert result.status == OK, result.summary
        new = self.run_ids(study) - before
        assert len(new) == 1, "the first step shall create exactly one run"
        return new.pop()

    def second_step(self, run_id: str, decide_yellow: bool = True, **env: str) -> Result:
        """``neutralise --run``: apply the decisions, replace, check, export.

        As the person at the Mac, write ``accept`` first in every yellow decision cell
        that is still empty (FR-40: such rows need a decision, decision of 30/12/2026),
        unless ``decide_yellow`` is false. Other empty decisions stay empty (accepted)."""
        if decide_yellow:
            for review in self.data.glob(f"*/runs/{run_id}/review.xlsx"):
                accept_yellow_cells(review)
        return self.run_at_terminal("neutralise", "--run", run_id, env=env)

    def outputs_of(self, run_id: str) -> list[Path]:
        return sorted(path for path in self.outputs.iterdir() if run_id in path.name)

    def log_lines(self) -> list[dict[str, object]]:
        log = self.data / "logs" / "secretum.log"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text("utf-8").splitlines() if line]


def needs_decision(cell: object) -> bool:
    """A coloured (yellow) decision cell must be filled in (FR-40, user guide)."""
    fill = getattr(cell, "fill", None)
    return fill is not None and fill.fill_type is not None


def accept_yellow_cells(review: Path) -> int:
    """Write ``accept`` in the empty yellow decision cells of a review file, as a person
    in Numbers or Excel; return how many were filled in."""
    book = openpyxl.load_workbook(review)
    sheet = book["Review"]
    header = [cell.value for cell in sheet[1]]
    column = header.index("Decision") + 1
    filled = 0
    for row in range(2, sheet.max_row + 1):
        cell = sheet.cell(row, column)
        if cell.value is None and needs_decision(cell):
            cell.value = "accept"
            filled += 1
    if filled:
        book.save(review)
    return filled
