# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Error paths of the run steps: every failure blocks the export (SR-11, FR-48)."""

import json
from pathlib import Path

import pytest

from secretum import runner
from secretum.config import Config, DataRootLayout
from secretum.environment import EnvironmentRefused
from secretum.exitcodes import ExitStatus
from secretum.review import ReviewError
from tests.integration.test_neutralise_command import (  # noqa: F401
    apply,
    home,
    outputs,
    prepare,
    run,
    run_folder,
)
from tests.integration.test_review_flow import NARRATIVE, _failed_run, _override

STUDY = "STUDY-99"


def _unreadable(self: Path) -> bytes:
    raise PermissionError("not readable")


@pytest.mark.req("SR-11")
def test_an_unreadable_source_is_refused(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Path, "read_bytes", _unreadable)
    status, summary, _ = run(["neutralise", "--study", STUDY, str(home / NARRATIVE)], home)
    assert status == ExitStatus.REFUSED and "cannot be read" in str(summary["message"])
    assert not (home / "IA/Secretum" / STUDY / "runs").exists() or not any(
        (home / "IA/Secretum" / STUDY / "runs").iterdir()
    )


@pytest.mark.req("SR-11")
def test_an_outputs_path_that_is_not_a_folder_is_refused(tmp_path: Path) -> None:
    outputs_path = tmp_path / "outputs"
    outputs_path.write_bytes(b"")
    with pytest.raises(EnvironmentRefused, match="cannot be written"):
        runner._export(b"data", outputs_path, "file.txt")


@pytest.mark.req("SR-11")
def test_an_unwritable_outputs_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(*args: object) -> None:
        raise PermissionError("read-only")

    monkeypatch.setattr(runner, "write_new_bytes", failing)
    with pytest.raises(EnvironmentRefused, match="cannot be written"):
        runner._export(b"data", tmp_path / "outputs", "file.txt")


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_a_review_file_that_cannot_be_written_leaves_no_copy(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(*args: object, **kwargs: object) -> None:
        raise ReviewError("the review file cannot be written in the outputs folder")

    monkeypatch.setattr(runner, "write_review", refused)
    status, summary, _ = run(["neutralise", "--study", STUDY, str(home / NARRATIVE)], home)
    assert status == ExitStatus.REFUSED and "review file" in str(summary["message"])
    assert not (run_folder(home) / "source").exists()


@pytest.mark.req("FR-40")
@pytest.mark.parametrize(
    "state",
    [
        [],
        {"stage": "review", "detection": [], "transformed_sha256": "", "check_passed": False},
        {
            "stage": "review",
            "detection": {"lists": 1},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": False,
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": 0,
            "check_passed": False,
            "overridden": False,
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": "no",
            "overridden": False,
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": None,
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": False,
            "local_codes": "{DATE_0001}",
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": False,
            "local_codes": [1],
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": False,
            "added_codes": "{DATE_0001}",
        },
        {
            "stage": "review",
            "detection": {},
            "transformed_sha256": "",
            "check_passed": False,
            "overridden": False,
            "property_codes": [1],
        },
    ],
)
def test_a_malformed_state_is_refused(home: Path, state: object) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    (run_folder(home) / "state.json").write_text(json.dumps(state), encoding="utf-8")
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "state" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("FR-40")
@pytest.mark.req("SR-11")
def test_a_missing_source_copy_is_refused(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    for copy in (run_folder(home) / "source").iterdir():
        copy.unlink()
    status, summary, _ = apply(run_id, home)
    assert status == ExitStatus.REFUSED and "copy of the source" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("FR-46")
@pytest.mark.req("SR-11")
def test_a_missing_transformed_file_is_never_overridden(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = _failed_run(home, monkeypatch)
    for path in run_folder(home).iterdir():
        if path.name.endswith(f".{run_id}.txt"):
            path.unlink()
    status, summary, _ = _override(run_id, "A justification long enough.", home)
    assert status == ExitStatus.REFUSED and "missing" in str(summary["message"])
    assert outputs(home) == []


@pytest.mark.req("FR-47")
def test_removing_an_absent_source_copy_does_nothing(tmp_path: Path) -> None:
    runner._remove_source_copy(tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("FR-45")
def test_check_of_an_unreadable_file_is_refused(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = DataRootLayout(home / "IA/Secretum")
    monkeypatch.setattr(Path, "read_bytes", _unreadable)
    with pytest.raises(EnvironmentRefused, match="cannot be read"):
        runner.check_path(home / NARRATIVE, STUDY, layout, ner=None)


@pytest.mark.req("FR-46")
@pytest.mark.parametrize("justification", ["too short", "x" * 501])
def test_override_refuses_a_justification_of_the_wrong_length(
    home: Path,  # noqa: F811
    justification: str,
) -> None:
    layout = DataRootLayout(home / "IA/Secretum")
    config = Config(home / "IA/Secretum", home / "IA/Confidentiel", home / "IA/Sortie")
    with pytest.raises(EnvironmentRefused, match="10 to 500"):
        runner.override_check("2027-01-12_R0042", justification, "user", config, layout)


@pytest.mark.req("FR-47")
def test_a_file_of_the_same_name_in_the_outputs_folder_is_never_replaced(tmp_path: Path) -> None:
    outputs_path = tmp_path / "outputs"
    outputs_path.mkdir()
    (outputs_path / "file.txt").write_bytes(b"kept")
    with pytest.raises(EnvironmentRefused, match="same name"):
        runner._export(b"data", outputs_path, "file.txt")
    assert (outputs_path / "file.txt").read_bytes() == b"kept"
