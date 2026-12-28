# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Fixtures of the independent acceptance tests (VMP section 6.2, control 4).

``study_host`` is one emulated user with the STUDY-99 lists and the lists of the
second fictitious study (ORTOLAN, a medical device investigation plan in the ISO 14155
layout). ``runs`` processes each fixture file once through the two steps of
``neutralise`` with every proposal accepted, and keeps what a user sees: the review
file rows, the command output, the exported file and the run folder.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from tests.acceptance.host import (
    CIP_FIXTURES,
    CIP_PATTERN,
    CIP_STUDY,
    FIXTURES,
    REAL_MACOS,
    STUDY,
    Host,
    Result,
)
from tests.acceptance.oracle import CIP_SOURCE, read_review


@dataclass
class ProcessedFile:
    """One fixture file taken through both steps, every proposal accepted."""

    name: str
    study: str
    run_id: str
    review: list[dict[str, object]]
    run_folder_after_first_step: set[str]
    second: Result
    exported: list[Path] = field(default_factory=list)
    transformed: Path | None = None


_HERE = Path(__file__).resolve().parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Mark every test of this folder ``acceptance``: CI runs them in their own job."""
    for item in items:
        if _HERE in Path(str(item.path)).resolve().parents:
            item.add_marker(pytest.mark.acceptance)


@pytest.fixture
def host(tmp_path: Path) -> Host:
    """A fresh user with the STUDY-99 lists."""
    new = Host(tmp_path)
    new.install_study()
    return new


@pytest.fixture(scope="session")
def study_host(tmp_path_factory: pytest.TempPathFactory) -> Host:
    new = Host(tmp_path_factory.mktemp("acceptance"))
    new.install_study()
    new.install_study(CIP_STUDY, lists=CIP_FIXTURES / "lists", pattern=CIP_PATTERN)
    return new


class Runs:
    def __init__(self, host: Host) -> None:
        self.host = host
        self._done: dict[str, ProcessedFile] = {}

    def __getitem__(self, name: str) -> ProcessedFile:
        if name not in self._done:
            if REAL_MACOS:
                pytest.skip("needs the person's macOS authentication: run by hand during OQ")
            cip = name == CIP_SOURCE.name
            study = CIP_STUDY if cip else STUDY
            source = self.host.add_source(CIP_SOURCE if cip else FIXTURES / "source" / name)
            run_id = self.host.first_step(source, study)
            folder = self.host.run_dir(run_id, study)
            review = read_review(folder / "review.xlsx")
            listing = {str(p.relative_to(folder)) for p in folder.rglob("*")}
            second = self.host.second_step(run_id)
            exported = self.host.outputs_of(run_id)
            # After a failed check, the transformed file stays in the run folder
            # (FR-47): the replacement itself is still measured on it.
            kept = [p for p in folder.iterdir() if p.is_file() and run_id in p.name]
            self._done[name] = ProcessedFile(
                name,
                study,
                run_id,
                review,
                listing,
                second,
                exported,
                (exported or kept or [None])[0],
            )
        return self._done[name]


@pytest.fixture(scope="session")
def runs(study_host: Host) -> Runs:
    return Runs(study_host)
