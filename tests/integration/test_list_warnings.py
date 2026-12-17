# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""A term in both a denylist and an allowlist is reported (FR-05, FR-16, anomaly #42)."""

import io
from pathlib import Path

import pytest

from secretum.cli import main
from secretum.exitcodes import ExitStatus
from tests.integration.test_neutralise_command import (  # noqa: F401
    Terminal,
    home,
    run_folder,
)
from tests.unit.test_cli import FakeHost

TERM = "tirvoplatide"


def _shown(argv: list[str], home: Path, stdin: io.StringIO | None = None) -> tuple[int, str]:  # noqa: F811
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv,
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=FakeHost(),
        stdout=out,
        stderr=err,
        stdin=io.StringIO() if stdin is None else stdin,
    )
    return status, out.getvalue() + err.getvalue()


@pytest.mark.req("FR-05")
@pytest.mark.req("FR-16")
@pytest.mark.req("SR-04")
def test_a_term_in_both_lists_is_reported_without_the_term(home: Path) -> None:  # noqa: F811
    allowlist = home / "IA/Secretum/STUDY-99/allowlist.txt"
    allowlist.write_text(allowlist.read_text(encoding="utf-8") + f"\n{TERM}\n", encoding="utf-8")
    source = home / "IA/Confidentiel/ae-narrative.txt"
    status, shown = _shown(["neutralise", "--study", "STUDY-99", str(source)], home)
    assert status == ExitStatus.OK, shown
    assert "Warning: STUDY-99/denylist.txt, line" in shown and "denylist wins" in shown
    run_id = run_folder(home).name
    status, shown = _shown(["neutralise", "--run", run_id], home, Terminal(run_id + "\n"))
    assert status == ExitStatus.OK, shown
    assert "Warning: STUDY-99/denylist.txt, line" in shown
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    assert "- Warning: STUDY-99/denylist.txt, line" in report
    status, shown_check = _shown(["check", "--study", "STUDY-99", str(source)], home)
    assert "Warning: STUDY-99/denylist.txt, line" in shown_check
    status, shown_run = _shown(["check", "--run", run_id], home)
    assert "Warning: STUDY-99/denylist.txt, line" in shown_run
    for text in (shown, shown_check, shown_run, report):
        assert TERM not in text.casefold()
