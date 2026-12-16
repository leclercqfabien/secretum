# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Configurable folders and data root layout (TR-08)."""

from pathlib import Path

import pytest

from secretum.config import Config, ConfigError, DataRootLayout, load_config


@pytest.mark.req("TR-08")
def test_defaults(tmp_path: Path) -> None:
    config = load_config({}, tmp_path)
    assert config == Config(
        data_root=tmp_path / "IA" / "Secretum",
        sources=tmp_path / "IA" / "Confidentiel",
        outputs=tmp_path / "IA" / "Sorties-IA",
    )


@pytest.mark.req("TR-08")
def test_configuration_file(tmp_path: Path) -> None:
    config_file = tmp_path / ".config" / "secretum" / "config.toml"
    config_file.parent.mkdir(parents=True)
    config_file.write_text(
        'data_root = "~/Private/Secretum"\nsources = "/Volumes/Work/Sources"\n', encoding="utf-8"
    )
    config = load_config({}, tmp_path)
    assert config.data_root == tmp_path / "Private" / "Secretum"
    assert config.sources == Path("/Volumes/Work/Sources")
    assert config.outputs == tmp_path / "IA" / "Sorties-IA"


@pytest.mark.req("TR-08")
def test_environment_overrides_file(tmp_path: Path) -> None:
    config_file = tmp_path / "other.toml"
    config_file.write_text('outputs = "~/A"\n', encoding="utf-8")
    environ = {"SECRETUM_CONFIG": str(config_file), "SECRETUM_OUTPUTS": "~/B"}
    assert load_config(environ, tmp_path).outputs == tmp_path / "B"
    assert load_config({"SECRETUM_CONFIG": str(config_file)}, tmp_path).outputs == tmp_path / "A"


@pytest.mark.req("TR-08")
@pytest.mark.parametrize(
    "content",
    ['unknown = "x"\n', "data_root = 3\n", 'data_root = ""\n', "data_root = [\n"],
    ids=["unknown-key", "not-a-string", "empty", "invalid-toml"],
)
def test_invalid_configuration_file_is_refused(content: str, tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config({"SECRETUM_CONFIG": str(config_file)}, tmp_path)


@pytest.mark.req("TR-08")
def test_relative_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as error:
        load_config({"SECRETUM_DATA_ROOT": "relative/folder"}, tmp_path)
    assert "relative" not in str(error.value)


@pytest.mark.req("TR-08")
def test_layout_follows_appendix_b(tmp_path: Path) -> None:
    layout = DataRootLayout(tmp_path)
    assert layout.common == tmp_path / "common"
    assert layout.logs == tmp_path / "logs"
    assert layout.denylist() == tmp_path / "common" / "denylist.txt"
    assert layout.allowlist() == tmp_path / "common" / "allowlist.txt"
    assert layout.history() == tmp_path / "common" / "history"
    assert layout.denylist("STUDY-99") == tmp_path / "STUDY-99" / "denylist.txt"
    assert layout.allowlist("STUDY-99") == tmp_path / "STUDY-99" / "allowlist.txt"
    assert layout.proposals("STUDY-99") == tmp_path / "STUDY-99" / "proposals"
    assert layout.history("STUDY-99") == tmp_path / "STUDY-99" / "history"
    assert layout.run("STUDY-99", "2027-01-12_R0001") == (
        tmp_path / "STUDY-99" / "runs" / "2027-01-12_R0001"
    )


@pytest.mark.req("TR-08")
@pytest.mark.parametrize("study", ["../etc", "common", "logs", "", "a/b", ".hidden", "x" * 65])
def test_invalid_study_identifier(study: str, tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        DataRootLayout(tmp_path).study(study)


@pytest.mark.req("TR-08")
@pytest.mark.parametrize("run_id", ["R0001", "2027-01-12_R1", "../2027-01-12_R0001"])
def test_invalid_run_identifier(run_id: str, tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        DataRootLayout(tmp_path).run("STUDY-99", run_id)
