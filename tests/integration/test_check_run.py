# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""``check --run``: the file of a run checked again (FR-45, decision of 16/12/2026)."""

import io
import json
from pathlib import Path

import pytest

from secretum import cli, runner
from secretum.cli import main
from secretum.exitcodes import ExitStatus
from secretum.replace.mapping import MappingTable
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
from tests.integration.test_review_flow import NARRATIVE, _decide, _failed_run, _FirstOnlyNer
from tests.unit.test_cli import FakeHost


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


@pytest.mark.req("FR-45")
@pytest.mark.req("SR-01")
def test_check_run_refuses_a_mapping_table_of_another_run(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # External review (Gemini) of PR #34: as restore does.
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    real = runner.load_mapping

    def other_run(path: Path, sha256: str) -> MappingTable:
        table = real(path, sha256)
        return MappingTable("2027-01-12_R0042", table.study, table.codes, table.categories)

    monkeypatch.setattr(runner, "load_mapping", other_run)
    status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "another run" in str(summary["message"])


@pytest.mark.req("FR-45")
def test_check_run_refuses_an_unreadable_outputs_folder(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    folder = home / "IA/Sorties-IA"
    real = Path.iterdir

    def refuse(self: Path):  # type: ignore[no-untyped-def]
        if self == folder:
            raise PermissionError("denied")
        return real(self)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "iterdir", refuse)
        status, summary, _ = _check_run(run_id, home)
    assert status == ExitStatus.REFUSED and "outputs folder cannot be read" in str(
        summary["message"]
    )


@pytest.mark.req("FR-45")
def test_only_the_run_id_added_at_export_is_removed_from_the_name(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # External review (Gemini) of PR #34: a source name may hold ".<run ID>" too.
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    run_id = run_folder(home).name
    (exported,) = outputs(home)
    odd = exported.with_name(f"notes.{run_id}_copy.{run_id}.txt")
    exported.rename(odd)
    names: list[str] = []
    real = runner.check_file

    def record(data: bytes, name: str, *args: object, **kwargs: object) -> object:
        names.append(name)
        return real(data, name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(runner, "check_file", record)
    assert _check_run(run_id, home)[0] == ExitStatus.OK
    assert names == [f"notes.{run_id}_copy.txt"]


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-04")
def test_the_check_reads_the_file_with_the_language_of_the_run(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = prepare(home / NARRATIVE, home)
    assert apply(run_id, home)[0] == ExitStatus.OK
    path = run_folder(home) / "state.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    assert state["language"] == "fr"

    def unexpected(*args: object) -> str:
        raise AssertionError("the language is known")

    with monkeypatch.context() as patch:
        patch.setattr(runner, "file_language", unexpected)
        assert _check_run(run_id, home)[0] == ExitStatus.OK
    # A run of an earlier version: the language is told from the file again.
    del state["language"]
    path.write_text(json.dumps(state), encoding="utf-8")
    assert _check_run(run_id, home)[0] == ExitStatus.OK


@pytest.mark.req("FR-45")
@pytest.mark.req("SR-04")
def test_text_output_lists_new_detections_without_values(home: Path) -> None:  # noqa: F811
    # External review (Gemini) of PR #34: the output without --json.
    run_id = prepare(home / NARRATIVE, home)
    _decide(run_folder(home), {"{DATE_0001}": "reject"}, [])
    assert apply(run_id, home)[0] == ExitStatus.OK
    mapping = json.loads((run_folder(home) / "mapping.json").read_text(encoding="utf-8"))
    out, err = io.StringIO(), io.StringIO()
    status = main(
        ["check", "--run", run_id],
        environ={"LANG": "en_GB.UTF-8"},
        home=home,
        host=FakeHost(),
        stdout=out,
        stderr=err,
        stdin=io.StringIO(),
    )
    assert status == ExitStatus.OK, err.getvalue()
    text = out.getvalue()
    assert "New detections, for information" in text
    assert "DATE" in text
    for item in mapping["codes"].values():
        assert item["value"] not in text + err.getvalue()


@pytest.mark.req("FR-45")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-49")
def test_a_value_found_only_after_the_decisions_is_counted_in_both_checks(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The reviewer rejects the longer span; the shorter one, hidden by it, is then
    # replaced where it is, but it was never accepted: elsewhere it is left.
    ner = _FirstOnlyNer(("; ", "sortie au domicile", "PERSON"), ("; ", "sortie", "LOCATION"))
    monkeypatch.setattr(cli, "_presidio", lambda: ner)
    run_id = prepare(home / NARRATIVE, home)
    _decide(run_folder(home), {"{PERSON_0001}": "reject"}, [])
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    mapping = json.loads((run_folder(home) / "mapping.json").read_text(encoding="utf-8"))
    (code,) = [c for c, item in mapping["codes"].items() if item["value"] == "sortie"]
    state = json.loads((run_folder(home) / "state.json").read_text(encoding="utf-8"))
    assert code in state["local_codes"] and "sortie" not in str(state)
    (exported,) = outputs(home)
    assert "date de sortie" in exported.read_text(encoding="utf-8")
    report = (run_folder(home) / "report.md").read_text(encoding="utf-8")
    assert "values replaced only where detected, left elsewhere: 1" in report
    assert _check_run(run_id, home)[0] == ExitStatus.OK


@pytest.mark.req("FR-40")
@pytest.mark.req("FR-41")
@pytest.mark.req("FR-45")
def test_an_added_term_fails_check_run_like_a_denylist_term(home: Path) -> None:  # noqa: F811
    allowlist = home / "IA/Secretum/STUDY-99/allowlist.txt"
    allowlist.write_text(allowlist.read_text(encoding="utf-8") + "\ndomicile\n", encoding="utf-8")
    source = home / "IA/Confidentiel/added.txt"
    source.write_text("Zorg Qx, retour au domicile.\n", encoding="utf-8")
    run_id = prepare(source, home)
    _decide(run_folder(home), {}, [("Qx", "PERSON"), ("domicile", "LOCATION")])
    status, _, err = apply(run_id, home)
    assert status == ExitStatus.OK, err
    state = json.loads((run_folder(home) / "state.json").read_text(encoding="utf-8"))
    assert len(state["added_codes"]) == 2 and state["local_codes"] == []
    assert _check_run(run_id, home)[0] == ExitStatus.OK
    (exported,) = outputs(home)
    clean = exported.read_text(encoding="utf-8")
    # A short term, then a term that the allowlist covers: both checks refuse them.
    for left in ("Qx", "domicile"):
        exported.write_text(f"{clean}{left}\n", encoding="utf-8")
        assert _check_run(run_id, home)[0] == ExitStatus.FINDINGS


@pytest.mark.req("FR-76")
def test_a_success_and_its_check_are_shown_in_a_terminal(home: Path) -> None:  # noqa: F811
    assert neutralise(home / NARRATIVE, home)[0] == ExitStatus.OK
    screens = (Terminal(), Terminal())
    status = main(
        ["check", "--run", run_folder(home).name],
        environ={},
        home=home,
        host=FakeHost(),
        stdout=screens[0],
        stderr=screens[1],
        stdin=io.StringIO(),
    )
    assert status == ExitStatus.OK
    assert "Check of the file\n---" in screens[0].getvalue()
    assert "secretum check – success\n---" in screens[1].getvalue()
    assert "outputs folder passed" in screens[1].getvalue()
