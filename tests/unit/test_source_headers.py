# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Source conventions (TR-07). ``ruff`` and ``mypy --strict`` run in the CI."""

import sys
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADER = "# SPDX-License-Identifier: EUPL-1.2\n# Copyright (c) Fabien Leclercq\n"
PYTHON_FILES = sorted(
    p
    for folder in ("src", "tests", "scripts")
    for p in (REPO_ROOT / folder).rglob("*.py")
    if "fixtures" not in p.parts
)


@pytest.mark.req("TR-07")
@pytest.mark.parametrize("path", PYTHON_FILES, ids=lambda p: str(p.relative_to(REPO_ROOT)))
def test_spdx_header(path: Path) -> None:
    assert path.read_text(encoding="utf-8").startswith(HEADER)


@pytest.mark.req("TR-07")
def test_python_version() -> None:
    assert sys.version_info >= (3, 12)
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["requires-python"] == ">=3.12"
    assert project["tool"]["mypy"]["strict"] is True
