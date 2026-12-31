# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Neutralise a file in two steps, check it and export it (FR-40, FR-41, FR-46, FR-47).

1. :func:`prepare_review` detects the values to replace, creates the run, keeps a
   copy of the source in it and writes the review file; nothing is replaced yet.
2. :func:`apply_review` (human-only, SR-07) reads the decisions, replaces, writes
   the mapping table, checks the result, writes the report, and exports the file
   if the check passed.
3. :func:`override_check` (human-only) exports the transformed file of a run whose
   check failed, with a written justification recorded in the report (FR-46).

The transformed file is copied to the outputs folder only after a passed check or
an override, then deleted from the run folder with the copy of the source
(FR-47). On a failed check, or on any error, nothing is written to the outputs
folder (SR-11).
"""

import hashlib
import json
import shutil
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path

from secretum import __version__
from secretum.check import CheckResult, Finding, RunValue, check_file, file_language
from secretum.config import Config, ConfigError, DataRootLayout, load_study_config
from secretum.detect.labels import DocumentText
from secretum.detect.language import ENGLISH, FRENCH
from secretum.detect.lists import Denylist, DenylistEntry, ListError
from secretum.detect.matching import searched_everywhere
from secretum.detect.normalise import normalise_term
from secretum.detect.pipeline import Detector, NerBackend
from secretum.environment import EnvironmentRefused
from secretum.io.document import document_texts
from secretum.io.formats import FileFormat, identify
from secretum.liststore import LoadedLists, load_lists
from secretum.neutralise import NEUTRALISERS, neutralise_name
from secretum.replace.mapping import (
    CodeBook,
    MappingError,
    MappingTable,
    load_mapping,
    save_mapping,
)
from secretum.report import (
    REPORT,
    ReviewCounts,
    RunReport,
    component_versions,
    render_run_report,
)
from secretum.restore import (
    RestoreResult,
    UnsupportedFormat,
    information_apart,
    property_only_codes,
    restore_report,
    restore_text_file,
    restored_path,
)
from secretum.review import (
    REVIEW_NAME,
    Addition,
    ReviewDecisions,
    ReviewError,
    ReviewItem,
    ReviewProgress,
    read_review,
    review_items,
    review_progress,
    save_decisions,
    write_review,
)
from secretum.review_text import ReviewText, review_text
from secretum.runs import RUN_ID, RunInfo, create_run, output_name, read_run_info, write_run_info
from secretum.storage import atomic_write_bytes, sync_dir, write_new_bytes

__all__ = [
    "SOURCE_DIR",
    "CheckOutcome",
    "OpenReview",
    "PendingReview",
    "PreparedRun",
    "RunOutcome",
    "apply_review",
    "awaits_export",
    "check_path",
    "find_run",
    "open_review",
    "override_check",
    "pending_reviews",
    "prepare_review",
    "purge_run",
    "save_review",
]

SOURCE_DIR = "source"
"""Folder of the run that holds the copy of the source until the export (FR-47)."""


@dataclass(frozen=True)
class RunOutcome:
    run_id: str
    check: CheckResult | None
    """None when only the export of an already checked file was retried."""
    exported: bool
    list_warnings: tuple[str, ...] = ()
    exported_to: Path | None = None
    """The exported file in the outputs folder, to show it in the Finder."""
    items: tuple[ReviewItem, ...] = field(default=(), repr=False)
    decisions: ReviewDecisions | None = field(default=None, repr=False)
    """What was applied, for the additions proposed to the lists of the study (FR-14,
    FR-75). They hold original values."""


@dataclass(frozen=True)
class CheckOutcome:
    check: CheckResult
    list_warnings: tuple[str, ...] = ()


def _warnings(lists: LoadedLists) -> tuple[str, ...]:
    """List warnings to show and report: list and line, never the term (FR-05, FR-16)."""
    return tuple(str(issue) for issue in lists.warnings)


def _read_source(source: Path, config: Config) -> bytes:
    resolved = source.resolve()
    if resolved.is_relative_to(config.outputs.resolve()):
        raise EnvironmentRefused("the file is in the outputs folder; process the source file")
    if not resolved.is_file():
        raise EnvironmentRefused("the file does not exist or is not a regular file")
    try:
        return resolved.read_bytes()
    except OSError:
        raise EnvironmentRefused("the file cannot be read") from None


def _export(data: bytes, outputs: Path, name: str) -> None:
    """Write *name* in the outputs folder, all or nothing; never replace a file."""
    unwritable = EnvironmentRefused(
        "the outputs folder cannot be written; nothing was exported, the transformed"
        " file and the report stay in the run folder"
    )
    try:
        outputs.mkdir(parents=True, exist_ok=True)
    except OSError:  # FileExistsError here: the outputs path is not a folder
        raise unwritable from None
    try:
        write_new_bytes(outputs, name, data)
    except FileExistsError:
        raise EnvironmentRefused(
            "a file of the same name already exists in the outputs folder; nothing was"
            " exported, the transformed file and the report stay in the run folder"
        ) from None
    except OSError:
        raise unwritable from None


def _detector(
    lists: LoadedLists,
    layout: DataRootLayout,
    study: str,
    language: str,
    *,
    ner: NerBackend | None,
    rejected: Collection[tuple[str, str]] = (),
    added: Sequence[tuple[str, str]] = (),
    accepted: Sequence[tuple[str, str]] = (),
    texts: Sequence[DocumentText] = (),
) -> Detector:
    study_config = load_study_config(layout, study)
    detector = Detector(
        lists.denylist,
        lists.allowlist,
        participant_pattern=study_config.participant_pattern,
        ner=ner,
        rejected=rejected,
        added=added,
        accepted=accepted,
        french_places=study_config.sites_in_france,
    )
    return detector.for_language(language).for_document(texts)


def _propose(
    data: bytes, name: str, file_format: FileFormat, detector: Detector, denylist: Denylist
) -> tuple[list[ReviewItem], ReviewText]:
    """The replacements proposed for a file and its name, as review items (FR-40), and
    the text of the file with a mark on each place that an accept replaces, and the
    places found inside a longer one (FR-87).

    The number of occurrences of an item is the number that an accept replaces:
    an accepted value is replaced at every occurrence (anomaly #37), also where
    the detection missed it; the context then says how many were detected.
    """
    book = CodeBook(denylist, record=True)
    NEUTRALISERS[file_format](data, detector, book)
    neutralise_name(name, detector, book)
    items = review_items(book.occurrences)
    everywhere = [
        (item.value, item.category) for item in items if not item.locked and item.everywhere
    ]
    accepted = CodeBook(denylist, record=True)
    for item in items:
        accepted.seed(item.value, item.category, item.code)
    widened = detector.with_accepted(everywhere)
    NEUTRALISERS[file_format](data, widened, accepted)
    neutralise_name(name, widened, accepted)
    counts = Counter(occurrence.code for occurrence in accepted.occurrences)
    counted = [
        replace(
            item,
            occurrences=counts[item.code],
            context=f"[{item.occurrences} of {counts[item.code]} detected] {item.context}",
        )
        if counts[item.code] > item.occurrences
        else item
        for item in items
    ]
    detected = (book.units, book.occurrences)
    return counted, review_text(accepted.units, accepted.occurrences, detected)


STATE = "state.json"
"""Structured state of a two-step run, the only source of truth for the next step."""

_STAGES = ("review", "checked", "exported", "purged")
_CODE_LISTS = ("local_codes", "added_codes", "property_codes")


@dataclass(frozen=True)
class RunState:
    """Where a run stands. Holds no original value.

    *detection* fingerprints what the proposals depend on (FR-49): Secretum and
    model versions, list versions and settings of the study. *transformed_sha256*
    is the hash of the file that was checked; it is verified before any export.
    *local_codes* are the codes of values replaced only where they were detected
    (FR-40): short values, and values found once the decisions were applied.
    *added_codes* are the codes of the terms added in the review: both checks search
    for them like denylist terms (FR-41 b, FR-45). *property_codes* are the codes
    that stand only in the document properties: restore gives them as information
    when they are absent (FR-23). *language* is the main language of the source, which
    chose the model (FR-04): the check of the run reads the file with the same one. A
    run of an earlier version records none of these.
    """

    stage: str
    detection: dict[str, str]
    transformed_sha256: str = ""
    check_passed: bool = False
    overridden: bool = False
    local_codes: list[str] = field(default_factory=list)
    added_codes: list[str] = field(default_factory=list)
    property_codes: list[str] = field(default_factory=list)
    language: str = ""


def _write_state(run_dir: Path, state: RunState) -> None:
    data = json.dumps(asdict(state), indent=2, sort_keys=True) + "\n"
    atomic_write_bytes(run_dir / STATE, data.encode("utf-8"))


def _read_state(run_dir: Path) -> RunState:
    try:
        data = json.loads((run_dir / STATE).read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise EnvironmentRefused("the state of this run is missing or malformed") from None
    if isinstance(data, dict):  # runs of earlier versions lack some lists
        for name in _CODE_LISTS:
            data.setdefault(name, [])
        data.setdefault("language", "")
    fields = {"stage", "detection", "transformed_sha256", "check_passed", "overridden", "language"}
    fields.update(_CODE_LISTS)
    detection = data.get("detection") if isinstance(data, dict) else None
    if (
        not isinstance(data, dict)
        or set(data) != fields
        or data["stage"] not in _STAGES
        or not isinstance(detection, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in detection.items())
        or not isinstance(data["transformed_sha256"], str)
        or not isinstance(data["check_passed"], bool)
        or not isinstance(data["overridden"], bool)
        or data["language"] not in ("", ENGLISH, FRENCH)
        or not all(isinstance(data[name], list) for name in _CODE_LISTS)
        or not all(isinstance(code, str) for name in _CODE_LISTS for code in data[name])
    ):
        raise EnvironmentRefused("the state of this run is missing or malformed")
    return RunState(**data)


def _fingerprint(
    lists: LoadedLists, layout: DataRootLayout, study: str, ner: NerBackend | None
) -> dict[str, str]:
    settings = load_study_config(layout, study)
    pattern = settings.participant_pattern or ""
    found = {f"list {name}": sha for name, sha in lists.versions.items()}
    found["secretum"] = __version__
    found["model"] = "none" if ner is None else ner.model_version or "unknown"
    found["participant pattern"] = hashlib.sha256(pattern.encode("utf-8")).hexdigest()
    found["sites in France"] = "yes" if settings.sites_in_france else "no"
    return found


@dataclass(frozen=True)
class PreparedRun:
    run_id: str
    items: int
    to_decide: int = 0
    """Items that need a decision before the review can be applied (FR-40)."""
    list_warnings: tuple[str, ...] = ()
    participant_pattern_defined: bool = True
    review: "OpenReview | None" = field(default=None, repr=False)


@dataclass(frozen=True)
class OpenReview:
    """A review that is not applied yet, as the window shows it (FR-87)."""

    run_id: str
    study: str
    name: str = field(repr=False)
    """Name of the source file."""
    items: tuple[ReviewItem, ...] = field(repr=False)
    text: ReviewText = field(repr=False)
    decisions: ReviewDecisions = field(repr=False)


def prepare_review(
    source: Path,
    study: str,
    config: Config,
    layout: DataRootLayout,
    *,
    ner: NerBackend | None,
    today: date,
) -> PreparedRun:
    """Step 1: create a run for *source* with its review file; replace nothing."""
    data = _read_source(source, config)
    file_format = identify(source)
    lists = load_lists(layout, study)
    detector = _detector(
        lists,
        layout,
        study,
        file_language(data, file_format),
        ner=ner,
        texts=document_texts(data, file_format),
    )
    items, text = _propose(data, source.name, file_format, detector, lists.denylist)

    run_id, run_dir = create_run(layout, study, today)
    copy_dir = run_dir / SOURCE_DIR
    copy_dir.mkdir(mode=0o700)
    try:
        write_new_bytes(copy_dir, source.name, data, forbidden=config.outputs)
        write_run_info(
            run_dir,
            RunInfo(run_id, study, hashlib.sha256(data).hexdigest(), "", lists.versions),
        )
        write_review(run_dir, items, outputs=config.outputs)
        _write_state(run_dir, RunState("review", _fingerprint(lists, layout, study, ner)))
    except ReviewError as error:
        _remove_source_copy(run_dir)
        raise EnvironmentRefused(str(error)) from None
    except BaseException:
        # No full copy of a confidential document is left behind a failed step.
        _remove_source_copy(run_dir)
        raise
    pattern = load_study_config(layout, study).participant_pattern
    return PreparedRun(
        run_id,
        len(items),
        sum(item.to_decide for item in items),
        _warnings(lists),
        pattern is not None,
        OpenReview(
            run_id, study, source.name, tuple(items), text, ReviewDecisions(frozenset(), ())
        ),
    )


def find_run(layout: DataRootLayout, run_id: str) -> tuple[str, Path]:
    """The study and folder of *run_id*, whatever the study."""
    if not RUN_ID.fullmatch(run_id):
        raise EnvironmentRefused("invalid run identifier")
    found = (
        [
            (study.name, study / "runs" / run_id)
            for study in layout.root.iterdir()
            if (study / "runs" / run_id).is_dir() and not (study / "runs" / run_id).is_symlink()
        ]
        if layout.root.is_dir()
        else []
    )
    if len(found) != 1:
        raise EnvironmentRefused("no such run")
    return found[0]


def _source_copy(run_dir: Path, info: RunInfo) -> tuple[Path, bytes]:
    copy_dir = run_dir / SOURCE_DIR
    copies = [p for p in copy_dir.iterdir() if p.is_file()] if copy_dir.is_dir() else []
    if len(copies) != 1:
        raise EnvironmentRefused("the copy of the source is missing from the run folder")
    data = copies[0].read_bytes()
    if hashlib.sha256(data).hexdigest() != info.source_sha256:
        raise EnvironmentRefused("the copy of the source in the run folder was changed")
    return copies[0], data


def _transformed(run_dir: Path, run_id: str) -> list[Path]:
    """Transformed files of the run: ``<name>.<run ID>.<extension>`` in its folder."""
    return [p for p in run_dir.iterdir() if p.is_file() and p.name.split(".")[-2:-1] == [run_id]]


REVIEW_COPY_SUFFIXES = (".xlsx", ".xlsm", ".xls", ".numbers", ".ods", ".csv", ".tsv")
"""Spreadsheets that a user may save next to ``review.xlsx`` (a copy, an export)."""


def _review_copies(run_dir: Path, run_id: str) -> list[Path]:
    """Spreadsheets in the run folder other than its own files: copies of the review.

    They hold original values like ``review.xlsx`` (SR-05). A Numbers document may
    be a folder. Hidden files and the lock file of an open document are left out.
    """
    own = {REVIEW_NAME, *(p.name for p in _transformed(run_dir, run_id))}
    return sorted(
        p
        for p in run_dir.iterdir()
        if p.suffix.lower() in REVIEW_COPY_SUFFIXES
        and p.name not in own
        and not p.name.startswith((".", "~$"))
    )


def _check_review_copies(run_dir: Path, run_id: str) -> tuple[str, ...]:
    """Refuse a review whose decisions may be in a newer copy; warn of older copies.

    Found on the reference Mac (18/12/2026): a review saved under another name was
    not read, and the untouched ``review.xlsx`` was applied.
    """
    copies = _review_copies(run_dir, run_id)
    if not copies:
        return ()
    try:
        review_time = (run_dir / REVIEW_NAME).stat().st_mtime
    except OSError:  # no review file: any copy is newer, and the run stops
        review_time = 0.0
    if any(copy.stat().st_mtime > review_time for copy in copies):
        raise EnvironmentRefused(
            "a spreadsheet in the run folder is newer than review.xlsx: the decisions may"
            " be in a copy, which is never read. Write them in review.xlsx itself and"
            " delete the copy; nothing was applied"
        )
    return (
        f"{len(copies)} other spreadsheet(s) in the run folder may hold original values;"
        " delete them, or purge the run, which deletes them",
    )


def _checked_file(run_dir: Path, run_id: str, state: RunState) -> tuple[Path, bytes]:
    """The transformed file, refused unless it is the file that was checked."""
    files = _transformed(run_dir, run_id)
    if len(files) != 1:
        raise EnvironmentRefused("the transformed file is missing from the run folder")
    data = files[0].read_bytes()
    if hashlib.sha256(data).hexdigest() != state.transformed_sha256:
        raise EnvironmentRefused(
            "the transformed file was changed after the check; nothing was exported"
        )
    return files[0], data


@dataclass(frozen=True)
class _Proposed:
    """The proposals of a run whose review is not applied yet, found again."""

    copy: Path
    data: bytes
    file_format: FileFormat
    lists: LoadedLists
    language: str
    texts: Sequence[DocumentText]
    items: list[ReviewItem]
    text: ReviewText


def _same_settings(
    study: str, state: RunState, layout: DataRootLayout, ner: NerBackend | None
) -> LoadedLists:
    """The lists of the study, refused if what the proposals depend on changed (FR-49)."""
    lists = load_lists(layout, study)
    if _fingerprint(lists, layout, study, ner) != state.detection:
        raise EnvironmentRefused(
            "the lists, the participant pattern or another setting of the study, the model or"
            " Secretum changed since the review file was written; start a new run"
        )
    return lists


def _propose_again(
    study: str,
    run_dir: Path,
    state: RunState,
    layout: DataRootLayout,
    ner: NerBackend | None,
) -> _Proposed:
    """Read the copy of the source again; refused if it, or what the proposals depend on,
    changed since the review file was written (FR-49)."""
    copy, data = _source_copy(run_dir, read_run_info(run_dir))
    file_format = identify(copy)
    lists = _same_settings(study, state, layout, ner)
    language = file_language(data, file_format)
    texts = document_texts(data, file_format)
    detector = _detector(lists, layout, study, language, ner=ner, texts=texts)
    items, text = _propose(data, copy.name, file_format, detector, lists.denylist)
    return _Proposed(copy, data, file_format, lists, language, texts, items, text)


def _in_review(layout: DataRootLayout, run_id: str) -> tuple[str, Path, RunState]:
    study, run_dir = find_run(layout, run_id)
    state = _read_state(run_dir)
    if state.stage == "purged":
        raise EnvironmentRefused("this run was purged; start a new run")
    if state.stage != "review":
        raise EnvironmentRefused("the review decisions of this run were already applied")
    return study, run_dir, state


def open_review(run_id: str, layout: DataRootLayout, *, ner: NerBackend | None) -> OpenReview:
    """Open again a review that was not finished, with its decisions (FR-87)."""
    study, run_dir, state = _in_review(layout, run_id)
    again = _propose_again(study, run_dir, state, layout, ner)
    decisions = read_review(run_dir / REVIEW_NAME, again.items, unfinished=True)
    return OpenReview(run_id, study, again.copy.name, tuple(again.items), again.text, decisions)


def check_applicable(run_id: str, layout: DataRootLayout, *, ner: NerBackend | None) -> None:
    """Refuse, before anyone is asked to confirm, what :func:`apply_review` would refuse
    whatever the decisions are."""
    study, run_dir, state = _in_review(layout, run_id)
    _same_settings(study, state, layout, ner)
    _check_review_copies(run_dir, run_id)


def awaits_export(run_id: str, layout: DataRootLayout) -> bool:
    """Whether the review was applied and the check passed, but the export failed: a
    second :func:`apply_review` only exports the checked file."""
    state = _read_state(find_run(layout, run_id)[1])
    return state.stage == "checked" and state.check_passed


def save_review(
    run_id: str,
    decisions: Mapping[int, str],
    additions: Sequence[Addition],
    layout: DataRootLayout,
) -> ReviewProgress:
    """Keep the decisions taken in the window in the review file of the run (FR-87)."""
    _, run_dir, _ = _in_review(layout, run_id)
    return save_decisions(run_dir / REVIEW_NAME, decisions, additions)


@dataclass(frozen=True)
class PendingReview:
    """A review that waits for decisions, or to be applied, or only to be exported (FR-87)."""

    run_id: str
    study: str
    name: str = field(repr=False)
    undecided: int
    to_export: bool = False
    """The decisions were applied and the check passed, but the export failed."""
    copy: Path | None = field(default=None, repr=False)
    """The copy of the document, for a review that would be refused: neutralise it again."""


def _outdated(study: str, state: RunState, layout: DataRootLayout) -> bool:
    """True when the lists, the settings or Secretum changed since the review was written.
    The language model is not loaded to know it: its version is compared when the review is
    opened (FR-49)."""
    try:
        now = _fingerprint(load_lists(layout, study), layout, study, None)
    except (EnvironmentRefused, ConfigError, ListError):
        return False  # the reason is given when it is opened
    return {**now, "model": ""} != {**state.detection, "model": ""}


def pending_reviews(layout: DataRootLayout) -> list[PendingReview]:
    """The reviews not applied yet or not exported, the latest first. A run that cannot be
    read is left out: the reason is given when it is applied."""
    found: list[PendingReview] = []
    folders = [*layout.root.glob(f"*/runs/*/{STATE}")] if layout.root.is_dir() else []
    for state_file in folders:
        run_dir = state_file.parent
        if not RUN_ID.fullmatch(run_dir.name) or run_dir.is_symlink():
            continue
        try:
            state = _read_state(run_dir)
            to_export = state.stage == "checked" and state.check_passed
            if state.stage != "review" and not to_export:
                continue
            copies = [p for p in (run_dir / SOURCE_DIR).iterdir() if p.is_file()]
            undecided = 0 if to_export else review_progress(run_dir / REVIEW_NAME).undecided
        except (EnvironmentRefused, ReviewError, OSError):
            continue
        if len(copies) == 1:
            study = run_dir.parent.parent.name
            old = not to_export and _outdated(study, state, layout)
            copy = copies[0] if old else None
            found.append(
                PendingReview(run_dir.name, study, copies[0].name, undecided, to_export, copy)
            )
    return sorted(found, key=lambda review: review.run_id, reverse=True)


def apply_review(
    run_id: str, config: Config, layout: DataRootLayout, *, ner: NerBackend | None
) -> RunOutcome:
    """Step 2 (human-only): apply the review decisions, replace, check and export.

    Nothing is final until the state records the check: a step 2 that stops
    earlier can be run again. After a passed check whose export failed, running
    it again retries the export of the checked file.
    """
    study, run_dir = find_run(layout, run_id)
    info = read_run_info(run_dir)
    state = _read_state(run_dir)
    if state.stage == "purged":
        raise EnvironmentRefused("this run was purged; start a new run")
    if state.stage == "checked" and state.check_passed:
        path, data = _checked_file(run_dir, run_id, state)
        _export(data, config.outputs, path.name)
        _finish(run_dir, path, state, overridden=False)
        return RunOutcome(run_id, None, exported=True, exported_to=config.outputs / path.name)
    if state.stage != "review":
        raise EnvironmentRefused("the review decisions of this run were already applied")
    again = _propose_again(study, run_dir, state, layout, ner)
    copy, data, file_format, items = again.copy, again.data, again.file_format, again.items
    lists, language, texts = again.lists, again.language, again.texts
    copy_warnings = _check_review_copies(run_dir, run_id)
    try:
        decisions = read_review(run_dir / REVIEW_NAME, items)
    except ReviewError as error:
        raise EnvironmentRefused(str(error)) from None

    rejected = {item.code for item in items if item.code in decisions.rejected}
    accepted = [item for item in items if item.code not in rejected and not item.locked]
    everywhere = [(item.value, item.category) for item in accepted if item.everywhere]
    reviewed = _detector(
        lists,
        layout,
        study,
        language,
        ner=ner,
        # Every spelling of a code has the same normalised form (FR-20), and a
        # denylist match cannot be rejected: the value of the item stands for all.
        rejected={
            (item.category, normalise_term(item.value)) for item in items if item.code in rejected
        },
        added=[(a.term, a.category) for a in decisions.additions],
        # An accepted value is replaced at every occurrence, not only where it was
        # detected (decision of 17/12/2026, anomaly #37); denylist matches already are.
        accepted=everywhere,
        texts=texts,
    )
    book = CodeBook(lists.denylist)
    for item in items:  # accepted values keep the code shown in the review file
        if item.code in rejected:
            book.reserve(item.code)
        else:
            book.seed(item.value, item.category, item.code)
    neutralised = NEUTRALISERS[file_format](data, reviewed, book)
    name = neutralise_name(copy.name, reviewed, book)
    out_name = output_name(name, run_id)

    # Added terms are searched for by the check like denylist terms (FR-41 b).
    searched = _with_added(lists.denylist, [(a.term, a.category) for a in decisions.additions])
    # The run ID added to the name is not data: the name is checked without it.
    # After the review, detections next to codes that the review did not accept are
    # reported without blocking (decision of 17/12/2026, anomaly #45).
    accepted_values = [item.value for item in items if item.code not in rejected]
    table = book.table(run_id, study)
    added_terms = {normalise_term(a.term) for a in decisions.additions}
    everywhere_terms = {normalise_term(value) for value, _ in everywhere} | added_terms
    denylist_codes = {entry.code for entry in lists.denylist.entries}
    local_codes = [
        code
        for code, value in table.codes.items()
        if code not in denylist_codes and normalise_term(value) not in everywhere_terms
    ]
    added_codes = [
        code
        for code, value in table.codes.items()
        if code not in denylist_codes and normalise_term(value) in added_terms
    ]
    result = check_file(
        neutralised.data,
        name,
        file_format,
        searched,
        reviewed,
        accepted_values,
        run_values=_run_values(table, local_codes),
    )

    # Files of an interrupted earlier attempt are replaced; the state is written
    # last, so the run moves on only once everything else is on disk.
    for stale in _transformed(run_dir, run_id):
        stale.unlink()
    transformed = run_dir / out_name
    atomic_write_bytes(transformed, neutralised.data)
    mapping_sha256 = save_mapping(table, run_dir / "mapping.json")
    write_run_info(
        run_dir, RunInfo(run_id, study, info.source_sha256, mapping_sha256, lists.versions)
    )
    # The report is written before the export (FR-42): a run never leaves a file in
    # the outputs folder without its report. It records the check's decision; if
    # the export then fails, the transformed file stays in the run folder.
    report = RunReport(
        run_id=run_id,
        source_sha256=info.source_sha256,
        mapping_sha256=mapping_sha256,
        versions=component_versions(None if ner is None else ner.model_version or "unknown"),
        list_versions=lists.versions,
        replacements=neutralised.counts,
        review=ReviewCounts(
            accepted=len(items) - len(rejected),
            rejected=len(rejected),
            added=len(decisions.additions),
            review_file=True,
            short_accepted=len(accepted) - len(everywhere),
        ),
        check=result,
        export_allowed=result.passed,
        participant_pattern_defined=neutralised.participant_pattern_defined,
        language=language,
        french_places=reviewed.french_places,
        list_warnings=(*_warnings(lists), *copy_warnings),
    )
    atomic_write_bytes(run_dir / REPORT, render_run_report(report).encode("utf-8"))
    state = RunState(
        "checked",
        state.detection,
        hashlib.sha256(neutralised.data).hexdigest(),
        check_passed=result.passed,
        local_codes=local_codes,
        added_codes=added_codes,
        property_codes=property_only_codes(neutralised.data, copy.suffix.lower(), table.codes),
        language=language,
    )
    _write_state(run_dir, state)
    if result.passed:
        _export(neutralised.data, config.outputs, out_name)
        _finish(run_dir, transformed, state, overridden=False)
    return RunOutcome(
        run_id,
        result,
        exported=result.passed,
        list_warnings=(*_warnings(lists), *copy_warnings),
        exported_to=config.outputs / out_name if result.passed else None,
        items=tuple(items),
        decisions=decisions,
    )


def _remove_source_copy(run_dir: Path) -> None:
    copy_dir = run_dir / SOURCE_DIR
    if copy_dir.is_dir():
        for copy in copy_dir.iterdir():
            copy.unlink()
        copy_dir.rmdir()


def _finish(run_dir: Path, transformed: Path, state: RunState, *, overridden: bool) -> None:
    """After the export: record it, then remove the transformed file and the copy
    of the source from the run folder (FR-47)."""
    _write_state(
        run_dir,
        replace(state, stage="exported", overridden=overridden),
    )
    transformed.unlink()
    _remove_source_copy(run_dir)


def check_path(
    path: Path, study: str, layout: DataRootLayout, *, ner: NerBackend | None
) -> CheckOutcome:
    """Check any supported file with the lists of *study* (use case U4, FR-45)."""
    file_format = identify(path)
    try:
        data = path.read_bytes()
    except OSError:
        raise EnvironmentRefused("the file cannot be read") from None
    lists = load_lists(layout, study)
    detector = _detector(lists, layout, study, file_language(data, file_format), ner=ner)
    return CheckOutcome(
        check_file(data, path.name, file_format, lists.denylist, detector), _warnings(lists)
    )


MIN_JUSTIFICATION = 10
MAX_JUSTIFICATION = 500
OVERRIDE_FILE = "override.txt"
"""Justification of an override, kept in the run folder only (FR-46, SR-04)."""
_NO_OVERRIDE = "- Override: none"


def override_check(
    run_id: str,
    justification: str,
    author: str,
    config: Config,
    layout: DataRootLayout,
    *,
    now: datetime | None = None,
) -> str:
    """Export the transformed file of a run whose check failed (human-only, FR-46).

    The justification is free text and may hold values: it is kept only in the
    run folder, in ``override.txt`` (mode 0600, deleted by ``purge``). The report
    and the log record who overrode, when, and the SHA-256 of the text (SR-04).
    The file exported is the file that was checked (hash verified), and the
    report must be readable before anything is done. The justification is
    written first and the export comes next: if the export fails, the
    justification is removed and the override can be tried again.
    Returns the SHA-256 of the justification as recorded.
    """
    text = " ".join(justification.split())
    if not MIN_JUSTIFICATION <= len(text) <= MAX_JUSTIFICATION:
        raise EnvironmentRefused(
            f"the justification must have {MIN_JUSTIFICATION} to {MAX_JUSTIFICATION} characters"
        )
    _, run_dir = find_run(layout, run_id)
    state = _read_state(run_dir)
    if state.stage != "checked" or state.check_passed:
        raise EnvironmentRefused("the check of this run did not fail, or was already overridden")
    path, data = _checked_file(run_dir, run_id, state)
    report_path = run_dir / REPORT
    try:
        lines = report_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        lines = []
    if lines.count(_NO_OVERRIDE) != 1:
        raise EnvironmentRefused("the report of this run is missing or damaged")
    when = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    record = f"Override of run {run_id} by {author} at {when} (UTC)\n\n{text}\n".encode()
    digest = hashlib.sha256(record).hexdigest()
    justification_path = run_dir / OVERRIDE_FILE
    atomic_write_bytes(justification_path, record)
    try:
        _export(data, config.outputs, path.name)
    except BaseException:
        justification_path.unlink(missing_ok=True)
        raise
    _finish(run_dir, path, state, overridden=True)
    recorded = f"by {author} at {when} (UTC); justification in {OVERRIDE_FILE}, SHA-256 `{digest}`"
    lines = [f"- Override: {recorded}" if line == _NO_OVERRIDE else line for line in lines]
    atomic_write_bytes(report_path, ("\n".join(lines) + "\n").encode("utf-8"))
    return digest


PURGED = ("mapping.json", "date-keys.json", REVIEW_NAME, OVERRIDE_FILE)
"""Files of a run that hold original values, deleted by ``purge`` (FR-24, SR-10)."""


def purge_run(run_id: str, layout: DataRootLayout) -> int:
    """Delete the files of *run_id* that hold original values (human-only, FR-24).

    Deleted: the mapping table, the date keys, the review file and any copy of it
    saved in the run folder (another spreadsheet, a Numbers document), the copy of
    the source and any transformed file left in the run folder (a failed check may
    have left values in it). Kept: ``run.json``, ``report.md`` and the state,
    which hold no value, so that the run stays on record and its number is never
    given again. Restore is no longer possible for the run. Returns the number of
    files deleted.
    """
    _, run_dir = find_run(layout, run_id)
    try:
        state = _read_state(run_dir)
    except EnvironmentRefused:  # a run made before the state file existed
        state = RunState("review", {})
    if state.stage == "purged":
        raise EnvironmentRefused("this run was already purged")
    deleted = 0
    for name in PURGED:
        path = run_dir / name
        if path.is_file() or path.is_symlink():
            path.unlink()
            deleted += 1
    for path in _transformed(run_dir, run_id):
        path.unlink()
        deleted += 1
    for path in _review_copies(run_dir, run_id):  # copies of the review (SR-05)
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
        deleted += 1
    copy_dir = run_dir / SOURCE_DIR
    if copy_dir.is_dir():
        deleted += sum(1 for p in copy_dir.iterdir())
        _remove_source_copy(run_dir)
    sync_dir(run_dir)
    _write_state(
        run_dir,
        replace(state, stage="purged"),
    )
    return deleted


@dataclass(frozen=True)
class RestoreOutcome:
    run_id: str
    result: RestoreResult
    report_name: str
    """Name of the restore report in the run folder."""
    restored_to: Path | None = None
    """The restored file, to show it in the Finder."""


def run_in_name(name: str) -> str | None:
    """The last run ID of a file name, where the export wrote it (FR-62); a string of the
    same shape in the original name comes before it."""
    found = [match.group(0) for match in RUN_ID.finditer(name)]
    return found[-1] if found else None


def exported_run(path: Path, config: Config, layout: DataRootLayout) -> str | None:
    """The run of *path*, when it is a file of the outputs folder named with the run ID of
    an existing run (FR-62): it is then checked as the file of this run (FR-45)."""
    parts = path.name.split(".")
    if len(parts) < 3 or not RUN_ID.fullmatch(parts[-2]):
        return None
    try:
        if path.resolve().parent != config.outputs.resolve():
            return None
        find_run(layout, parts[-2])
    except (OSError, EnvironmentRefused):
        return None
    return parts[-2]


def reviewed_run(path: Path, config: Config, layout: DataRootLayout) -> str | None:
    """:func:`exported_run`, only if :func:`check_run` can check it: a run that was purged,
    or whose review was not applied, has no values to look for. The file is then checked
    with the lists of a study, like any other."""
    run_id = exported_run(path, config, layout)
    if run_id is None:
        return None
    try:
        stage = _read_state(find_run(layout, run_id)[1]).stage
    except EnvironmentRefused:
        return None
    return run_id if stage in ("checked", "exported") else None


def restorable_runs(layout: DataRootLayout) -> list[tuple[str, str]]:
    """(run ID, study) of the runs that have a mapping table, the latest first."""
    tables = layout.root.glob("*/runs/*/mapping.json") if layout.root.is_dir() else ()
    found = [
        (run_dir.name, run_dir.parent.parent.name)
        for run_dir in (table.parent for table in tables)
        if RUN_ID.fullmatch(run_dir.name) and not run_dir.is_symlink()
    ]
    return sorted(found, reverse=True)


def _applied_mapping(run_dir: Path, run_id: str, *, purged: str, review: str) -> MappingTable:
    """The mapping table of a run whose review was applied, verified (SR-01), or raise.

    Shared by ``restore`` and ``check --run``: the table must have the SHA-256
    recorded for the run and name this run.
    """
    try:
        stage = _read_state(run_dir).stage
    except EnvironmentRefused:
        stage = "review"
    if stage == "purged":
        raise EnvironmentRefused(purged)
    if stage == "review":
        raise EnvironmentRefused(review)
    info = read_run_info(run_dir)
    try:
        mapping = load_mapping(run_dir / "mapping.json", info.mapping_sha256)
    except MappingError as error:
        raise EnvironmentRefused(str(error)) from None
    if mapping.run_id != run_id:
        raise EnvironmentRefused("the mapping table belongs to another run")
    return mapping


def _to_restore(
    run_id: str, returned: Path, config: Config, layout: DataRootLayout
) -> tuple[Path, MappingTable, Path]:
    """The folder and mapping table of a run, and where *returned* is to be restored; or
    the reason why it cannot be."""
    _, run_dir = find_run(layout, run_id)
    mapping = _applied_mapping(
        run_dir,
        run_id,
        purged="this run was purged: its values can no longer be restored",
        review="the review decisions of this run were not applied: there is nothing to restore",
    )
    if not returned.is_file():
        raise EnvironmentRefused("the returned file does not exist or is not a regular file")
    return run_dir, mapping, restored_path(config.sources, returned.name, run_id)


ALREADY_RESTORED = (
    "a restored file of the same name already exists in the restored folder; nothing was written"
)


def check_restorable(run_id: str, returned: Path, config: Config, layout: DataRootLayout) -> None:
    """Refuse, before anyone is asked to confirm, what :func:`restore_run` would refuse."""
    _, _, destination = _to_restore(run_id, returned, config, layout)
    if destination.exists():
        raise EnvironmentRefused(ALREADY_RESTORED)


def restore_run(
    run_id: str,
    returned: Path,
    config: Config,
    layout: DataRootLayout,
    *,
    now: datetime | None = None,
) -> RestoreOutcome:
    """Restore the original values of *run_id* into a returned file (human-only, FR-23).

    The mapping table is used only if its SHA-256 is the one recorded for the run
    (SR-01). The restored file goes to ``restored/`` in the confidential folder, never
    to the outputs folder (SR-13), and never replaces a file. The codes of the
    neutralised file are the codes of the mapping table: every code in it was
    written into that file. The restore report, in the run folder, names codes
    only (FR-27).
    """
    run_dir, mapping, destination = _to_restore(run_id, returned, config, layout)
    try:
        result = restore_text_file(
            returned, destination, mapping.codes, mapping.codes.keys(), config.outputs
        )
        result = information_apart(result, _read_state(run_dir).property_codes)
    except UnsupportedFormat as error:
        raise EnvironmentRefused(str(error)) from None
    except FileExistsError:
        raise EnvironmentRefused(ALREADY_RESTORED) from None
    except ValueError as error:
        raise EnvironmentRefused(str(error)) from None
    except OSError:
        raise EnvironmentRefused(
            "the returned file cannot be read, or the restored folder cannot be written"
        ) from None
    when = (now or datetime.now(UTC)).astimezone(UTC)
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    report_name, number = f"restore-{stamp}.md", 1
    while (run_dir / report_name).exists():  # two restores in the same second
        number += 1
        report_name = f"restore-{stamp}-{number}.md"
    try:
        atomic_write_bytes(
            run_dir / report_name, restore_report(result, run_id, when).encode("utf-8")
        )
    except OSError:
        # No restored file without its report: the restore can be run again.
        destination.unlink(missing_ok=True)
        raise EnvironmentRefused(
            "the restore report cannot be written in the run folder; nothing was restored"
        ) from None
    return RestoreOutcome(run_id, result, report_name, restored_to=destination)


@dataclass(frozen=True)
class RunCheckOutcome:
    check: CheckResult
    """Blocking findings: denylist terms and values of the run's mapping table."""
    detections: tuple[Finding, ...]
    """New detections, for information: the values of the run were reviewed (FR-40)."""
    file_kept_in_run_folder: bool
    """True when the checked file is the transformed file left in the run folder."""
    list_warnings: tuple[str, ...] = ()


SEVERAL_FILES = (
    "several files of this run are in the run folder and the outputs folder: keep one there,"
    " move the others elsewhere, then start again"
)


def _run_file(run_dir: Path, run_id: str, outputs: Path) -> tuple[Path, bool]:
    left = _transformed(run_dir, run_id)
    try:
        exported = (
            [p for p in outputs.iterdir() if p.is_file() and p.name.split(".")[-2:-1] == [run_id]]
            if outputs.is_dir()
            else []
        )
    except OSError:
        raise EnvironmentRefused("the outputs folder cannot be read") from None
    files = [(p, True) for p in left] + [(p, False) for p in exported]
    if len(files) > 1:
        raise EnvironmentRefused(SEVERAL_FILES)
    if not files:
        raise EnvironmentRefused(
            "the file of this run was not found in the run folder and the outputs folder"
        )
    return files[0]


def _with_added(denylist: Denylist, added: Iterable[tuple[str, str]]) -> Denylist:
    """*denylist* with the terms *added* in the review, searched for in the same way
    by the check before the export and by ``check --run`` (FR-41 b, FR-45)."""
    entries = (DenylistEntry(term, cat, "{ADDED}", (), REVIEW_NAME, 0) for term, cat in added)
    return Denylist((*denylist.entries, *entries), denylist.versions)


def _run_values(table: MappingTable, local_codes: Collection[str]) -> list[RunValue]:
    """The values of a mapping table, searched for by the check. Those replaced only
    where they were detected (*local_codes*, or short values) do not fail it."""
    return [
        RunValue(
            value, table.categories[code], code not in local_codes and searched_everywhere(value)
        )
        for code, value in table.codes.items()
    ]


def check_run(
    run_id: str,
    config: Config,
    layout: DataRootLayout,
    *,
    ner: NerBackend | None,
) -> RunCheckOutcome:
    """Check the file of a run again (FR-45; decision of 16/12/2026).

    The file is the exported file in the outputs folder, or the transformed file
    left in the run folder after a failed check. The study's denylist terms, the
    terms added in the review (those that got a code) and
    the values of the run's mapping table are searched for and fail the check, by
    the same rule as before the export (decision of 28/12/2026);
    new detections are reported for information only, because the values of the
    run were reviewed by a person (FR-40). Nothing is changed or recorded.
    """
    study, run_dir = find_run(layout, run_id)
    mapping = _applied_mapping(
        run_dir,
        run_id,
        purged="this run was purged: its mapping table is gone; check the file with"
        " 'secretum check --study STUDY FILE'",
        review="the review decisions of this run were not applied yet",
    )
    path, kept = _run_file(run_dir, run_id, config.outputs)
    try:
        data = path.read_bytes()
    except OSError:
        raise EnvironmentRefused("the file of this run cannot be read") from None
    lists = load_lists(layout, study)
    state = _read_state(run_dir)
    added = [
        (value, mapping.categories[code])
        for code, value in mapping.codes.items()
        if code in state.added_codes
    ]
    # The run ID added to the name is not data: the name is checked without it.
    # output_name() adds ".<run ID>" just before the extension: remove that one only.
    stem, _, extension = path.name.rsplit(".", 2)
    name = f"{stem}.{extension}"
    file_format = identify(path)
    language = state.language or file_language(data, file_format)
    result = check_file(
        data,
        name,
        file_format,
        _with_added(lists.denylist, added),
        _detector(lists, layout, study, language, ner=ner),
        run_values=_run_values(mapping, state.local_codes),
    )
    blocking = CheckResult(result.denylist_hits, (), result.residual_codes, result.features)
    return RunCheckOutcome(blocking, result.detections, kept, _warnings(lists))
