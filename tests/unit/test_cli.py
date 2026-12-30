# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Command line: help (FR-65), exit statuses and JSON summary (FR-48)."""

import argparse
import io
import json
import re
from pathlib import Path

import pytest

from secretum import cli
from secretum.cli import build_parser, main
from secretum.exitcodes import DESCRIPTIONS, ExitStatus

REPO_ROOT = Path(__file__).resolve().parents[2]
COMMANDS = ["propose", "neutralise", "check", "restore", "purge", "new-study", "window"]


class FakeHost:
    def __init__(
        self, encrypted: bool = True, synchronised: bool = False, authenticated: bool = True
    ) -> None:
        self.encrypted = encrypted
        self.synchronised = synchronised
        self.authenticated = authenticated
        self.reasons: list[str] = []

    def disk_encryption_enabled(self) -> bool:
        return self.encrypted

    def is_cloud_synchronised(self, path: Path) -> bool:
        return self.synchronised

    def authenticate_user(self, reason: str) -> bool:
        self.reasons.append(reason)
        return self.authenticated


def run(argv: list[str], tmp_path: Path, host: FakeHost | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(
        argv,
        environ={"LANG": "en_GB.UTF-8"},
        home=tmp_path,
        host=host or FakeHost(),
        stdout=out,
        stderr=err,
    )
    return status, out.getvalue(), err.getvalue()


def _subparsers(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


@pytest.mark.req("FR-65")
def test_main_help_lists_every_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    status, _, _ = run(["--help"], tmp_path)
    help_text = capsys.readouterr().out
    assert status == 0
    for command in COMMANDS:
        assert re.search(rf"^\s+{command}\s+\S", help_text, re.MULTILINE), command


@pytest.mark.req("FR-65")
@pytest.mark.parametrize("command", COMMANDS)
def test_command_help_describes_every_option(
    command: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, _, _ = run([command, "--help"], tmp_path)
    help_text = capsys.readouterr().out
    assert status == 0
    subparser = _subparsers(build_parser())[command]
    assert subparser.description
    for action in subparser._actions:
        assert action.help and action.help != argparse.SUPPRESS, action.dest
        for option in action.option_strings:
            assert option in help_text
        if not action.option_strings:
            assert (action.metavar or action.dest) in help_text


@pytest.mark.req("FR-65")
def test_every_command_has_a_summary() -> None:
    parser = build_parser()
    assert set(_subparsers(parser)) == set(COMMANDS)
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            assert all(choice.help for choice in action._choices_actions)


@pytest.mark.req("FR-48")
def test_exit_statuses_are_distinct_and_documented() -> None:
    values = [int(status) for status in ExitStatus]
    assert len(values) == len(set(values))
    assert set(DESCRIPTIONS) == set(ExitStatus)
    guide = (REPO_ROOT / "docs" / "user-guide" / "command-line.md").read_text(encoding="utf-8")
    for status in ExitStatus:
        assert re.search(rf"^\| {int(status)} \| `{status.name}` \|", guide, re.MULTILINE), status


@pytest.mark.req("FR-48")
def test_exit_statuses_in_help(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run(["--help"], tmp_path)
    help_text = capsys.readouterr().out
    for status in ExitStatus:
        assert DESCRIPTIONS[status] in help_text


@pytest.mark.req("FR-48")
def test_no_command_is_a_usage_error(tmp_path: Path) -> None:
    status, _, _ = run([], tmp_path)
    assert status == ExitStatus.USAGE


NOT_YET = ["propose"]


@pytest.mark.req("FR-48")
@pytest.mark.parametrize("command", ["neutralise", "check", "restore"])
def test_missing_study_or_file_is_a_usage_error(command: str, tmp_path: Path) -> None:
    status, out, _ = run([command, "--json"], tmp_path)
    assert status == ExitStatus.USAGE
    assert json.loads(out)["status"] == "usage"


@pytest.mark.req("FR-48")
@pytest.mark.parametrize("command", NOT_YET)
def test_json_summary(command: str, tmp_path: Path) -> None:
    status, out, _ = run([command, "--json"], tmp_path)
    assert status == ExitStatus.NOT_IMPLEMENTED
    summary = json.loads(out)
    assert summary == {
        "secretum_version": summary["secretum_version"],
        "command": command,
        "exit_status": int(ExitStatus.NOT_IMPLEMENTED),
        "status": "not_implemented",
        "description": DESCRIPTIONS[ExitStatus.NOT_IMPLEMENTED],
        "message": summary["message"],
    }


@pytest.mark.req("FR-48")
@pytest.mark.req("SR-04")
@pytest.mark.parametrize(
    "argv",
    [
        ["check", "--json", "VLM-2817-202_Velmorance.docx"],
        ["neutralise", "--json", "--study", "STUDY-99", "Clinique des Tilleuls.docx"],
        ["check", "--bogus", "Velmorance.docx"],
        ["Velmorance"],
    ],
)
@pytest.mark.parametrize("encrypted", [True, False])
def test_messages_never_echo_arguments(argv: list[str], encrypted: bool, tmp_path: Path) -> None:
    _, out, err = run(argv, tmp_path, FakeHost(encrypted=encrypted))
    for text in (out, err):
        assert "Velmorance" not in text
        assert "VLM-2817" not in text
        assert "Tilleuls" not in text


@pytest.mark.req("FR-48")
@pytest.mark.req("SR-11")
def test_unexpected_error_is_reported_without_its_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(_args: argparse.Namespace, _context: cli.Context) -> cli.CommandResult:
        raise ValueError("Velmorance Pharma")

    monkeypatch.setitem(cli.HANDLERS, "check", explode)
    status, out, err = run(["check", "--json", "x.docx"], tmp_path)
    assert status == ExitStatus.INTERNAL_ERROR
    assert json.loads(out)["status"] == "internal_error"
    assert "Velmorance" not in out + err
    assert "ValueError" in err


@pytest.mark.req("FR-48")
@pytest.mark.req("SR-08")
def test_swallowed_network_attempt_still_fails_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket

    def sneaky(_args: argparse.Namespace, _context: cli.Context) -> cli.CommandResult:
        try:
            socket.getaddrinfo("publicsuffix.org", 443)
        except OSError:
            pass
        return cli.CommandResult(ExitStatus.OK, "done")

    monkeypatch.setitem(cli.HANDLERS, "check", sneaky)
    status, out, _ = run(["check", "--json", "x.docx"], tmp_path)
    assert status == ExitStatus.NETWORK_BLOCKED
    assert json.loads(out)["status"] == "network_blocked"


@pytest.mark.req("SR-02")
def test_command_refused_without_filevault(tmp_path: Path) -> None:
    status, out, _ = run(["check", "--json", "x.docx"], tmp_path, FakeHost(encrypted=False))
    assert status == ExitStatus.REFUSED
    assert "FileVault" in json.loads(out)["message"]
    assert not (tmp_path / "IA").exists()


@pytest.mark.req("SR-03")
def test_command_refused_when_data_root_is_synchronised(tmp_path: Path) -> None:
    status, _, err = run(["check", "x.docx"], tmp_path, FakeHost(synchronised=True))
    assert status == ExitStatus.REFUSED
    assert "iCloud" in err
    assert not (tmp_path / "IA").exists()


@pytest.mark.req("TR-08")
def test_command_creates_the_default_data_root(tmp_path: Path) -> None:
    status, _, _ = run(["restore", "x.docx"], tmp_path)
    assert status == ExitStatus.USAGE  # no --run
    for folder in ("IA/Secretum", "IA/Secretum/common", "IA/Secretum/logs"):
        assert (tmp_path / folder).is_dir()
    assert (tmp_path / "IA/Secretum").stat().st_mode & 0o777 == 0o700
