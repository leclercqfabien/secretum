# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Acceptance: the command line (FR-48, FR-63, FR-65) and the environment checks
(SR-02, SR-03, TR-08), from the user guide."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from tests.acceptance.host import (
    FINDINGS,
    FIXTURES,
    OK,
    REAL_MACOS,
    REFUSED,
    REPO,
    STUDY,
    USAGE,
    Host,
)

COMMANDS = ["propose", "neutralise", "check", "restore", "purge"]
NOTICE_EN = "It guarantees neither completeness nor anonymisation"
NOTICE_FR = "Il ne garantit ni l'exhaustivité ni l'anonymisation"
STATUSES = ["0", "1", "2", "3", "4", "5", "6", "7", "130"]
# Options of each command, from the user guide (command line).
OPTIONS = {
    "propose": ["--study", "--validate", "--json"],
    "neutralise": ["--study", "--run", "--json"],
    "check": ["--study", "--run", "--override", "--json"],
    "restore": ["--run", "--json"],
    "purge": ["--run", "--json"],
}


@pytest.mark.req("FR-63")
@pytest.mark.parametrize(
    "args", [("--help",), ("--version",), *[(c, "--help") for c in COMMANDS], ("check",)]
)
def test_notice_is_shown_at_every_launch(host: Host, args: tuple[str, ...]) -> None:
    result = host.run(*args)
    assert NOTICE_EN in result.stderr, "the notice is on the standard error"
    assert NOTICE_EN not in result.stdout


@pytest.mark.req("FR-63")
def test_notice_is_in_french_for_a_french_locale(host: Host) -> None:
    result = host.run("--version", env={"LANG": "fr_FR.UTF-8", "LC_ALL": "fr_FR.UTF-8"})
    assert NOTICE_FR in result.stderr


@pytest.mark.req("FR-63")
def test_notice_is_in_the_readme_and_the_user_guide() -> None:
    for path in (REPO / "README.md", REPO / "docs" / "user-guide" / "README.md"):
        text = path.read_text("utf-8")
        assert NOTICE_EN in text and NOTICE_FR in text, path.name


@pytest.mark.req("FR-65")
@pytest.mark.req("FR-48")
def test_main_help_lists_every_command_and_exit_status(host: Host) -> None:
    result = host.run("--help")
    assert result.status == OK
    for command in COMMANDS:
        assert command in result.stdout
    for status in STATUSES:
        assert f"\n  {status:>3}  " in f"\n{result.stdout}" or f" {status}  " in result.stdout


@pytest.mark.req("FR-65")
@pytest.mark.parametrize("command", COMMANDS)
def test_command_help_describes_every_option(host: Host, command: str) -> None:
    result = host.run(command, "--help")
    assert result.status == OK
    for option in OPTIONS[command]:
        assert option in result.stdout, f"{command} --help describes {option}"


@pytest.mark.req("FR-48")
@pytest.mark.req("SR-04")
def test_invalid_command_line_is_status_2_and_echoes_nothing(host: Host) -> None:
    for args in (
        ("check", "--study", STUDY, "--no-such-option", "Velmorance Pharma"),
        ("no-such-command", "Velmorance Pharma"),
        (),
        ("neutralise", "Velmorance Pharma.docx"),
    ):
        result = host.run(*args)
        assert result.status == USAGE, args
        assert "Velmorance" not in result.output


@pytest.mark.req("FR-48")
def test_json_summary_has_the_documented_keys(host: Host) -> None:
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    summary = host.run("check", "--json", "--study", STUDY, source).summary
    assert set(summary) == {
        "secretum_version", "command", "exit_status", "status", "description", "message",
    }  # fmt: skip


# Environment ------------------------------------------------------------------------


@pytest.mark.req("SR-02")
@pytest.mark.skipif(REAL_MACOS, reason="FileVault cannot be turned off for a test")
def test_command_is_refused_when_filevault_is_off(host: Host) -> None:
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    result = host.run("neutralise", "--study", STUDY, source, env={"ACCEPTANCE_FILEVAULT": "off"})
    assert result.status == REFUSED
    assert host.run_ids() == set()


@pytest.mark.req("SR-02")
@pytest.mark.req("TR-08")
def test_data_root_is_created_private(tmp_path: Path) -> None:
    host = Host(tmp_path)
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    host.run("check", "--study", STUDY, source)
    assert host.data.is_dir()
    assert stat.S_IMODE(host.data.stat().st_mode) == 0o700


@pytest.mark.req("SR-02")
def test_data_root_open_to_others_is_refused(host: Host) -> None:
    host.data.chmod(0o755)
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    assert host.run("check", "--study", STUDY, source).status == REFUSED


@pytest.mark.req("SR-03")
@pytest.mark.parametrize(
    "layout", ["outputs in data root", "sources in outputs", "same folder", "iCloud Drive"]
)
def test_folders_that_are_not_separate_are_refused(host: Host, layout: str) -> None:
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    env = {
        "outputs in data root": {"SECRETUM_OUTPUTS": str(host.data / "out")},
        "sources in outputs": {"SECRETUM_SOURCES": str(host.outputs / "in")},
        "same folder": {"SECRETUM_OUTPUTS": str(host.sources)},
        "iCloud Drive": {
            "SECRETUM_DATA_ROOT": str(host.home / "Library" / "Mobile Documents" / "Secretum")
        },
    }[layout]
    result = host.run("check", "--study", STUDY, source, env=env)
    assert result.status == REFUSED, layout
    assert str(host.root) not in result.output, "the message names the setting, not the path"


@pytest.mark.req("TR-08")
def test_folders_can_be_set_in_the_configuration_file(tmp_path: Path) -> None:
    host = Host(tmp_path)
    host.folders_in_env = False
    host.data = tmp_path / "configured-data"
    host.config_file.parent.mkdir(parents=True)
    host.config_file.write_text(
        f'data_root = "{host.data}"\nsources = "{host.sources}"\noutputs = "{host.outputs}"\n',
        "utf-8",
    )
    host.install_study()
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    result = host.run("check", "--study", STUDY, source)
    assert result.status == FINDINGS, "the configured data root and its lists are used"
    assert (host.data / "logs" / "secretum.log").is_file()


@pytest.mark.req("TR-08")
@pytest.mark.parametrize("change", ["relative data root", "unknown key"])
def test_invalid_configuration_file_is_refused(host: Host, change: str) -> None:
    host.folders_in_env = False
    data = "relative/path" if change == "relative data root" else str(host.data)
    extra = 'unknown_key = "x"\n' if change == "unknown key" else ""
    host.config_file.parent.mkdir(parents=True)
    host.config_file.write_text(
        f'data_root = "{data}"\nsources = "{host.sources}"\noutputs = "{host.outputs}"\n{extra}',
        "utf-8",
    )
    source = host.add_source(FIXTURES / "source" / "ae-narrative.txt")
    assert host.run("check", "--study", STUDY, source).status == REFUSED
