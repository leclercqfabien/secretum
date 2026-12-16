# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Independence of the check (FR-41, risk R-06; SRS decision Q11).

The check shall find denylist terms with code written independently of the
replacement, and of the normalisation and matching of detection, so that one
defect cannot hide itself. These tests follow every import, directly or through
other Secretum modules:

- the whole check (``secretum.check``) shall not reach ``secretum.replace``;
- its independent denylist search (``secretum.check.denylist``, FR-41 (b)) shall
  not reach ``secretum.replace``, ``secretum.detect.matching`` or
  ``secretum.detect.normalise``. It receives the denylist terms as plain strings.
"""

import ast
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

PACKAGE = REPO_ROOT / "src" / "secretum"
FORBIDDEN = "secretum.replace"
INDEPENDENT_SEARCH = "secretum.check.denylist"
FORBIDDEN_FOR_SEARCH = ("secretum.replace", "secretum.detect.matching", "secretum.detect.normalise")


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
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(graph.get(current, set()))
        # Importing a.b.c also runs the __init__ of a and a.b. The parents of the
        # start module are left out: they are loaded, but not used by its code.
        parent = current.rpartition(".")[0]
        if parent and current != start:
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
        leaks = sorted(m for m in reached if m == FORBIDDEN or m.startswith(FORBIDDEN + "."))
        assert not leaks, f"{root} reaches {leaks}"


def _within(module: str, packages: tuple[str, ...]) -> bool:
    return any(module == p or module.startswith(p + ".") for p in packages)


@pytest.mark.req("FR-41")
def test_independent_denylist_search_shares_no_matching_code() -> None:
    graph = _graph()
    if not any(name == "secretum.check" or name.startswith("secretum.check.") for name in graph):
        pytest.skip("secretum.check is not written yet (batch 1, task 9)")
    assert INDEPENDENT_SEARCH in graph, f"FR-41 (b) search shall be in {INDEPENDENT_SEARCH}"
    reached = _reachable(graph, INDEPENDENT_SEARCH)
    leaks = sorted(m for m in reached if _within(m, FORBIDDEN_FOR_SEARCH))
    assert not leaks, f"{INDEPENDENT_SEARCH} reaches {leaks}"


@pytest.mark.req("FR-41")
def test_the_import_graph_sees_known_imports() -> None:
    """Guard against a silent parser failure that would make the test above vacuous."""
    graph = _graph()
    assert "secretum.replace.mapping" in _reachable(graph, "secretum.replace.engine")
    assert "secretum.detect.normalise" in _reachable(graph, "secretum.detect.matching")
