# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The ``restore`` command on a run of the fictitious study STUDY-99 (FR-23, FR-26, FR-27)."""

import io
import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from secretum import runner
from secretum.config import Config, DataRootLayout
from secretum.exitcodes import ExitStatus
from secretum.io.docx import WordPackage
from secretum.io.xlsx import ExcelPackage
from secretum.replace.mapping import MappingTable
from secretum.restore import codes_in
from secretum.runlog import read_entries
from tests.integration.test_neutralise_command import (  # noqa: F401
    Terminal,
    home,
    neutralise,
    outputs,
    prepare,
    run,
    run_folder,
)
from tests.unit.test_cli import FakeHost

NARRATIVE = "IA/Confidentiel/ae-narrative.txt"
CODE = re.compile(r"\{[A-Z]+(?:_\d{2,4})?\}")


def _restore(
    run_id: str,
    returned: Path,
    home: Path,  # noqa: F811
    stdin: io.StringIO | None = None,
) -> tuple[int, dict[str, object], str]:
    return run(
        ["restore", "--run", run_id, str(returned)],
        home,
        Terminal() if stdin is None else stdin,
    )


def _exported_run(home: Path) -> tuple[str, Path]:  # noqa: F811
    status, _, err = neutralise(home / NARRATIVE, home)
    assert status == ExitStatus.OK, err
    run_id = run_folder(home).name
    (exported,) = outputs(home)
    returned = home / "Downloads" / exported.name.replace(".txt", ".returned.txt")
    returned.parent.mkdir()
    shutil.copy(exported, returned)
    return run_id, returned


def _restored(home: Path) -> list[Path]:  # noqa: F811
    folder = home / "IA/Confidentiel/restored"
    return sorted(folder.iterdir()) if folder.exists() else []


