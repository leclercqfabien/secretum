# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``check --run``: the file of a run checked again (FR-45, decision of 16/12/2026)."""

import io
import json
from pathlib import Path

import pytest

from secretum.exitcodes import ExitStatus
from tests.integration.test_neutralise_command import (  # noqa: F401
    Terminal,
    apply,
    home,
    neutralise,
    outputs,
    prepare,
    run,
    run_folder,
)
from tests.integration.test_review_flow import NARRATIVE, _decide, _failed_run


def _check_run(run_id: str, home: Path) -> tuple[int, dict[str, object], str]:  # noqa: F811
    # No terminal: check --run is available to agents (SR-07).
    return run(["check", "--run", run_id], home, io.StringIO())


@pytest.mark.req("FR-45")
@pytest.mark.req("SR-07")
def test_the_exported_file_of_a_run_passes(home: Path) -> None:  # noqa: F811
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    status, summary, err = _check_run(run_id, home)
    assert status == ExitStatus.OK, err
    assert "outputs folder passed (denylist and run values only)" in str(summary["message"])
    assert summary["detections"] == []


@pytest.mark.req("FR-45")
@pytest.mark.req("SR-04")
def test_a_value_of_the_mapping_table_fails_the_check(home: Path) -> None:  # noqa: F811
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    mapping = json.loads((run_folder(home) / "mapping.json").read_text(encoding="utf-8"))
    value = next(item["value"] for item in mapping["codes"].values() if item["category"] == "SITE")
    (exported,) = outputs(home)
    exported.write_text(exported.read_text(encoding="utf-8") + f"\n{value}\n", encoding="utf-8")
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.FINDINGS
    assert "1 denylist finding(s)" in str(summary["message"])
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    assert value not in str(summary) and value not in log


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-40")
def test_values_rejected_in_the_review_are_for_information_only(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    _decide(run_folder(home), {"{DATE_0001}": "reject"}, [])
    assert apply(run_id, home)[0] == ExitStatus.OK
    status, summary, err = _check_run(run_id, home)
    assert status == ExitStatus.OK, err
    message = str(summary["message"])
    assert "passed (denylist and run values only)" in message and "to look at" in message
    detections = summary["detections"]
    assert isinstance(detections, list) and detections
    assert all(set(item) == {"category", "method", "where"} for item in detections)


@pytest.mark.req("FR-45")
def test_the_file_left_after_a_failed_check_is_checked(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    monkeypatch.undo()
    status, summary, err = _check_run(run_id, home)
    assert status in (ExitStatus.OK, ExitStatus.FINDINGS), err
    assert "in the run folder" in str(summary["message"])


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-24")
def test_check_run_refusals(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "not applied" in str(summary["message"])
    assert apply(run_id, home)[0] == ExitStatus.OK
    (exported,) = outputs(home)
    exported.unlink()
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "not found" in str(summary["message"])
    assert run(["purge", "--run", run_id], home, Terminal())[0] == ExitStatus.OK
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "check --study" in str(summary["message"])
    status, _, _ = run(["check", "--run", run_id, "--study", "STUDY-99"], home)
    assert status == ExitStatus.USAGE


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-24")
def test_check_run_refuses_a_run_without_state_or_with_a_changed_table(
    home: Path,  # noqa: F811
) -> None:
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    folder = run_folder(home)
    run_id = folder.name
    mapping = folder / "mapping.json"
    original = mapping.read_bytes()
    mapping.write_bytes(original + b" ")
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED
    mapping.write_bytes(original)
    (folder / "state.json").unlink()
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "not applied" in str(summary["message"])


@pytest.mark.req("FR-45")
def test_check_run_refuses_an_unreadable_file(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    (exported,) = outputs(home)
    real = Path.read_bytes

    def refuse(self: Path) -> bytes:
        if self == exported:
            raise OSError("unreadable")
        return real(self)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", refuse)
        status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "cannot be read" in str(summary["message"])
