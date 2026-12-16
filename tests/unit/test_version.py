# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""One version number, recorded in the changelog (change-control.md, section 5)."""

import re
import tomllib

import secretum
from tests.conftest import REPO_ROOT

_SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:rc\d+)?$")


def _project_version() -> str:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(pyproject["project"]["version"])


def test_package_and_project_versions_are_equal_and_semantic() -> None:
    assert secretum.__version__ == _project_version()
    assert _SEMVER.match(_project_version())


def test_changelog_has_a_dated_section_for_the_version() -> None:
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## [Unreleased]" in changelog
    heading = re.compile(
        rf"^## \[{re.escape(_project_version())}\] - \d{{4}}-\d{{2}}-\d{{2}}$", re.M
    )
    assert heading.search(changelog)
