# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Notice of use (FR-63)."""

import io
from pathlib import Path

import pytest

from secretum.cli import main
from secretum.notice import NOTICE, notice_text, select_language

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run(argv: list[str], environ: dict[str, str], tmp_path: Path) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(argv, environ=environ, home=tmp_path, stdout=out, stderr=err)
    return status, out.getvalue(), err.getvalue()


@pytest.mark.req("FR-63")
@pytest.mark.parametrize(
    "argv",
    [[], ["--help"], ["--version"], ["check", "--help"], ["purge", "--run", "x", "--json"]],
)
def test_notice_shown_at_every_launch(argv: list[str], tmp_path: Path) -> None:
    _, out, err = _run(argv, {"LANG": "en_GB.UTF-8"}, tmp_path)
    assert NOTICE["en"] in err
    # The notice goes to the standard error, so that --json output stays parseable.
    assert NOTICE["en"] not in out


@pytest.mark.req("FR-63")
def test_notice_in_french_for_a_french_locale(tmp_path: Path) -> None:
    _, _, err = _run(["--version"], {"LANG": "fr_FR.UTF-8"}, tmp_path)
    assert NOTICE["fr"] in err


@pytest.mark.req("FR-63")
@pytest.mark.parametrize(
    ("environ", "language"),
    [
        ({}, "en"),
        ({"LANG": "fr_FR.UTF-8"}, "fr"),
        ({"LANG": "fr_FR.UTF-8", "LC_ALL": "en_US.UTF-8"}, "en"),
        ({"LANG": "en_GB.UTF-8", "LC_MESSAGES": "fr_CA"}, "fr"),
        ({"LC_ALL": "", "LANG": "fr_BE"}, "fr"),
        ({"LANG": "C"}, "en"),
    ],
)
def test_language_follows_the_locale(environ: dict[str, str], language: str) -> None:
    assert select_language(environ) == language


@pytest.mark.req("FR-63")
def test_notice_covers_the_four_points() -> None:
    english = NOTICE["en"]
    assert "helps detect" in english
    assert "neither completeness nor anonymisation" in english
    assert "does not replace human review" in english
    assert "remains responsible" in english
    assert notice_text("en").endswith(english)


@pytest.mark.req("FR-63")
@pytest.mark.parametrize(
    "document", ["README.md", "docs/user-guide/README.md"], ids=["readme", "user-guide"]
)
def test_same_notice_in_readme_and_user_guide(document: str) -> None:
    text = " ".join((REPO_ROOT / document).read_text(encoding="utf-8").split())
    assert NOTICE["en"] in text
    assert NOTICE["fr"] in text
