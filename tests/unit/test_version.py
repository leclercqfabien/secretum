# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""One version number, recorded in the changelog (change-control.md, section 5)."""

import re
import tomllib
from datetime import date

import secretum
from tests.conftest import REPO_ROOT

# MAJOR.MINOR.PATCH, with the PEP 440 spellings bN for a beta and rcN for a release
# candidate (change-control.md, section 5).
_VERSION = re.compile(r"\d+\.\d+\.\d+(?:(?:b|rc)\d+)?")


def _project_version() -> str:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(pyproject["project"]["version"])


def test_package_and_project_versions_are_equal_and_well_formed() -> None:
    assert secretum.__version__ == _project_version()
    assert _VERSION.fullmatch(_project_version())


def test_version_spelling() -> None:
    for good in ("0.0.1", "1.0.0", "0.1.0b1", "1.0.0rc1", "12.3.40"):
        assert _VERSION.fullmatch(good), good
    for bad in ("1.0", "1.0.0-rc.1", "1.0.0a1", "1.0.0\n", "v1.0.0", "1.0.0.post1"):
        assert not _VERSION.fullmatch(bad), repr(bad)


def test_changelog_has_a_dated_section_for_the_version() -> None:
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    # The Unreleased heading stays, empty if need be, after a release (section 6, step 2).
    assert "## [Unreleased]" in changelog
    heading = re.compile(
        rf"^## \[{re.escape(_project_version())}\] - (\d{{4}}-\d{{2}}-\d{{2}})$", re.M
    )
    match = heading.search(changelog)
    assert match
    assert changelog.index("## [Unreleased]") < match.start()
    date.fromisoformat(match.group(1))
