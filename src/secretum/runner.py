# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Neutralise a file in a run, check it and export it (FR-41, FR-47, SR-11).

The transformed file is written in the run folder. It is copied to the outputs
folder only after a passed check, then deleted from the run folder (FR-47). On a
failed check, or on any error, nothing is written to the outputs folder (SR-11).

In batch 1, every detection is accepted; the review file comes in batch 2.
"""

import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from secretum.check import CheckResult, check_file
from secretum.config import Config, DataRootLayout, load_study_config
from secretum.detect.pipeline import Detector, NerBackend
from secretum.environment import EnvironmentRefused
from secretum.io.formats import FileFormat, identify
from secretum.liststore import load_lists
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
from secretum.runs import RunInfo, create_run, output_name, write_run_info
from secretum.storage import write_new_bytes

__all__ = ["CheckOutcome", "RunOutcome", "check_path", "neutralise_path"]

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


def neutralise_path(
    source: Path,
    study: str,
    config: Config,
    layout: DataRootLayout,
    *,
    ner: NerBackend | None,
    today: date,
) -> RunOutcome:
    """Neutralise *source* in a new run, check the result and export it if it passes."""
    data = _read_source(source, config)
    file_format = identify(source)
    lists = load_lists(layout, study)
    study_config = load_study_config(layout, study)
    detector = Detector(
        lists.denylist,
        lists.allowlist,
        participant_pattern=study_config.participant_pattern,
        ner=ner,
    )
    book = CodeBook(lists.denylist)
    neutralised = _NEUTRALISERS[file_format](data, detector, book)
    name = neutralise_name(source.name, detector, book)

    source_sha256 = hashlib.sha256(data).hexdigest()
    run_id, run_dir = create_run(layout, study, today)
    out_name = output_name(name, run_id)
    mapping_sha256 = save_mapping(book.table(run_id, study), run_dir / "mapping.json")
    write_run_info(
        run_dir,
        RunInfo(
            run_id,
            study,
            source_sha256,
            mapping_sha256,
            lists.versions,
        ),
    )
    transformed = run_dir / out_name
    _write_new(transformed, neutralised.data)

    # The run ID added to the name is not data: the name is checked without it.
    result = check_file(neutralised.data, name, file_format, lists.denylist, detector)
    # The report is written before the export (FR-42): a run never leaves a file in
    # the outputs folder without its report. It records the check's decision; if
    # the export then fails, the transformed file stays in the run folder.
    report = RunReport(
        run_id=run_id,
        source_sha256=source_sha256,
        mapping_sha256=mapping_sha256,
        versions=component_versions(None if ner is None else ner.model_version or "unknown"),
        list_versions=lists.versions,
        replacements=neutralised.counts,
        review=ReviewCounts(accepted=sum(neutralised.counts.values())),
        check=result,
        export_allowed=result.passed,
        participant_pattern_defined=neutralised.participant_pattern_defined,
    )
    _write_new(run_dir / REPORT, render_run_report(report).encode("utf-8"))
    if result.passed:
        _export(neutralised.data, config.outputs, out_name)
        transformed.unlink()
    return RunOutcome(run_id, result, exported=result.passed)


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
