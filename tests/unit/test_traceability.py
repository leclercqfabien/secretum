# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Consistency of ``docs/validation/traceability.csv`` with the SRS and the tests.

Every test marked ``@pytest.mark.req("XX-nn")`` shall be listed on the row of that
requirement, and every listed test shall exist and carry that mark.
"""

import ast
import csv
from collections import defaultdict

from tests.conftest import REPO_ROOT, srs_requirement_ids

MATRIX = REPO_ROOT / "docs" / "validation" / "traceability.csv"
COLUMNS = ["requirement_id", "release", "source", "verification_method", "test_ids", "status"]


def _rows() -> list[dict[str, str]]:
    with MATRIX.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == COLUMNS
        return list(reader)


def _marked_tests() -> dict[str, set[str]]:
    """Requirement -> test node ids (without parameters), read from the test sources."""
    found: dict[str, set[str]] = defaultdict(set)
    for path in sorted((REPO_ROOT / "tests").rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        node_prefix = path.relative_to(REPO_ROOT).as_posix()
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
                continue
            for decorator in node.decorator_list:
                if (
                    isinstance(decorator, ast.Call)
                    and isinstance(decorator.func, ast.Attribute)
                    and decorator.func.attr == "req"
                ):
                    for argument in decorator.args:
                        assert isinstance(argument, ast.Constant)
                        found[str(argument.value)].add(f"{node_prefix}::{node.name}")
    return found


def test_matrix_lists_every_srs_requirement_once() -> None:
    ids = [row["requirement_id"] for row in _rows()]
    assert len(ids) == len(set(ids))
    assert set(ids) == srs_requirement_ids()


def test_matrix_matches_test_marks() -> None:
    marked = _marked_tests()
    for row in _rows():
        listed = {t for t in row["test_ids"].split(";") if t}
        requirement = row["requirement_id"]
        assert listed == marked.get(requirement, set()), requirement
        if listed:
            assert row["status"] != "not tested", requirement
