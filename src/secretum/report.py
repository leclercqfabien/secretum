# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Run report ``runs/<run ID>/report.md`` (FR-42).

The report gives the run ID, the SHA-256 of the source file and of the mapping
table, the versions of Secretum, its components, the spaCy models and the lists,
the replacements per category and detection method, the review decisions, the
check result and any override. It holds no original value (SR-04): only codes,
categories, method names, counts, hashes and versions.
"""

import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version

from secretum import __version__
from secretum.check import CheckResult, render_check
from secretum.detect.language import ENGLISH, FRENCH
from secretum.detect.matching import MIN_EVERYWHERE

__all__ = ["COMPONENTS", "ReviewCounts", "RunReport", "component_versions", "render_run_report"]

REPORT = "report.md"
_LANGUAGES = {FRENCH: "French", ENGLISH: "English"}

COMPONENTS = ("presidio-analyzer", "spacy", "lxml")
"""Installed components whose version goes into each report."""


def component_versions(model: str | None) -> dict[str, str]:
    """Versions of Python, Secretum, the components and the spaCy models in use."""
    versions = {"Python": sys.version.split()[0], "secretum": __version__}
    for name in COMPONENTS:
        try:
            versions[name] = version(name)
        except PackageNotFoundError:
            versions[name] = "not installed"
    versions["spaCy models"] = model or "not used"
    return versions


@dataclass(frozen=True)
class ReviewCounts:
    """Review decisions. Without a review file every detection counts as accepted."""

    accepted: int
    rejected: int = 0
    added: int = 0
    review_file: bool = False
    short_accepted: int = 0
    """Accepted values not searched elsewhere in the file (FR-40): too short, or a town
    whose name is also a common word."""


@dataclass(frozen=True)
class RunReport:
    run_id: str
    source_sha256: str
    mapping_sha256: str
    versions: Mapping[str, str]
    list_versions: Mapping[str, str]
    replacements: Mapping[tuple[str, str], int]
    review: ReviewCounts
    check: CheckResult
    export_allowed: bool
    override: str | None = None
    participant_pattern_defined: bool = True
    language: str = FRENCH
    """Main language of the document, which chose the language model (FR-04)."""
    french_places: bool = False
    """Whether French towns and hospitals were looked for (FR-82)."""
    list_warnings: tuple[str, ...] = ()
    """List warnings (FR-05, FR-16), located by list and line, never the term."""
    created: datetime = field(default_factory=lambda: datetime.now(UTC))


def render_run_report(report: RunReport) -> str:
    """The report in Markdown, without any original value."""
    when = report.created.astimezone(UTC).isoformat(timespec="seconds")
    lines = [
        "# Secretum run report",
        "",
        f"- Run ID: {report.run_id}",
        f"- Date (UTC): {when}",
        f"- Source file SHA-256: `{report.source_sha256}`",
        f"- Mapping table SHA-256: `{report.mapping_sha256}`",
        f"- Check: {'passed' if report.check.passed else 'FAILED'}",
        "- Export to the outputs folder: "
        + ("allowed by the check" if report.export_allowed else "blocked by the check"),
        f"- Override: {report.override or 'none'}",
        "- Participant number pattern: "
        + (
            "defined"
            if report.participant_pattern_defined
            else "NOT DEFINED: participant numbers were not detected (FR-67)"
        ),
        f"- Main language of the document: {_LANGUAGES[report.language]}",
        "- French towns and hospitals: "
        + (
            "looked for (FR-82)"
            if report.french_places
            else "NOT looked for: the study says that it has no site in France (FR-82)"
        ),
        "",
        "## Versions",
        "",
        "| Component | Version |",
        "| --- | --- |",
        *(f"| {name} | {value} |" for name, value in report.versions.items()),
        "",
        "## Lists",
        "",
    ]
    if report.list_versions:
        lines += ["| List | SHA-256 |", "| --- | --- |"]
        lines += [f"| {name} | `{sha}` |" for name, sha in sorted(report.list_versions.items())]
    else:
        lines.append("None.")
    lines += [f"- Warning: {warning}" for warning in report.list_warnings]
    lines += ["", "## Replacements per category and detection method", ""]
    if report.replacements:
        lines += ["| Category | Method | Count |", "| --- | --- | --- |"]
        lines += [
            f"| {category} | {method} | {count} |"
            for (category, method), count in sorted(report.replacements.items())
        ]
        lines.append(f"| Total | | {sum(report.replacements.values())} |")
    else:
        lines.append("None.")
    review = report.review
    lines += [
        "",
        "## Review decisions",
        "",
        f"- Accepted: {review.accepted}",
        f"- Rejected: {review.rejected}",
        f"- Added: {review.added}",
    ]
    if review.short_accepted:
        lines.append(
            f"- Accepted values replaced only where detected (fewer than"
            f" {MIN_EVERYWHERE} letters or digits, or a town whose name is also a common"
            f" word): {review.short_accepted}"
        )
    if not review.review_file:
        lines.append("- No review file in this build: every detection was accepted.")
    lines += ["", "## Check", "", "```", render_check(report.check), "```"]
    return "\n".join(lines) + "\n"
