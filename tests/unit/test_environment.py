# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""FileVault, data root permissions (SR-02) and folder separation (SR-03)."""

import os
from pathlib import Path

import pytest

from secretum.config import Config
from secretum.environment import EnvironmentRefused, check_folder_layout, prepare


class FakeHost:
    def __init__(self, encrypted: bool = True, synchronised: frozenset[Path] = frozenset()):
        self.encrypted = encrypted
        self.synchronised = synchronised

    def disk_encryption_enabled(self) -> bool:
        return self.encrypted

    def is_cloud_synchronised(self, path: Path) -> bool:
        return path in self.synchronised


def config_in(base: Path) -> Config:
    return Config(
        data_root=base / "IA" / "Secretum",
        sources=base / "IA" / "Confidentiel",
        outputs=base / "IA" / "Sorties-IA",
    )


@pytest.mark.req("SR-02")
def test_refused_when_filevault_is_off(tmp_path: Path) -> None:
    with pytest.raises(EnvironmentRefused, match="FileVault"):
        prepare(config_in(tmp_path), FakeHost(encrypted=False))
    assert not (tmp_path / "IA").exists(), "nothing is created before the checks pass"


@pytest.mark.req("SR-02")
def test_data_root_created_with_mode_0700(tmp_path: Path) -> None:
    old_umask = os.umask(0o022)
    try:
        layout = prepare(config_in(tmp_path), FakeHost())
    finally:
        os.umask(old_umask)
    for folder in (layout.root, layout.common, layout.logs):
        assert folder.is_dir()
        assert folder.stat().st_mode & 0o777 == 0o700


@pytest.mark.req("SR-02")
def test_existing_private_data_root_is_accepted(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    prepare(config, FakeHost())
    prepare(config, FakeHost())


@pytest.mark.req("SR-02")
@pytest.mark.parametrize("mode", [0o755, 0o750, 0o701, 0o710, 0o777])
def test_data_root_open_to_others_is_refused(mode: int, tmp_path: Path) -> None:
    config = config_in(tmp_path)
    config.data_root.mkdir(parents=True)
    config.data_root.chmod(mode)
    with pytest.raises(EnvironmentRefused, match="chmod 700"):
        prepare(config, FakeHost())


@pytest.mark.req("SR-02")
def test_logs_folder_open_to_others_is_refused(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    prepare(config, FakeHost())
    (config.data_root / "logs").chmod(0o755)
    with pytest.raises(EnvironmentRefused, match="logs folder"):
        prepare(config, FakeHost())


@pytest.mark.req("SR-02")
def test_data_root_symlink_is_refused(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    config.data_root.parent.mkdir(parents=True)
    config.data_root.symlink_to(real)
    with pytest.raises(EnvironmentRefused, match="symbolic link"):
        prepare(config, FakeHost())


@pytest.mark.req("SR-02")
def test_data_root_file_is_refused(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    config.data_root.parent.mkdir(parents=True)
    config.data_root.write_text("not a folder", encoding="utf-8")
    with pytest.raises(EnvironmentRefused, match="not a folder"):
        prepare(config, FakeHost())


@pytest.mark.req("SR-03")
@pytest.mark.parametrize(
    ("data_root", "sources", "outputs"),
    [
        ("IA/Secretum", "IA/Secretum/sources", "IA/Out"),
        ("IA/Secretum", "IA/Sources", "IA/Secretum/out"),
        ("IA/Sources/Secretum", "IA/Sources", "IA/Out"),
        ("IA/Out/Secretum", "IA/Sources", "IA/Out"),
        ("IA/Secretum", "IA/Sources", "IA/Sources/out"),
        ("IA/Secretum", "IA/Sources", "IA/Secretum"),
        ("IA/Same", "IA/Same", "IA/Out"),
        ("IA/Secretum", "ia/secretum/sources", "IA/Out"),
        ("IA/Secretum", "IA/Sources/../Secretum/x", "IA/Out"),
    ],
)
def test_overlapping_folders_are_refused(
    data_root: str, sources: str, outputs: str, tmp_path: Path
) -> None:
    config = Config(tmp_path / data_root, tmp_path / sources, tmp_path / outputs)
    with pytest.raises(EnvironmentRefused, match="separate"):
        check_folder_layout(config, FakeHost())
    with pytest.raises(EnvironmentRefused):
        prepare(config, FakeHost())
    assert not (tmp_path / data_root).exists()


@pytest.mark.req("SR-03")
def test_overlap_through_a_symlink_is_refused(tmp_path: Path) -> None:
    (tmp_path / "IA" / "Secretum").mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "IA" / "Secretum")
    config = Config(tmp_path / "IA" / "Secretum", tmp_path / "link" / "src", tmp_path / "Out")
    with pytest.raises(EnvironmentRefused, match="separate"):
        check_folder_layout(config, FakeHost())


@pytest.mark.req("SR-03")
def test_sibling_folders_with_common_prefix_are_accepted(tmp_path: Path) -> None:
    config = Config(tmp_path / "IA/Secretum", tmp_path / "IA/Secretum-sources", tmp_path / "IA/S")
    check_folder_layout(config, FakeHost())


@pytest.mark.req("SR-03")
def test_synchronised_data_root_is_refused(tmp_path: Path) -> None:
    config = config_in(tmp_path)
    with pytest.raises(EnvironmentRefused, match="iCloud"):
        prepare(config, FakeHost(synchronised=frozenset({config.data_root})))
    assert not config.data_root.exists()
