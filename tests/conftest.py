# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Test configuration.

- The run-time network block (SR-08) is installed for the whole test session, so
  that no test can reach the network.
- Every ``@pytest.mark.req("XX-nn")`` must name a requirement of the SRS.
"""

import re
from pathlib import Path

import pytest

from secretum import netguard

REPO_ROOT = Path(__file__).resolve().parent.parent
SRS = REPO_ROOT / "docs" / "validation" / "SRS.md"
_REQUIREMENT_ROW = re.compile(r"^\| ((?:FR|TR|SR)-\d{2}) \|", re.MULTILINE)


def srs_requirement_ids() -> set[str]:
    return set(_REQUIREMENT_ROW.findall(SRS.read_text(encoding="utf-8")))


def pytest_configure(config: pytest.Config) -> None:
    netguard.install()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    known = srs_requirement_ids()
    for item in items:
        for mark in item.iter_markers("req"):
            for requirement in mark.args:
                if requirement not in known:
                    raise pytest.UsageError(
                        f"{item.nodeid}: requirement {requirement} is not in the SRS"
                    )
