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
import os
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from secretum.check import CheckResult, check_file
from secretum.config import Config, DataRootLayout, load_study_config
from secretum.detect.lists import Denylist, DenylistEntry
from secretum.detect.normalise import normalise_term
from secretum.detect.pipeline import Detector, NerBackend
from secretum.environment import EnvironmentRefused
from secretum.io.formats import FileFormat, identify
from secretum.liststore import LoadedLists, load_lists
from secretum.neutralise import (
    NeutralisedFile,
    neutralise_csv,
    neutralise_docx,
    neutralise_name,
    neutralise_text,
    neutralise_xlsx,
)
from secretum.replace.mapping import CodeBook, save_mapping
from secretum.report import REPORT, ReviewCounts, RunReport, component_versions, render_run_report
from secretum.review import (
    REVIEW_NAME,
    ReviewError,
    ReviewItem,
    read_review,
    review_items,
    write_review,
)
from secretum.runs import RUN_ID, RunInfo, create_run, output_name, read_run_info, write_run_info
from secretum.storage import atomic_write_bytes, write_new_bytes

__all__ = [
    "SOURCE_DIR",
    "CheckOutcome",
    "PreparedRun",
    "RunOutcome",
    "apply_review",
    "check_path",
    "find_run",
    "override_check",
    "prepare_review",
]

SOURCE_DIR = "source"
"""Folder of the run that holds the copy of the source until the export (FR-47)."""

_NEUTRALISERS: dict[FileFormat, Callable[[bytes, Detector, CodeBook], NeutralisedFile]] = {
    FileFormat.TEXT: neutralise_text,
    FileFormat.MARKDOWN: neutralise_text,
    FileFormat.CSV: neutralise_csv,
    FileFormat.DOCX: neutralise_docx,
    FileFormat.XLSX: neutralise_xlsx,
}


@dataclass(frozen=True)
class RunOutcome:
    run_id: str
    check: CheckResult
    exported: bool


@dataclass(frozen=True)
class CheckOutcome:
    check: CheckResult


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


def _write_new(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def _export(data: bytes, outputs: Path, name: str) -> None:
    """Write *name* in the outputs folder, all or nothing; never replace a file."""
    try:
        outputs.mkdir(parents=True, exist_ok=True)
        write_new_bytes(outputs, name, data)
    except FileExistsError:
        raise EnvironmentRefused(
            "a file of the same name already exists in the outputs folder; nothing was"
            " exported, the transformed file and the report stay in the run folder"
        ) from None
    except OSError:
        raise EnvironmentRefused(
            "the outputs folder cannot be written; nothing was exported, the transformed"
            " file and the report stay in the run folder"
        ) from None


def _detector(
    lists: LoadedLists,
    layout: DataRootLayout,
    study: str,
    *,
    ner: NerBackend | None,
    rejected: Collection[tuple[str, str]] = (),
    added: Sequence[tuple[str, str]] = (),
) -> Detector:
    study_config = load_study_config(layout, study)
    return Detector(
        lists.denylist,
        lists.allowlist,
        participant_pattern=study_config.participant_pattern,
        ner=ner,
        rejected=rejected,
        added=added,
    )


def _propose(
    data: bytes, name: str, file_format: FileFormat, detector: Detector, denylist: Denylist
) -> list[ReviewItem]:
    """The replacements proposed for a file and its name, as review items (FR-40)."""
    book = CodeBook(denylist, record=True)
    _NEUTRALISERS[file_format](data, detector, book)
    neutralise_name(name, detector, book)
    return review_items(book.occurrences)


@dataclass(frozen=True)
class PreparedRun:
    run_id: str
    items: int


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
    detector = _detector(lists, layout, study, ner=ner)
    items = _propose(data, source.name, file_format, detector, lists.denylist)

    run_id, run_dir = create_run(layout, study, today)
    copy_dir = run_dir / SOURCE_DIR
    copy_dir.mkdir(mode=0o700)
    write_new_bytes(copy_dir, source.name, data, forbidden=config.outputs)
    write_run_info(
        run_dir,
        RunInfo(run_id, study, hashlib.sha256(data).hexdigest(), "", lists.versions),
    )
    try:
        write_review(run_dir, items, outputs=config.outputs)
    except ReviewError as error:
        raise EnvironmentRefused(str(error)) from None
    return PreparedRun(run_id, len(items))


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


def apply_review(
    run_id: str, config: Config, layout: DataRootLayout, *, ner: NerBackend | None
) -> RunOutcome:
    """Step 2 (human-only): apply the review decisions, replace, check and export."""
    study, run_dir = find_run(layout, run_id)
    info = read_run_info(run_dir)
    if info.mapping_sha256:
        raise EnvironmentRefused("the review decisions of this run were already applied")
    copy, data = _source_copy(run_dir, info)
    file_format = identify(copy)
    lists = load_lists(layout, study)
    if lists.versions != info.list_versions:
        raise EnvironmentRefused(
            "the lists changed since the review file was written; start a new run"
        )
    detector = _detector(lists, layout, study, ner=ner)
    items = _propose(data, copy.name, file_format, detector, lists.denylist)
    try:
        decisions = read_review(run_dir / REVIEW_NAME, items)
    except ReviewError as error:
        raise EnvironmentRefused(str(error)) from None

    rejected = {item.code for item in items if item.code in decisions.rejected}
    reviewed = _detector(
        lists,
        layout,
        study,
        ner=ner,
        # Every spelling of a code has the same normalised form (FR-20), and a
        # denylist match cannot be rejected: the value of the item stands for all.
        rejected={
            (item.category, normalise_term(item.value)) for item in items if item.code in rejected
        },
        added=[(a.term, a.category) for a in decisions.additions],
    )
    book = CodeBook(lists.denylist)
    for item in items:  # accepted values keep the code shown in the review file
        if item.code in rejected:
            book.reserve(item.code)
        else:
            book.seed(item.value, item.category, item.code)
    neutralised = _NEUTRALISERS[file_format](data, reviewed, book)
    name = neutralise_name(copy.name, reviewed, book)
    out_name = output_name(name, run_id)
    mapping_sha256 = save_mapping(book.table(run_id, study), run_dir / "mapping.json")
    write_run_info(
        run_dir, RunInfo(run_id, study, info.source_sha256, mapping_sha256, lists.versions)
    )
    transformed = run_dir / out_name
    _write_new(transformed, neutralised.data)

    # Added terms are searched for by the check like denylist terms (FR-41 b).
    searched = Denylist(
        (
            *lists.denylist.entries,
            *(
                DenylistEntry(a.term, a.category, "{ADDED}", (), REVIEW_NAME, 0)
                for a in decisions.additions
            ),
        ),
        lists.denylist.versions,
    )
    # The run ID added to the name is not data: the name is checked without it.
    result = check_file(neutralised.data, name, file_format, searched, reviewed)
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
        ),
        check=result,
        export_allowed=result.passed,
        participant_pattern_defined=neutralised.participant_pattern_defined,
    )
    _write_new(run_dir / REPORT, render_run_report(report).encode("utf-8"))
    if result.passed:
        _export(neutralised.data, config.outputs, out_name)
        _clean_after_export(run_dir, transformed)
    return RunOutcome(run_id, result, exported=result.passed)


