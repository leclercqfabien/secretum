# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Lists in the data root: loading, versions and history (FR-10, FR-11, FR-16)."""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from secretum.config import DataRootLayout
from secretum.detect.lists import ListError
from secretum.environment import EnvironmentRefused, ensure_private_dir
from secretum.liststore import load_lists, save_list
from tests.support.study99 import FIXTURE_ROOT

LISTS = FIXTURE_ROOT / "lists"
T1 = datetime(2027, 1, 12, 9, 30, tzinfo=UTC)
T2 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)


@pytest.fixture
def layout(tmp_path: Path) -> DataRootLayout:
    layout = DataRootLayout(tmp_path / "Secretum")
    for folder in (layout.root, layout.common, layout.study("STUDY-99")):
        ensure_private_dir(folder, "test folder")
    (layout.study("STUDY-99") / "denylist.txt").write_bytes((LISTS / "denylist.txt").read_bytes())
    (layout.study("STUDY-99") / "allowlist.txt").write_bytes((LISTS / "allowlist.txt").read_bytes())
    layout.allowlist().write_bytes((LISTS / "common-allowlist.txt").read_bytes())
    return layout


def _changes(history: Path) -> list[list[str]]:
    lines = (history / "changes.tsv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "date_utc\tuser\tlist\tprevious_sha256\tnew_sha256"
    return [line.split("\t") for line in lines[1:]]


@pytest.mark.req("FR-10")
@pytest.mark.req("FR-11")
def test_load_records_every_list_version(layout: DataRootLayout) -> None:
    loaded = load_lists(layout, "STUDY-99", user="tester", clock=lambda: T1)
    study_deny = (LISTS / "denylist.txt").read_bytes()
    assert loaded.versions == {
        "common/denylist.txt": "absent",
        "STUDY-99/denylist.txt": hashlib.sha256(study_deny).hexdigest(),
        "common/allowlist.txt": hashlib.sha256(layout.allowlist().read_bytes()).hexdigest(),
        "STUDY-99/allowlist.txt": hashlib.sha256(
            layout.allowlist("STUDY-99").read_bytes()
        ).hexdigest(),
    }
    assert len(loaded.denylist.entries) == 22
    rows = _changes(layout.history("STUDY-99"))
    assert [row[1:3] for row in rows] == [
        ["tester", "STUDY-99/denylist.txt"],
        ["tester", "STUDY-99/allowlist.txt"],
    ]
    assert rows[0][0] == T1.isoformat()
    assert rows[0][3] == "absent"


@pytest.mark.req("FR-11")
def test_reloading_the_same_version_adds_nothing(layout: DataRootLayout) -> None:
    load_lists(layout, "STUDY-99", user="tester", clock=lambda: T1)
    load_lists(layout, "STUDY-99", user="tester", clock=lambda: T2)
    assert len(_changes(layout.history("STUDY-99"))) == 2


@pytest.mark.req("FR-11")
def test_hand_edit_is_recorded_with_previous_version(layout: DataRootLayout) -> None:
    path = layout.denylist("STUDY-99")
    before = path.read_bytes()
    load_lists(layout, "STUDY-99", user="tester", clock=lambda: T1)
    path.write_bytes(before + "Hélène Vidal ; INVESTIGATOR ; {INVESTIGATOR_11}\n".encode())
    load_lists(layout, "STUDY-99", user="other", clock=lambda: T2)
    rows = [r for r in _changes(layout.history("STUDY-99")) if r[2] == "STUDY-99/denylist.txt"]
    assert rows[-1][1] == "other"
    assert rows[-1][3] == hashlib.sha256(before).hexdigest()
    snapshots = sorted(layout.history("STUDY-99").glob("denylist_*.txt"))
    assert [s.read_bytes() for s in snapshots] == [before, path.read_bytes()]
    for snapshot in snapshots:
        assert snapshot.stat().st_mode & 0o777 == 0o600
    assert layout.history("STUDY-99").stat().st_mode & 0o777 == 0o700


@pytest.mark.req("FR-11")
def test_save_list_keeps_the_previous_version(layout: DataRootLayout) -> None:
    path = layout.allowlist("STUDY-99")
    before = path.read_bytes()
    new = before + b"score de Rankin\n"
    version = save_list(
        path, "STUDY-99/allowlist.txt", new, is_denylist=False, user="tester", clock=lambda: T1
    )
    assert path.read_bytes() == new
    assert version == hashlib.sha256(new).hexdigest()
    assert path.stat().st_mode & 0o777 == 0o600
    rows = _changes(layout.history("STUDY-99"))
    assert [row[3:] for row in rows] == [
        ["absent", hashlib.sha256(before).hexdigest()],
        [hashlib.sha256(before).hexdigest(), version],
    ]


@pytest.mark.req("FR-16")
def test_save_list_refuses_an_invalid_list(layout: DataRootLayout) -> None:
    path = layout.denylist("STUDY-99")
    before = path.read_bytes()
    with pytest.raises(ListError):
        save_list(path, "d", before + b"X ; SITE ; {SITE_1}\n", is_denylist=True, user="t")
    assert path.read_bytes() == before
    assert not layout.history("STUDY-99").exists()


@pytest.mark.req("FR-16")
def test_invalid_list_stops_loading(layout: DataRootLayout) -> None:
    path = layout.denylist("STUDY-99")
    path.write_bytes(path.read_bytes() + b"Broken line\n")
    with pytest.raises(ListError, match=r"STUDY-99/denylist.txt, line \d+"):
        load_lists(layout, "STUDY-99", user="t")


@pytest.mark.req("FR-16")
def test_conflict_between_common_and_study_lists(layout: DataRootLayout) -> None:
    layout.denylist().write_bytes(b"Velmorance ; SPONSOR ; {SPONSOR_0002}\n")
    with pytest.raises(ListError, match="another code"):
        load_lists(layout, "STUDY-99", user="t")


@pytest.mark.req("FR-10")
def test_study_denylist_is_required(layout: DataRootLayout) -> None:
    layout.denylist("STUDY-99").unlink()
    with pytest.raises(ListError, match="not found"):
        load_lists(layout, "STUDY-99", user="t")


@pytest.mark.req("FR-11")
def test_history_folder_open_to_others_is_refused(layout: DataRootLayout) -> None:
    load_lists(layout, "STUDY-99", user="t")
    layout.history("STUDY-99").chmod(0o755)
    with pytest.raises(EnvironmentRefused):
        load_lists(layout, "STUDY-99", user="t")
