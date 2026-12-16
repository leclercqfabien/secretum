# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Every locked component is listed with its version and licence (TR-05, SR-09)."""

import re
import tomllib

import pytest

from tests.conftest import REPO_ROOT

COMPONENTS = REPO_ROOT / "docs" / "validation" / "components.md"
LOCK = REPO_ROOT / "uv.lock"
_ROW = re.compile(r"^\| ([A-Za-z0-9_.\-]+) \| ([^|]+) \| ([^|]+) \|", re.MULTILINE)
# GPL or AGPL, but not LGPL (no word boundary inside "LGPL").
_FORBIDDEN_LICENCE = re.compile(r"\bA?GPL\b")


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _listed() -> dict[str, tuple[str, str]]:
    rows = _ROW.findall(COMPONENTS.read_text(encoding="utf-8"))
    return {_key(name): (version.strip(), licence.strip()) for name, version, licence in rows}


def _locked() -> dict[str, str]:
    lock = tomllib.loads(LOCK.read_text(encoding="utf-8"))
    return {
        _key(package["name"]): package["version"]
        for package in lock["package"]
        if package["name"] != "secretum"
    }


@pytest.mark.req("TR-05")
def test_every_locked_package_is_listed_with_its_version() -> None:
    listed = _listed()
    missing = sorted(name for name in _locked() if name not in listed)
    assert not missing, f"not in components.md: {missing}"
    wrong = sorted(
        f"{name} {version} (listed {listed[name][0]})"
        for name, version in _locked().items()
        if listed[name][0] != version
    )
    assert not wrong, f"version differs from uv.lock: {wrong}"


@pytest.mark.req("TR-05")
def test_no_listed_component_is_under_gpl_or_agpl() -> None:
    licences = {name: licence for name, (_, licence) in _listed().items()}
    assert not [n for n, lic in licences.items() if _FORBIDDEN_LICENCE.search(lic)]
