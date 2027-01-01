# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The interface of the window is specified for every action (SRS, section 6.5)."""

import re

from secretum.window import ACTIONS
from tests.conftest import REPO_ROOT

INTERFACE = REPO_ROOT / "docs" / "validation" / "window-interface.md"


def test_every_action_is_specified() -> None:
    headings = re.findall(r"^### `([a-z]+)`", INTERFACE.read_text("utf-8"), re.MULTILINE)
    assert sorted(headings) == sorted(ACTIONS)
