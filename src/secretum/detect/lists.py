# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Denylists and allowlists: format (FR-10) and validation (FR-16).

A denylist line holds ``term ; category ; code``, optionally followed by
``; variant | variant``. An allowlist line holds the term only. Lines starting with
``#`` and blank lines are ignored. Files are UTF-8.

Denylists are confidential documents: error messages give the list and the line
number, never the term.
"""

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from secretum.codes import CATEGORIES, code_category, is_valid_code
from secretum.detect.normalise import normalise_term

__all__ = [
    "Allowlist",
    "Denylist",
    "DenylistEntry",
    "ListError",
    "ListIssue",
    "combine",
    "parse_allowlist",
    "parse_denylist",
    "sha256_hex",
]


@dataclass(frozen=True)
class ListIssue:
    """A problem found in a list, located by list name and line, without the term."""

    list_name: str
    line: int
    reason: str

    def __str__(self) -> str:
        location = f"{self.list_name}, line {self.line}" if self.line else self.list_name
        return f"{location}: {self.reason}"


class ListError(Exception):
    """A list is refused (FR-16). The message quotes no term."""

    def __init__(self, issues: Sequence[ListIssue]) -> None:
        self.issues = tuple(issues)
        super().__init__("; ".join(str(issue) for issue in self.issues))


@dataclass(frozen=True)
class DenylistEntry:
    """One denylist line."""

    term: str
    category: str
    code: str
    variants: tuple[str, ...]
    list_name: str
    line: int

    @property
    def forms(self) -> tuple[str, ...]:
        """The term and its variants."""
        return (self.term, *self.variants)


@dataclass(frozen=True)
class Denylist:
    """Validated denylist entries, with the versions of the files they come from."""

    entries: tuple[DenylistEntry, ...]
    versions: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Allowlist:
    """Validated allowlist terms, with the versions of the files they come from."""

    terms: tuple[str, ...]
    versions: dict[str, str] = field(default_factory=dict)


def sha256_hex(data: bytes) -> str:
    """SHA-256 of a list file's bytes: its version (FR-11)."""
    return hashlib.sha256(data).hexdigest()


def _decode(data: bytes, list_name: str) -> list[str]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ListError([ListIssue(list_name, 0, "not valid UTF-8")]) from None
    return text.removeprefix("﻿").splitlines()


def _content_lines(lines: Iterable[str]) -> Iterable[tuple[int, str]]:
    for number, raw in enumerate(lines, start=1):
        text = raw.strip()
        if text and not text.startswith("#"):
            yield number, text


def parse_denylist(data: bytes, list_name: str) -> Denylist:
    """Parse and check the syntax of one denylist file."""
    issues: list[ListIssue] = []
    entries: list[DenylistEntry] = []
    for number, text in _content_lines(_decode(data, list_name)):
        fields = [part.strip() for part in text.split(";")]
        if len(fields) not in (3, 4):
            issues.append(ListIssue(list_name, number, "expected 'term ; category ; code'"))
            continue
        term, category, code = fields[:3]
        variants = tuple(v.strip() for v in fields[3].split("|")) if len(fields) == 4 else ()
        if not term or not normalise_term(term):
            issues.append(ListIssue(list_name, number, "empty term"))
            continue
        if any(not normalise_term(v) for v in variants):
            issues.append(ListIssue(list_name, number, "empty variant"))
            continue
        if category not in CATEGORIES:
            issues.append(ListIssue(list_name, number, "unknown category"))
            continue
        if not is_valid_code(code):
            issues.append(ListIssue(list_name, number, "code does not follow FR-21"))
            continue
        if code_category(code) != category:
            issues.append(ListIssue(list_name, number, "code category differs from category"))
            continue
        entries.append(DenylistEntry(term, category, code, variants, list_name, number))
    if issues:
        raise ListError(issues)
    return Denylist(tuple(entries), {list_name: sha256_hex(data)})


def parse_allowlist(data: bytes, list_name: str) -> Allowlist:
    """Parse one allowlist file."""
    issues: list[ListIssue] = []
    terms: list[str] = []
    for number, text in _content_lines(_decode(data, list_name)):
        if ";" in text:
            issues.append(ListIssue(list_name, number, "an allowlist line holds the term only"))
            continue
        terms.append(text)
    if issues:
        raise ListError(issues)
    return Allowlist(tuple(terms), {list_name: sha256_hex(data)})


def _check_denylist(entries: Sequence[DenylistEntry]) -> list[ListIssue]:
    """FR-16: one code on several lines, or one term with two codes.

    A code names one value: the variants of a term go on its own line, so that
    restore always puts back the same value for a code (decision of 16/12/2026).
    """
    issues: list[ListIssue] = []
    code_line: dict[str, DenylistEntry] = {}
    form_code: dict[str, tuple[str, DenylistEntry]] = {}
    for entry in entries:
        first = code_line.setdefault(entry.code, entry)
        if first is not entry:
            if first.list_name != entry.list_name and normalise_term(first.term) == normalise_term(
                entry.term
            ):
                reason = "the same term and code are in the common and the study denylists"
                advice = "keep the line in one of them only"
            else:
                reason = "code already used on another line"
                advice = "put the variants of a term on its own line"
            issues.append(
                ListIssue(
                    entry.list_name,
                    entry.line,
                    f"{reason} ({first.list_name}, line {first.line}); {advice}",
                )
            )
        for form in entry.forms:
            key = normalise_term(form)
            seen = form_code.get(key)
            if seen is None:
                form_code[key] = (entry.code, entry)
            elif seen[0] != entry.code:
                other = seen[1]
                issues.append(
                    ListIssue(
                        entry.list_name,
                        entry.line,
                        f"term already has another code ({other.list_name}, line {other.line})",
                    )
                )
    return issues


def combine(
    denylists: Sequence[Denylist], allowlists: Sequence[Allowlist]
) -> tuple[Denylist, Allowlist, list[ListIssue]]:
    """Combine common and study lists, validate them together (FR-16).

    Returns the combined lists and the warnings: a term both in a denylist and in
    an allowlist (the denylist wins, FR-05). Raises :class:`ListError` on a refusal.
    """
    entries = tuple(entry for denylist in denylists for entry in denylist.entries)
    issues = _check_denylist(entries)
    if issues:
        raise ListError(issues)
    denied = {normalise_term(form): entry for entry in entries for form in entry.forms}
    warnings: list[ListIssue] = []
    terms: list[str] = []
    for allowlist in allowlists:
        for term in allowlist.terms:
            terms.append(term)
            entry = denied.get(normalise_term(term))
            if entry is not None:
                warnings.append(
                    ListIssue(
                        entry.list_name,
                        entry.line,
                        "term also in an allowlist; the denylist wins (FR-05)",
                    )
                )
    versions_d = {k: v for denylist in denylists for k, v in denylist.versions.items()}
    versions_a = {k: v for allowlist in allowlists for k, v in allowlist.versions.items()}
    return Denylist(entries, versions_d), Allowlist(tuple(terms), versions_a), warnings
