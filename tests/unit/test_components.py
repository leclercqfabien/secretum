# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Every locked component is listed with its version and licence (TR-05, SR-09)."""

import re
import tomllib
from collections import defaultdict

import pytest

from tests.conftest import REPO_ROOT

COMPONENTS = REPO_ROOT / "docs" / "validation" / "components.md"
LOCK = REPO_ROOT / "uv.lock"
_ROW = re.compile(r"^\| ([A-Za-z0-9_.\-]+) \| ([^|]+) \| ([^|]+) \|", re.MULTILINE)
# GPL or AGPL in any spelling, but not LGPL (GPL preceded by a letter, as in "LGPL").
FORBIDDEN_LICENCE = re.compile(r"(?<![A-Za-z])A?GPL|GNU (?:Affero )?General Public", re.IGNORECASE)


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _listed() -> dict[str, list[tuple[str, str]]]:
    """Every row of components.md, by normalised name: (version, licence)."""
    rows: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for name, version, licence in _ROW.findall(COMPONENTS.read_text(encoding="utf-8")):
        rows[_key(name)].append((version.strip(), licence.strip()))
    return rows


def _locked() -> dict[str, set[str]]:
    """Every locked version, by normalised name (uv may lock several versions)."""
    lock = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    versions: dict[str, set[str]] = defaultdict(set)
    for package in lock["package"]:
        if package["name"] != "secretum":
            versions[_key(package["name"])].add(package["version"])
    return versions


@pytest.mark.req("TR-05")
def test_every_locked_package_is_listed_with_its_version() -> None:
    listed = _listed()
    problems = []
    for name, versions in sorted(_locked().items()):
        rows = {version for version, _ in listed.get(name, [])}
        if not rows:
            problems.append(f"{name}: not in components.md")
            continue
        if missing := versions - rows:
            problems.append(f"{name}: locked {sorted(missing)} not listed")
        if stale := rows - versions:
            problems.append(f"{name}: listed {sorted(stale)} not locked")
    assert not problems, problems


@pytest.mark.req("TR-05")
def test_no_listed_component_is_under_gpl_or_agpl() -> None:
    forbidden = [
        f"{name} ({licence})"
        for name, rows in _listed().items()
        for _, licence in rows
        if FORBIDDEN_LICENCE.search(licence)
    ]
    assert not forbidden


@pytest.mark.req("TR-05")
@pytest.mark.parametrize(
    ("licence", "forbidden"),
    [
        ("GPL-3.0-only", True),
        ("GPLv3", True),
        ("GPLv2+", True),
        ("AGPL-3.0-or-later", True),
        ("AGPLv3", True),
        ("GNU General Public License v3", True),
        ("GNU Affero General Public License", True),
        ("LGPL-LR", False),
        ("LGPL-3.0", False),
        ("GNU Lesser General Public License", False),
        ("MIT", False),
        ("MPL-2.0", False),
        ("Apache-2.0 OR BSD-2-Clause", False),
    ],
)
def test_licence_guard_spellings(licence: str, forbidden: bool) -> None:
    assert bool(FORBIDDEN_LICENCE.search(licence)) is forbidden


@pytest.mark.req("SR-09")
def test_the_build_tool_is_locked_with_its_hash() -> None:
    """An isolated build would take the build tool from outside the lock file."""
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    required = project["build-system"]["requires"]
    assert project["dependency-groups"]["build"] == required
    lock = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    packages = {package["name"]: package for package in lock["package"]}
    for requirement in required:
        name, version = requirement.split("==")
        assert packages[name]["version"] == version
        assert all(wheel["hash"].startswith("sha256:") for wheel in packages[name]["wheels"])
