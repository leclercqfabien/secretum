# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Studies of the data root: list them, and create one (FR-79, FR-80).

A study is created by a person only (SR-07): the terms they type become the first
version of the study denylist. The folder is prepared under a temporary name and
renamed once complete, so a study exists whole or not at all, and an existing
folder is never changed.

Messages quote no term and no study name.
"""

import os
import re
import shutil
import tempfile
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from secretum.codes import TWO_DIGIT_CATEGORIES
from secretum.config import (
    ConfigError,
    DataRootLayout,
    is_participant_pattern,
    load_study_config,
)
from secretum.detect.lists import (
    Allowlist,
    Denylist,
    DenylistEntry,
    ListError,
    ListIssue,
    combine,
    parse_allowlist,
    parse_denylist,
    sha256_hex,
)
from secretum.detect.normalise import normalise_term
from secretum.environment import EnvironmentRefused
from secretum.liststore import save_list
from secretum.storage import atomic_write_bytes, sync_dir

__all__ = [
    "InvalidAnswer",
    "StudyChange",
    "StudyContent",
    "StudyDraft",
    "ask_study",
    "check_draft",
    "check_new_name",
    "complete_study",
    "create_study",
    "find_studies",
    "read_pattern",
    "read_study",
    "read_terms",
]

ATTEMPTS = 3
"""Times a question is asked again after an answer that cannot be used."""

_DENYLIST_HEADER = """\
# Denylist of the study: terms always replaced. One line per term:
# term ; category ; code ; variant | variant
"""
_ALLOWLIST_HEADER = """\
# Allowlist of the study: terms never replaced, one per line.
"""
_STUDY_CONFIG = """\
# Settings of the study.
# participant_pattern: shape of the participant numbers (N: a digit, A: a capital
# letter), between straight quotes, for example "202-NN-NNN".
# sites_in_france: true or false, without quotes. Unless it is false, French towns
# and hospitals are looked for.
# not_applicable: families of terms that the study does not have, for example ["CRO"].
"""


class InvalidAnswer(Exception):
    """An answer that cannot be used. The message says why and quotes nothing."""


Term = tuple[str, str, tuple[str, ...]]
"""Category, term and variants."""


@dataclass(frozen=True)
class StudyDraft:
    """What a person typed for a new study."""

    name: str
    participant_pattern: str | None
    terms: tuple[Term, ...]
    already_common: int = 0
    """Terms typed that the common denylist already holds: not written again."""
    sites_in_france: bool | None = None
    """None when the person was not asked: the setting is then left out (FR-82)."""


# ---------------------------------------------------------------- existing studies


def find_studies(layout: DataRootLayout) -> tuple[list[str], int]:
    """The studies of the data root, and the number of folders set aside because they
    have no ``denylist.txt`` or a name that is not a study name."""
    names: list[str] = []
    set_aside = 0
    for folder in sorted(layout.root.iterdir()):
        if folder.name.startswith(".") or folder in (layout.common, layout.logs):
            continue
        if not folder.is_dir():
            continue
        try:
            is_study = layout.denylist(folder.name).is_file()
        except ConfigError:
            is_study = False
        if is_study:
            names.append(folder.name)
        else:
            set_aside += 1
    return names, set_aside


# ---------------------------------------------------------------- questions


def check_new_name(layout: DataRootLayout, name: str) -> str:
    """The name of a new study, or :class:`InvalidAnswer`."""
    name = name.strip()
    try:
        folder = layout.study(name)
    except ConfigError:
        raise InvalidAnswer(
            "the name must have 1 to 64 letters without accent, digits, dots, hyphens or"
            " underscores, start with a letter or a digit, and hold no space"
        ) from None
    # APFS ignores letter case by default: compare without it everywhere.
    taken = {entry.name.casefold() for entry in layout.root.iterdir()}
    if folder.name.casefold() in taken:
        raise InvalidAnswer("a folder of this name already exists; it was not changed")
    return name


_NO_VALUE = frozenset(
    normalise_term(word)
    for word in (
        *("aucun", "aucune", "non", "n\u00e9ant", "rien", "sans", "sans objet", "s/o", "inconnu"),
        *("non applicable", "none", "no", "nil", "nothing", "not applicable", "unknown"),
        *("n/a", "n.a.", "n.a", "na"),
    )
)
"""Answers that mean that there is nothing to give."""


def _refuse_no_value(text: str) -> None:
    # "Aucun." is an answer, "n.a." is in the list with its full stop.
    if {normalise_term(text), normalise_term(text.rstrip(". "))} & _NO_VALUE:
        raise InvalidAnswer("if there is nothing to give, leave the answer empty")


_DASHES = re.compile("[\u2010-\u2015\u2212]")


def read_pattern(answer: str) -> str | None:
    """The format of the participant numbers typed by a person, None if there is none."""
    pattern = _DASHES.sub("-", answer.strip()).strip("\"'\u201c\u201d\u00ab\u00bb ")
    if not pattern:
        return None
    _refuse_no_value(pattern)
    pattern = pattern.replace("n", "N").replace("a", "A")  # not .upper(): "patients" is refused
    # A word in capitals ("INCONNU") also holds N: a digit then a letter, nothing else.
    word = pattern.isalpha() and re.search("N[B-MO-Z]", pattern) is not None
    if not is_participant_pattern(pattern) or pattern.count("N") < 2 or word:
        raise InvalidAnswer(
            "the format must hold N for each digit, at least two, and may hold A for a"
            " capital letter, digits, spaces, dots, hyphens, slashes or underscores, for"
            " example 202-NN-NNN"
        )
    return pattern


def read_terms(category: str, answer: str) -> list[Term]:
    """``term | variant ; term | variant``; a line break counts as a semicolon."""
    found = []
    for item in re.split(r"[;\r\n]+", answer):
        forms = [" ".join(form.split()) for form in item.split("|")]
        forms = [form for form in forms if form]
        if not forms:
            continue
        for form in forms:
            _refuse_no_value(form)
            if form.startswith("#") or not any(char.isalnum() for char in form):
                raise InvalidAnswer("a term must hold letters or digits, and not start with #")
        found.append((category, forms[0], tuple(forms[1:])))
    return found


_SEVERAL = (
    "Separate several with ; (a comma does not separate) and give the other spellings of a"
    " term after |"
)
_QUESTIONS: tuple[tuple[str, str], ...] = (
    (
        "SPONSOR",
        "Sponsor, as written in the documents."
        f" {_SEVERAL}, for example: Velmorance Pharma | Velmorance",
    ),
    ("PRODUCT", f"Product: name, code, trade name. {_SEVERAL}."),
    ("STUDY", f"Study: number and acronym, as written in the documents. {_SEVERAL}."),
    ("SITE", f"Sites. {_SEVERAL}."),
    (
        "INVESTIGATOR",
        f"Investigators. {_SEVERAL}, for example: Jean-Baptiste Petit | Pr Petit",
    ),
)

Ask = Callable[[str], str]


def _ask[T](ask: Ask, question: str, read: Callable[[str], T]) -> T:
    """Ask until the answer can be used, at most :data:`ATTEMPTS` times."""
    asked = question
    reason = ""
    for _ in range(ATTEMPTS):
        try:
            return read(ask(asked))
        except InvalidAnswer as error:
            reason = str(error)
            asked = f"Not accepted: {reason}.\n\n{question}"
    raise EnvironmentRefused(f"{reason}; no study was created")


def ask_study(layout: DataRootLayout, ask: Ask, name: str | None = None) -> StudyDraft:
    """Ask a person for the settings and the first terms of a new study."""
    total = len(_QUESTIONS) + 2
    if name is None:
        name = _ask(
            ask,
            f"New study (1 of {total})\n\nName of the study folder, for example STUDY-99."
            " Letters, digits, dots, hyphens and underscores, without space or accent.",
            lambda answer: check_new_name(layout, answer),
        )
    else:
        try:
            name = check_new_name(layout, name)
        except InvalidAnswer as error:
            raise EnvironmentRefused(f"{error}; no study was created") from None
    pattern = _ask(
        ask,
        f"New study (2 of {total})\n\nFormat of the participant numbers: N for a digit, A for"
        " a capital letter, for example 202-NN-NNN. Leave empty if there is none: participant"
        " numbers are then not detected.",
        read_pattern,
    )
    draft = StudyDraft(name, pattern, ())
    common = _common_denylist(layout)
    for number, (category, question) in enumerate(_QUESTIONS, start=3):

        def read(answer: str, draft: StudyDraft = draft, category: str = category) -> StudyDraft:
            typed = read_terms(category, answer)
            new = [term for term in typed if not _is_common(term, common)]
            longer = replace(
                draft,
                terms=(*draft.terms, *new),
                already_common=draft.already_common + len(typed) - len(new),
            )
            check_draft(layout, longer)
            return longer

        draft = _ask(
            ask,
            f"New study ({number} of {total})\n\n{question} Leave empty if there is none.",
            read,
        )
    return draft


# ---------------------------------------------------------------- creation


_NAMED_ALONE = frozenset(("SPONSOR", "PRODUCT", "STUDY", "CRO"))


def _codes(category: str, count: int, taken: set[str]) -> list[str]:
    """Free codes for *count* terms. A sponsor, CRO, product or study named alone gets
    the code without a number, as in ``{SPONSOR}``, if no other code of its category
    is in use."""
    plain = f"{{{category}}}"
    used = any(code.startswith(f"{{{category}") for code in taken)
    if count == 1 and category in _NAMED_ALONE and not used:
        return [plain]
    width = 2 if category in TWO_DIGIT_CATEGORIES else 4
    codes: list[str] = []
    for number in range(1, 10**width):
        if len(codes) == count:
            break
        code = f"{{{category}_{number:0{width}d}}}"
        if code not in taken:
            codes.append(code)
    if len(codes) < count:
        raise EnvironmentRefused("too many terms in one category; no study was created")
    return codes


def _common_denylist(layout: DataRootLayout) -> Denylist:
    path = layout.denylist()
    if not path.exists():
        return Denylist(())
    try:
        return parse_denylist(path.read_bytes(), "common/denylist.txt")
    except OSError:
        raise EnvironmentRefused("the common denylist cannot be read") from None


def study_lists(layout: DataRootLayout, name: str = "") -> tuple[Denylist, Allowlist]:
    """The common denylist, and the allowlists that apply to the study *name* or, without
    a name, to a study that does not exist yet."""
    terms: list[str] = []
    labels = {"common/allowlist.txt": layout.allowlist()}
    if name:
        labels[f"{name}/allowlist.txt"] = layout.allowlist(name)
    for label, path in labels.items():
        if path.exists():
            try:
                terms += parse_allowlist(path.read_bytes(), label).terms
            except OSError:
                raise EnvironmentRefused("an allowlist cannot be read") from None
    return _common_denylist(layout), Allowlist(tuple(terms))


def _spellings(term: Term) -> dict[str, str]:
    """The spellings of a term by normalised form, each once, the term itself first."""
    _, name, variants = term
    found: dict[str, str] = {}
    for form in (name, *variants):
        found.setdefault(normalise_term(form), form)
    return found


def _is_common(term: Term, common: Denylist) -> bool:
    """Whether one line of the common denylist holds every spelling of *term*."""
    keys = _spellings(term).keys()
    return any(keys <= {normalise_term(form) for form in entry.forms} for entry in common.entries)


def _denylist(draft: StudyDraft, common: Denylist) -> tuple[bytes, int]:
    """The first study denylist, valid with the common one, and its number of terms.

    A term of the common denylist is not written again. A spelling given for two terms
    is refused (:class:`ListError`), also when the terms are the same, never dropped:
    restore could put back the wrong name.
    """
    lines, count = _denylist_lines(draft, common, {entry.code for entry in common.entries})
    data = (_DENYLIST_HEADER + "".join(f"{line}\n" for line in lines)).encode("utf-8")
    combine([common, parse_denylist(data, "study denylist")], [])
    return data, count


def _denylist_lines(draft: StudyDraft, common: Denylist, taken: set[str]) -> tuple[list[str], int]:
    """The lines of the terms of *draft*, with codes that are not *taken*."""
    seen: set[str] = set()
    kept: list[Term] = []
    for term in draft.terms:
        if _is_common(term, common):
            continue
        forms = _spellings(term)
        if not seen.isdisjoint(forms):
            raise ListError([ListIssue("study denylist", 0, "one spelling for two terms")])
        seen.update(forms)
        name, *variants = forms.values()
        kept.append((term[0], name, tuple(variants)))
    lines: list[str] = []
    for category in dict.fromkeys(category for category, _, _ in kept):
        group = [item for item in kept if item[0] == category]
        for (_, name, others), code in zip(group, _codes(category, len(group), taken), strict=True):
            line = f"{name} ; {category} ; {code}"
            lines.append(line + (f" ; {' | '.join(others)}" if others else ""))
    return lines, len(lines)


_PREFIX = ".new-study-"
_STALE_SECONDS = 3600


def _remove_unfinished(layout: DataRootLayout) -> None:
    """Remove the temporary folders that a crash left behind: they can hold terms.

    One less than an hour old may belong to a creation in progress."""
    limit = time.time() - _STALE_SECONDS
    for folder in layout.root.glob(f"{_PREFIX}*"):
        try:
            if not folder.is_symlink() and folder.is_dir() and folder.stat().st_mtime < limit:
                shutil.rmtree(folder)
        except OSError:
            continue


def check_draft(layout: DataRootLayout, draft: StudyDraft) -> None:
    """Raise :class:`InvalidAnswer` if the terms of *draft* do not make a valid denylist."""
    try:
        _denylist(draft, _common_denylist(layout))
    except ListError:
        raise InvalidAnswer(
            "a spelling is given for two terms, or only some spellings of a term are"
            " in the common denylist"
        ) from None


def _with_settings(
    text: str,
    pattern: str | None,
    sites_in_france: bool | None,
    not_applicable: Sequence[str] | None = None,
) -> str:
    """The text of ``study.toml`` with these settings; None leaves a setting as it is."""
    quoted = ", ".join(f'"{family}"' for family in not_applicable or ())
    new = {
        "participant_pattern": None if pattern is None else f'"{pattern}"',
        "sites_in_france": None if sites_in_france is None else str(sites_in_france).lower(),
        "not_applicable": None if not_applicable is None else f"[{quoted}]",
    }
    for key, value in new.items():
        if value is None:
            continue
        line = f"{key} = {value}"
        text, found = re.subn(rf"(?m)^[ \t]*{key}[ \t]*=.*$", line, text, count=1)
        if not found:
            text = f"{text.rstrip()}\n{line}\n" if text.strip() else f"{line}\n"
    return text


@dataclass(frozen=True)
class StudyContent:
    """The lists and settings of a study, as the window of Secretum.app shows them."""

    name: str
    version: str
    """SHA-256 of the study denylist: a change made on an older version is refused."""
    entries: tuple[DenylistEntry, ...]
    participant_pattern: str | None
    sites_in_france: bool
    not_applicable: tuple[str, ...] = ()


def read_study(layout: DataRootLayout, name: str) -> StudyContent:
    """The terms and the settings of an existing study."""
    names, _ = find_studies(layout)
    if name not in names:
        raise EnvironmentRefused("this study does not exist")
    label = f"{name}/denylist.txt"
    try:
        data = layout.denylist(name).read_bytes()
    except OSError:
        raise EnvironmentRefused("the denylist of this study cannot be read") from None
    settings = load_study_config(layout, name)
    return StudyContent(
        name,
        sha256_hex(data),
        parse_denylist(data, label).entries,
        settings.participant_pattern,
        settings.sites_in_france,
        settings.not_applicable,
    )


@dataclass(frozen=True)
class StudyChange:
    """What a person adds to an existing study. Nothing is ever removed."""

    name: str
    version: str
    terms: tuple[Term, ...] = ()
    spellings: tuple[tuple[str, tuple[str, ...]], ...] = ()
    """New spellings of a term of the study denylist: (term, spellings)."""
    participant_pattern: str | None = None
    sites_in_france: bool | None = None
    allowed: tuple[str, ...] = ()
    """Terms to add to the allowlist of the study (FR-75)."""
    not_applicable: tuple[str, ...] = ()
    """Families that the study does not have, added to those already said (FR-88)."""


def _check_settings(text: str, change: StudyChange) -> None:
    """Refuse a ``study.toml`` that would not be read back as asked: a key that a person
    wrote between quotes, or a table, would make the study unreadable (FR-86)."""
    asked = {
        "participant_pattern": change.participant_pattern,
        "sites_in_france": change.sites_in_france,
        "not_applicable": list(change.not_applicable) or None,
    }
    try:
        read = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        read = {}
    if any(value is not None and read.get(key) != value for key, value in asked.items()):
        raise EnvironmentRefused(
            "the settings of this study cannot be completed: correct study.toml by hand;"
            " nothing was changed"
        )


def _with_allowed(layout: DataRootLayout, change: StudyChange, denied: set[str]) -> bytes | None:
    """The allowlist of the study with the terms to add (FR-75), or None if it does not
    change. A term of the study denylist is refused: the denylist would win (FR-05)."""
    path = layout.allowlist(change.name)
    try:
        text = path.read_bytes().decode("utf-8-sig") if path.exists() else _ALLOWLIST_HEADER
    except (OSError, UnicodeDecodeError):
        raise EnvironmentRefused("an allowlist cannot be read") from None
    known = {normalise_term(t) for t in parse_allowlist(text.encode(), "allowlist.txt").terms}
    lines = text.splitlines()
    for term in change.allowed:
        term = " ".join(term.split())
        key = normalise_term(term)
        if not any(char.isalnum() for char in key) or term.startswith("#") or ";" in term:
            raise InvalidAnswer(
                "a term must hold letters or digits, and hold no semicolon nor start with #"
            )
        if key in denied:
            raise EnvironmentRefused(
                "a term cannot be both always neutralised and always kept in clear text;"
                " nothing was changed"
            )
        if key not in known:
            known.add(key)
            lines.append(term)
    new = "".join(f"{line}\n" for line in lines).encode("utf-8")
    return new if lines != text.splitlines() else None


def complete_study(layout: DataRootLayout, change: StudyChange, *, write: bool = True) -> int:
    """Add terms, spellings and settings to a study; returns the number of new terms.

    The lines and codes already in the list are kept as they are: a document sent before
    can still be restored and compared. Nothing is written if the list changed since
    the person read it, or if the result is not valid (FR-16). Without *write*, only
    says whether the change is possible: a person never confirms for nothing.
    """
    study = read_study(layout, change.name)
    if study.version != change.version:
        raise EnvironmentRefused("the list of this study changed in the meantime; open it again")
    path, label = layout.denylist(change.name), f"{change.name}/denylist.txt"
    lines = path.read_bytes().decode("utf-8-sig").splitlines()
    by_term = {normalise_term(entry.term): entry for entry in study.entries}
    for term, forms in change.spellings:
        entry = by_term.get(normalise_term(term))
        if entry is None:
            raise EnvironmentRefused("a term to complete is not in the list of this study")
        known = {normalise_term(form) for form in entry.forms}
        new = [f for key, f in _spellings(("", forms[0], forms[1:])).items() if key not in known]
        if new:
            separator = " | " if entry.variants else " ; "
            lines[entry.line - 1] = lines[entry.line - 1].rstrip() + separator + " | ".join(new)
            by_term[normalise_term(term)] = replace(entry, variants=(*entry.variants, *new))
    common = _common_denylist(layout)
    taken = {entry.code for entry in (*common.entries, *study.entries)}
    try:
        draft = StudyDraft(change.name, None, change.terms)
        added, count = _denylist_lines(draft, common, taken)
        data = "".join(f"{line}\n" for line in (*lines, *added)).encode("utf-8")
        combine([common, parse_denylist(data, label)], [])
    except ListError:
        raise EnvironmentRefused(
            "a spelling is given for two terms, or is already in a list; nothing was changed"
        ) from None
    settings_path = layout.study_config(change.name)
    settings = settings_path.read_text("utf-8") if settings_path.exists() else _STUDY_CONFIG
    if change.not_applicable:  # those already said are kept
        families = dict.fromkeys((*study.not_applicable, *change.not_applicable))
        change = replace(change, not_applicable=tuple(families))
    new_settings = _with_settings(
        settings,
        change.participant_pattern,
        change.sites_in_france,
        change.not_applicable or None,
    )
    _check_settings(new_settings, change)
    denied = {normalise_term(f) for e in parse_denylist(data, label).entries for f in e.forms}
    allowlist = _with_allowed(layout, change, denied)
    if not write:
        return count
    if data != path.read_bytes():
        save_list(path, label, data, is_denylist=True)
    if allowlist is not None:
        allowlist_label = f"{change.name}/allowlist.txt"
        save_list(layout.allowlist(change.name), allowlist_label, allowlist, is_denylist=False)
    if new_settings != settings:
        atomic_write_bytes(settings_path, new_settings.encode("utf-8"))
    return count


def create_study(layout: DataRootLayout, draft: StudyDraft) -> int:
    """Create the study folder (mode 0700) with its lists and settings.

    Returns the number of terms of its denylist. Raises
    :class:`~secretum.environment.EnvironmentRefused` and leaves nothing behind if
    the study cannot be created.
    """
    try:
        check_new_name(layout, draft.name)
    except InvalidAnswer as error:
        raise EnvironmentRefused(f"{error}; no study was created") from None
    try:
        data, count = _denylist(draft, _common_denylist(layout))
    except ListError as error:
        raise EnvironmentRefused(f"{error}; no study was created") from None
    _remove_unfinished(layout)
    settings = _with_settings(_STUDY_CONFIG, draft.participant_pattern, draft.sites_in_france)
    try:
        folder = Path(tempfile.mkdtemp(dir=layout.root, prefix=_PREFIX))  # mode 0700
    except OSError:
        raise EnvironmentRefused("the study folder cannot be created") from None
    try:
        save_list(folder / "denylist.txt", f"{draft.name}/denylist.txt", data, is_denylist=True)
        save_list(
            folder / "allowlist.txt",
            f"{draft.name}/allowlist.txt",
            _ALLOWLIST_HEADER.encode("utf-8"),
            is_denylist=False,
        )
        atomic_write_bytes(folder / "study.toml", settings.encode("utf-8"))
        target = layout.study(draft.name)
        if os.path.lexists(target):
            raise FileExistsError
        folder.rename(target)
        sync_dir(layout.root)
    except (OSError, ListError):
        raise EnvironmentRefused("the study folder cannot be created") from None
    finally:
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
    return count


def summary(draft: StudyDraft) -> Sequence[str]:
    """What the creation will do, shown before the authentication: counts, no term."""
    counts = [
        f"{sum(1 for category, _, _ in draft.terms if category == wanted)} {label}"
        for wanted, label in (
            ("SPONSOR", "sponsor"),
            ("PRODUCT", "product"),
            ("STUDY", "study"),
            ("SITE", "site"),
            ("INVESTIGATOR", "investigator"),
        )
    ]
    pattern = draft.participant_pattern
    common = (
        [f"- Already in the common denylist, not written again: {draft.already_common} term(s)."]
        if draft.already_common
        else []
    )
    return [
        f"- Study folder: {draft.name}, in the data folder. No existing folder is changed.",
        f"- First denylist, terms always replaced: {', '.join(counts)} term(s).",
        *common,
        "- Participant numbers: "
        + (
            f"format {pattern}."
            if pattern is not None
            else "no format given, so they are NOT detected."
        ),
    ]