def _clean_after_export(run_dir: Path, transformed: Path) -> None:
    """FR-47: the transformed file and the copy of the source leave the run folder."""
    transformed.unlink()
    copy_dir = run_dir / SOURCE_DIR
    for copy in copy_dir.iterdir():
        copy.unlink()
    copy_dir.rmdir()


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
    study_config = load_study_config(layout, study)
    detector = Detector(
        lists.denylist,
        lists.allowlist,
        participant_pattern=study_config.participant_pattern,
        ner=ner,
    )
    return CheckOutcome(check_file(data, path.name, file_format, lists.denylist, detector))


MAX_JUSTIFICATION = 500
_BLOCKED = "- Export to the outputs folder: blocked by the check"
_NO_OVERRIDE = "- Override: none"


def override_check(
    run_id: str,
    justification: str,
    author: str,
    config: Config,
    layout: DataRootLayout,
    *,
    ner: NerBackend | None,
    now: datetime | None = None,
) -> str:
    """Export the transformed file of a run whose check failed (human-only, FR-46).

    The justification is recorded in the report and the log: it must hold no value
    that Secretum would replace (SR-04), so it is checked like a document first.
    Returns the justification as recorded.
    """
    text = " ".join(justification.split())
    if not 10 <= len(text) <= MAX_JUSTIFICATION:
        raise EnvironmentRefused(
            f"the justification must have 10 to {MAX_JUSTIFICATION} characters"
        )
    study, run_dir = find_run(layout, run_id)
    read_run_info(run_dir)  # a run record, not any folder
    report_path = run_dir / REPORT
    try:
        report = report_path.read_text(encoding="utf-8")
    except OSError:
        raise EnvironmentRefused("the review decisions of this run were not applied") from None
    lines = report.splitlines()
    if _BLOCKED not in lines or _NO_OVERRIDE not in lines:
        raise EnvironmentRefused("the check of this run did not fail, or was already overridden")
    transformed = [
        p for p in run_dir.iterdir() if p.is_file() and p.name.split(".")[-2:-1] == [run_id]
    ]
    if len(transformed) != 1:
        raise EnvironmentRefused("the transformed file is missing from the run folder")
    lists = load_lists(layout, study)
    detector = _detector(lists, layout, study, ner=ner)
    if detector.detect(text).detections:
        raise EnvironmentRefused(
            "the justification holds a value that Secretum would replace; write it without"
            " names, numbers or other values"
        )
    when = (now or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    recorded = f"by {author} at {when} (UTC); justification: {text}"
    report_lines = [f"- Override: {recorded}" if line == _NO_OVERRIDE else line for line in lines]
    atomic_write_bytes(report_path, ("\n".join(report_lines) + "\n").encode("utf-8"))
    data = transformed[0].read_bytes()
    _export(data, config.outputs, transformed[0].name)
    _clean_after_export(run_dir, transformed[0])
    return text