@pytest.mark.req("FR-23")
@pytest.mark.req("FR-26")
@pytest.mark.req("SR-13")
def test_returned_text_is_restored_to_the_source(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    status, summary, err = _restore(run_id, returned, home)
    assert status == ExitStatus.OK, err
    (restored,) = _restored(home)
    assert restored.name.endswith(f".restored-{run_id}.txt")
    assert restored.read_bytes() == (home / NARRATIVE).read_bytes()
    assert outputs(home) == [p for p in outputs(home) if ".restored-" not in p.name]
    assert "code(s) restored" in str(summary["message"])
    entry = read_entries(home / "IA/Secretum/logs")[-1]
    assert (entry.operation, entry.result, entry.run_id) == ("restore", "ok", run_id)


@pytest.mark.req("FR-23")
@pytest.mark.req("FR-27")
@pytest.mark.req("SR-04")
def test_anomalies_are_reported_by_code_only(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    text = returned.read_text(encoding="utf-8")
    codes = sorted(set(CODE.findall(text)))
    dropped, altered = codes[0], codes[1]
    text = text.replace(dropped, "").replace(altered, altered.strip("{}"))
    returned.write_text(text + "\n{SITE_99}\n", encoding="utf-8")
    status, summary, err = _restore(run_id, returned, home)
    assert status == ExitStatus.FINDINGS, err
    assert "file restored" in str(summary["message"]) and "to look at" in str(summary["message"])
    (report_path,) = run_folder(home).glob("restore-*.md")
    report = report_path.read_text(encoding="utf-8")
    assert f"`{dropped}`" in report and f"`{altered}`" in report and "`{SITE_99}`" in report
    restored = _restored(home)[0].read_text(encoding="utf-8")
    assert altered.strip("{}") in restored  # left as it is, never guessed
    mapping = json.loads((run_folder(home) / "mapping.json").read_text(encoding="utf-8"))
    log = (home / "IA/Secretum/logs/secretum.log").read_text(encoding="utf-8")
    for item in mapping["codes"].values():
        assert item["value"] not in report
        assert item["value"] not in str(summary) and item["value"] not in log


@pytest.mark.req("SR-07")
@pytest.mark.req("SR-06")
def test_restore_needs_a_person(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    assert _restore(run_id, returned, home, io.StringIO())[0] == ExitStatus.NOT_CONFIRMED
    refusing = FakeHost(authenticated=False)
    status, _, _ = run(["restore", "--run", run_id, str(returned)], home, Terminal(), refusing)
    assert status == ExitStatus.NOT_CONFIRMED
    assert _restored(home) == []


@pytest.mark.req("FR-23")
def test_restore_refuses_a_run_without_its_mapping(home: Path) -> None:  # noqa: F811
    run_id = prepare(home / NARRATIVE, home)
    returned = home / "returned.txt"
    returned.write_text("{SPONSOR}\n", encoding="utf-8")
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "not applied" in str(summary["message"])


@pytest.mark.req("FR-24")
def test_a_purged_run_cannot_be_restored(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    assert run(["purge", "--run", run_id], home, Terminal())[0] == ExitStatus.OK
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "purged" in str(summary["message"])


@pytest.mark.req("SR-01")
def test_a_changed_mapping_table_is_refused(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    path = run_folder(home) / "mapping.json"
    path.write_bytes(path.read_bytes().replace(b'"run_id"', b'"run_id" '))
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "changed since the run" in str(summary["message"])
    assert _restored(home) == []


@pytest.mark.req("FR-26")
def test_unsupported_or_missing_files_are_refused(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    docx = returned.with_suffix(".docx")
    docx.write_bytes(b"PK")
    status, summary, _ = _restore(run_id, docx, home)
    assert status == ExitStatus.REFUSED and "cannot be restored" in str(summary["message"])
    status, _, _ = _restore(run_id, home / "absent.txt", home)
    assert status == ExitStatus.REFUSED
    assert _restored(home) == []


@pytest.mark.req("SR-13")
def test_a_restored_file_is_never_replaced(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    assert _restore(run_id, returned, home)[0] == ExitStatus.OK
    first = _restored(home)[0].read_bytes()
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "already exists" in str(summary["message"])
    assert _restored(home)[0].read_bytes() == first


@pytest.mark.req("SR-13")
def test_a_restored_file_never_goes_to_the_outputs_folder(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    config = home / ".config/secretum/config.toml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text('sources = "~/IA/Sorties-IA/inner"\n', encoding="utf-8")
    status, _, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED
    assert not (home / "IA/Sorties-IA/inner/restored").exists()


@pytest.mark.req("FR-23")
def test_a_run_without_a_valid_state_is_not_restored(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    (run_folder(home) / "state.json").unlink()
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "not applied" in str(summary["message"])


@pytest.mark.req("SR-01")
def test_a_mapping_table_of_another_run_is_refused(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id, returned = _exported_run(home)
    real = runner.load_mapping

    def other_run(path: Path, sha256: str) -> MappingTable:
        table = real(path, sha256)
        return MappingTable("2027-01-12_R0042", table.study, table.codes, table.categories)

    monkeypatch.setattr(runner, "load_mapping", other_run)
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "another run" in str(summary["message"])


@pytest.mark.req("SR-11")
@pytest.mark.parametrize(
    ("error", "message"),
    [
        (ValueError("the returned file cannot be encoded"), "cannot be encoded"),
        (PermissionError("denied"), "cannot be read, or the restored folder"),
    ],
)
def test_restore_errors_are_refusals(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    message: str,
) -> None:
    run_id, returned = _exported_run(home)

    def failing(*args: object) -> None:
        raise error

    monkeypatch.setattr(runner, "restore_text_file", failing)
    status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and message in str(summary["message"])
    assert _restored(home) == []


@pytest.mark.req("FR-27")
def test_no_restored_file_is_left_without_its_report(
    home: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id, returned = _exported_run(home)

    def full(*args: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(runner, "atomic_write_bytes", full)
        status, summary, _ = _restore(run_id, returned, home)
    assert status == ExitStatus.REFUSED and "nothing was restored" in str(summary["message"])
    assert _restored(home) == []
    assert _restore(run_id, returned, home)[0] == ExitStatus.OK


@pytest.mark.req("FR-27")
def test_two_restores_in_the_same_second_keep_both_reports(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    second = returned.with_name("second.txt")
    second.write_bytes(returned.read_bytes())
    assert _restore(run_id, returned, home)[0] == ExitStatus.OK
    (first_report,) = run_folder(home).glob("restore-*.md")
    stamp = first_report.stem.removeprefix("restore-")
    when = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    outcome = runner.restore_run(
        run_id,
        second,
        _config(home),
        DataRootLayout(home / "IA/Secretum"),
        now=when,
    )
    assert outcome.report_name == f"restore-{stamp}-2.md"
    assert len(list(run_folder(home).glob("restore-*.md"))) == 2


def _config(home: Path) -> Config:  # noqa: F811
    return Config(home / "IA/Secretum", home / "IA/Confidentiel", home / "IA/Sorties-IA")


@pytest.mark.req("SR-06")
def test_the_returned_file_is_named_before_authentication(home: Path) -> None:  # noqa: F811
    run_id, returned = _exported_run(home)
    _, _, err = _restore(run_id, returned, home)
    assert f"- Returned file: {returned.name}" in err


@pytest.mark.req("FR-23")
@pytest.mark.req("FR-26")
@pytest.mark.req("FR-27")
@pytest.mark.req("SR-13")
@pytest.mark.parametrize("name", ["word-fragmentation-traps.docx", "site-list.xlsx"])
def test_a_returned_office_file_is_restored(name: str, home: Path) -> None:  # noqa: F811
    status, _, err = neutralise(home / "IA/Confidentiel" / name, home)
    assert status == ExitStatus.OK, err
    run_id = run_folder(home).name
    (exported,) = outputs(home)
    returned = home / "Downloads" / exported.name
    returned.parent.mkdir()
    shutil.copy(exported, returned)
    status, summary, err = _restore(run_id, returned, home)
    assert status == ExitStatus.OK, err
    assert "code(s) restored" in str(summary["message"])
    (restored,) = _restored(home)
    suffix = Path(name).suffix
    assert restored.name.endswith(f".restored-{run_id}{suffix}")
    package = (WordPackage if suffix == ".docx" else ExcelPackage)(restored.read_bytes())
    assert not [code for unit in package.units() for code in codes_in(unit.text)]
    assert restored.stat().st_mode & 0o777 == 0o600
    assert list(run_folder(home).glob("restore-*.md"))
