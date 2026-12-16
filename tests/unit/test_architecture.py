# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independence of the check (FR-41, risk R-06; SRS decision Q11).

The check shall find denylist terms with code written independently of the
replacement, and of the normalisation and matching of detection, so that one
defect cannot hide itself. These tests follow every import, directly or through
other Secretum modules:

- the whole check (``secretum.check``) shall not reach the replacement code, that
  is every module of ``secretum.replace`` except the code format
  (``secretum.replace.codes``, which detection also uses to read the lists). The
  new detection of FR-41 (a) may use ``secretum.detect``;
- its independent denylist search (``secretum.check.denylist``, FR-41 (b)) shall
  not reach the replacement code, ``secretum.detect.matching`` or
  ``secretum.detect.normalise``. It receives the denylist terms as plain strings.

The packages that contain the module under test (for example ``secretum.check``
for ``secretum.check.denylist``) are never followed: Python runs them, but the
module's own code does not use them.
"""

import ast
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

PACKAGE = REPO_ROOT / "src" / "secretum"
REPLACEMENT = "secretum.replace"
CODE_FORMAT = ("secretum.replace", "secretum.replace.codes")  # package init and code syntax
INDEPENDENT_SEARCH = "secretum.check.denylist"
MATCHING = ("secretum.detect.matching", "secretum.detect.normalise")


def _is_replacement_code(module: str) -> bool:
    return module.startswith(REPLACEMENT + ".") and module not in CODE_FORMAT


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(PACKAGE.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports(path: Path, module: str) -> set[str]:
    """Secretum modules imported by *path*, with relative imports resolved."""
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join([*anchor, base] if base else anchor)
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return {name for name in found if name == "secretum" or name.startswith("secretum.")}


def _graph() -> dict[str, set[str]]:
    modules = {_module_name(path): path for path in PACKAGE.rglob("*.py")}
    return {name: _imports(path, name) & set(modules) for name, path in modules.items()}


def _reachable(graph: dict[str, set[str]], start: str) -> set[str]:
    # The packages that contain *start* are never followed (see the module docstring).
    parts = start.split(".")
    seen: set[str] = {".".join(parts[:index]) for index in range(1, len(parts))}
    stack = [start]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(graph.get(current, set()))
        # Importing a.b.c also runs the __init__ of a and a.b.
        parent = current.rpartition(".")[0]
        if parent:
            stack.append(parent)
    return seen


@pytest.mark.req("FR-41")
def test_check_does_not_import_the_replacement_code() -> None:
    graph = _graph()
    roots = [
        name for name in graph if name == "secretum.check" or name.startswith("secretum.check.")
    ]
    if not roots:
        pytest.skip("secretum.check is not written yet (batch 1, task 9)")
    for root in roots:
        reached = _reachable(graph, root)
        leaks = sorted(m for m in reached if _is_replacement_code(m))
        assert not leaks, f"{root} reaches {leaks}"


@pytest.mark.req("FR-41")
def test_independent_denylist_search_shares_no_matching_code() -> None:
    graph = _graph()
    if not any(name == "secretum.check" or name.startswith("secretum.check.") for name in graph):
        pytest.skip("secretum.check is not written yet (batch 1, task 9)")
    assert INDEPENDENT_SEARCH in graph, f"FR-41 (b) search shall be in {INDEPENDENT_SEARCH}"
    reached = _reachable(graph, INDEPENDENT_SEARCH)
    leaks = sorted(m for m in reached if _is_replacement_code(m) or m in MATCHING)
    assert not leaks, f"{INDEPENDENT_SEARCH} reaches {leaks}"


@pytest.mark.req("FR-41")
def test_the_import_graph_sees_known_imports() -> None:
    """Guard against a silent parser failure that would make the test above vacuous."""
    graph = _graph()
    assert "secretum.replace.mapping" in _reachable(graph, "secretum.replace.engine")
    assert "secretum.detect.normalise" in _reachable(graph, "secretum.detect.matching")
