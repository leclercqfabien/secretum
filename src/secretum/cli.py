# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Entry point of the ``secretum`` command.

Every launch, help included, installs the network block (SR-08) and prints the
notice of use on the standard error (FR-63). Every command returns a documented
exit status and, with ``--json``, prints a summary on the standard output (FR-48).

No message, summary or exception text ever quotes a file name, a path or a value
read from a document: they may hold original values (SR-04, SR-11).
"""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import NoReturn, TextIO

from secretum import __version__, netguard
from secretum.auth import (
    HumanCancelled,
    HumanConfirmationRefused,
    ask_human,
    ask_in_dialog,
    confirm_human,
    confirm_in_dialog,
)
from secretum.check import CheckResult, render_check
from secretum.config import Config, ConfigError, DataRootLayout, load_config
from secretum.detect.lists import ListError
from secretum.detect.pipeline import NerBackend
from secretum.environment import EnvironmentRefused, prepare
from secretum.exitcodes import (
    DESCRIPTIONS,
    FILE_RESTORED,
    RESULT_SHOWN,
    STUDY_ONLY,
    UNSUPPORTED_FILE,
    WINDOW_OPENED,
    ExitStatus,
    help_table,
)
from secretum.host import Host, current_host
from secretum.host.dialog import DialogError, Dialogs, MacOSDialogs
from secretum.io.csvfile import CsvError
from secretum.io.formats import UnsupportedFile, require_supported_extension
from secretum.io.ooxml import UnsupportedContent
from secretum.io.textfile import EncodingError
from secretum.notice import NOTICE, Language, notice_text, notice_title, select_language
from secretum.replace.engine import SourceHasCodes
from secretum.report import REPORT
from secretum.restore import AnomalyKind
from secretum.review import REVIEW_NAME, ReviewError
from secretum.runlog import append_entry, system_user
from secretum.runner import (
    MAX_JUSTIFICATION,
    MIN_JUSTIFICATION,
    apply_review,
    check_path,
    check_run,
    find_run,
    override_check,
    prepare_review,
    purge_run,
    restore_run,
)
from secretum.runs import RUN_ID, RunInfoError
from secretum.studies import InvalidAnswer, StudyDraft, ask_study, create_study, find_studies
from secretum.studies import summary as study_summary
from secretum.terminal import alert_text, block, is_terminal, sentences, terminal_width
from secretum.window import ACTIONS as WINDOW_ACTIONS
from secretum.window import FRENCH, Needs, WindowRequestError, read_request
from secretum.window import answer as window_answer

__all__ = ["CommandResult", "build_parser", "entry", "main"]


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a command. ``message`` is fixed text from Secretum, never data."""

    status: ExitStatus
    message: str
    run_id: str | None = None
    log_note: str | None = None
    """Added to the log entry: the SHA-256 of an override's justification (FR-46),
    never its text. Every other message stays out of the log."""
    detections: tuple[dict[str, str], ...] | None = None
    """Listed in the ``--json`` summary (check --run): category, method and part
    of each new detection, never its value."""
    finder: str | None = None
    """Shorter text for the Finder notification (``--dialog``), without the terminal
    steps of ``message``; also fixed text, never data."""
    title: str | None = None
    """Fixed text shown and logged instead of the description of the status, when that
    one would mislead."""
    cancelled: bool = False
    """The person cancelled in a dialog, or goes on in the window of Secretum.app:
    ``--dialog`` then shows no message (FR-81)."""
    reveal: Path | None = None
    """File written, to show selected in a Finder window (``--dialog``)."""
    data: dict[str, object] | None = None
    """Answer for the window of Secretum.app, which may hold original values: written on
    the standard output, a pipe, and nowhere else (SR-04)."""


class _Parser(argparse.ArgumentParser):
    """Argument parser whose errors never echo the user's arguments.

    A file name given on the command line may hold an original value (for
    example a study code), so argparse's default error message is replaced.
    """

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: invalid command line; see '{self.prog} --help'\n")
        raise SystemExit(int(ExitStatus.USAGE))


_EPILOG = "exit status:\n" + help_table()

_HUMAN_ONLY = (
    " Human-only operation: requires an interactive terminal and macOS "
    "authentication; never available to an agent (SR-06, SR-07)."
)


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        help="print a machine-readable summary on the standard output (for agent skills); "
        "it never contains an original value",
    )
    parser.add_argument(
        "--dialog",
        action="store_true",
        help="for the Finder Quick Actions: confirm human-only operations in a macOS "
        "dialog instead of the terminal, choose the study in a list when --study is not "
        "given, and show the result in a notification",
    )


def _subparser(
    commands: "argparse._SubParsersAction[_Parser]", name: str, summary: str, description: str
) -> _Parser:
    parser = commands.add_parser(
        name,
        help=summary,
        description=description,
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_common(parser)
    return parser


def build_parser() -> _Parser:
    """Build the command-line parser. Every command and option has a help text (FR-65)."""
    parser = _Parser(
        prog="secretum",
        description=(
            "Neutralise sponsor-confidential content and pseudonymise personal data in "
            "clinical study documents, check a file before it is sent, and restore the "
            "original values in a returned text. Everything runs locally; Secretum makes "
            "no network connection."
        ),
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="show the version of Secretum and exit",
    )
    commands = parser.add_subparsers(
        dest="command", metavar="<command>", title="commands", parser_class=_Parser
    )

    propose = _subparser(
        commands,
        "propose",
        "ask the local model for denylist and allowlist proposals",
        "Ask the local model (Ollama on the loopback address) for denylist and allowlist "
        "proposals for a study. Proposals are suggestions only; they are stored in the "
        "study's proposals/ folder and change no list until a person validates them.",
    )
    propose.add_argument("--study", metavar="STUDY", help="study identifier, e.g. STUDY-99")
    propose.add_argument("files", nargs="*", metavar="FILE", help="source documents to read")
    propose.add_argument(
        "--validate",
        metavar="PROPOSAL_FILE",
        help="accept or reject each proposed term, then update the lists." + _HUMAN_ONLY,
    )

    neutralise = _subparser(
        commands,
        "neutralise",
        "detect, review and replace confidential values in a file",
        "First step (with --study and FILE): detect the values to replace, create the run "
        "and its review file, and stop before replacement. Second step (with --run): read "
        "the review decisions, replace, check and export to the outputs folder.",
    )
    neutralise.add_argument("--study", metavar="STUDY", help="study identifier, e.g. STUDY-99")
    neutralise.add_argument("file", nargs="?", metavar="FILE", help="source file to process")
    neutralise.add_argument(
        "--run",
        metavar="RUN_ID",
        help="apply the review decisions of this run, then replace, check and export."
        + _HUMAN_ONLY,
    )
    neutralise.add_argument(
        "--review-file",
        metavar="REVIEW",
        help="the file review.xlsx of a run folder: same as --run with that run (used by"
        " the Finder Quick Action Apply review)." + _HUMAN_ONLY,
    )

    check = _subparser(
        commands,
        "check",
        "check a file or a run before sending",
        "Check any supported file before it leaves the controlled environment (use case "
        "U4), or check the transformed file of a run. Exits with status 1 if a denylist "
        "term, a detection or another blocking element is found.",
    )
    check.add_argument("file", nargs="?", metavar="FILE", help="file to check")
    check.add_argument("--study", metavar="STUDY", help="study whose lists are used")
    check.add_argument("--run", metavar="RUN_ID", help="check the transformed file of this run")
    check.add_argument(
        "--override",
        metavar="RUN_ID",
        help="override the failed check of this run; Secretum asks for a written justification"
        " at the terminal." + _HUMAN_ONLY,
    )
    check.add_argument(
        "--justification",
        metavar="TEXT",
        help="refused: a justification may hold values and is never given on the command line"
        " (shell history); type it when --override asks for it",
    )

    restore = _subparser(
        commands,
        "restore",
        "put the original values back into a returned text",
        "Restore the original values of a run into a text returned from outside, and "
        "report altered, unknown and missing codes. The restored file is written to the "
        "confidential folder, never to the outputs folder." + _HUMAN_ONLY,
    )
    restore.add_argument("--run", metavar="RUN_ID", help="run whose mapping table is used")
    restore.add_argument("file", nargs="?", metavar="FILE", help="returned file to restore")

    purge = _subparser(
        commands,
        "purge",
        "delete a run's mapping table, date keys and review file",
        "Permanently delete the mapping table, date keys and review file of a run. "
        "Copies may remain in backups (Time Machine)." + _HUMAN_ONLY,
    )
    purge.add_argument("--run", metavar="RUN_ID", help="run to purge")

    new_study = _subparser(
        commands,
        "new-study",
        "create the folder, the lists and the settings of a study",
        "Create a study: Secretum asks for its name, the format of its participant numbers "
        "and the first terms of its denylist (sponsor, product, study, sites, "
        "investigators), then creates its folder. The terms are typed at the terminal or in "
        "a dialog, never on the command line. An existing study is never changed." + _HUMAN_ONLY,
    )
    new_study.add_argument("--study", metavar="STUDY", help="study identifier, e.g. STUDY-99")

    window = _subparser(
        commands,
        "window",
        "answer the window of Secretum.app (not for a terminal)",
        "Used by Secretum.app only: reads one JSON request on the standard input and writes"
        " one JSON answer. It refuses to answer in a terminal, because the answer may hold"
        " original values. Creating or completing a study needs macOS authentication.",
    )
    window.add_argument(
        "action",
        metavar="ACTION",
        choices=sorted(WINDOW_ACTIONS),
        help="what the window needs: " + ", ".join(sorted(WINDOW_ACTIONS)),
    )

    return parser


@dataclass(frozen=True)
class Context:
    """What a command handler needs besides its arguments."""

    config: Config
    layout: DataRootLayout
    ner: Callable[[], NerBackend | None]
    today: date
    out: TextIO
    host: Host
    stdin: TextIO
    prompt: TextIO
    dialogs: Dialogs | None = None  # set when started from a Quick Action (--dialog)
    language: Language = "en"

    def confirm(self, operation: str, run_id: str, details: Sequence[str] = ()) -> None:
        """Confirm a human-only operation (SR-06, SR-07), or raise.

        An unknown run is refused first: Touch ID is never asked for nothing.
        """
        find_run(self.layout, run_id)
        self.authenticate(operation, run_id, details)

    def ask(self, operation: str, question: str) -> str:
        """Read a line typed by the user at the terminal or in a dialog (SR-07)."""
        if self.dialogs is not None:
            return ask_in_dialog(operation, question, dialogs=self.dialogs)
        return ask_human(operation, question, stdin=self.stdin, prompt=self.prompt)

    def authenticate(self, operation: str, run_id: str | None, details: Sequence[str]) -> None:
        """Show *details*, then ask for macOS authentication (SR-06)."""
        if self.dialogs is not None:
            confirm_in_dialog(operation, run_id, details, dialogs=self.dialogs, host=self.host)
            return
        confirm_human(
            operation, run_id, details, stdin=self.stdin, prompt=self.prompt, host=self.host
        )


Handler = Callable[[argparse.Namespace, Context], CommandResult]


def _presidio() -> NerBackend | None:
    from secretum.detect.presidio import PresidioNer

    return PresidioNer()


def _show(title: str, text: str, out: TextIO) -> None:
    """Write *text*, as a block with its *title* when a person reads it in a terminal
    (FR-76), otherwise as it is."""
    out.write(block(title, text, terminal_width(out)) if is_terminal(out) else text + "\n")


def _show_warnings(warnings: Sequence[str], args: argparse.Namespace, context: Context) -> None:
    """List warnings on the terminal (FR-05, FR-16): list and line, never the term."""
    if warnings and not args.json:
        _show("Warnings", "\n".join(f"Warning: {warning}" for warning in warnings), context.out)


def _check_summary(check: CheckResult) -> str:
    detections = len(check.detections)
    hits = len(check.denylist_hits)
    return f"{hits} denylist finding(s), {detections} detection finding(s)"


IN_ICLOUD = (
    "the source document is in a folder synchronised by iCloud Drive: its confidential"
    " content is copied outside this Mac"
)
"""Shown, never blocking, by the first step of ``neutralise`` (FR-78)."""

NO_PATTERN = "participant numbers are not detected (no participant_pattern in study.toml)"
"""Shown, never blocking, by the first step of ``neutralise`` (FR-67)."""

REVIEW_FILE_ONLY = (
    "Apply review works only on the file review.xlsx of a run folder"
    " (runs/<run ID>/review.xlsx). Write the decisions in that file and save it under"
    " its own name: a copy, an export or a source document is never read; nothing was"
    " applied"
)


SELECT_REVIEW_FILE = (
    "Select the file review.xlsx of a run folder, saved under its own name; nothing was applied"
)
"""The same, for the alert of the Quick Action."""


def _run_of_review_file(review_file: str) -> str | None:
    """The run of ``runs/<run ID>/review.xlsx``; None for any other file."""
    path = Path(review_file)
    if path.name != REVIEW_NAME or path.parent.parent.name != "runs":
        return None
    return path.parent.name if RUN_ID.fullmatch(path.parent.name) else None


def _neutralise(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.review_file is not None:
        if args.run is not None or args.study is not None or args.file is not None:
            return CommandResult(
                ExitStatus.USAGE, "neutralise --review-file takes no --run, --study or FILE"
            )
        run_id = _run_of_review_file(args.review_file)
        if run_id is None:
            return CommandResult(ExitStatus.USAGE, REVIEW_FILE_ONLY, finder=SELECT_REVIEW_FILE)
        _, run_dir = find_run(context.layout, run_id)
        if Path(args.review_file).resolve() != (run_dir / REVIEW_NAME).resolve():
            return CommandResult(ExitStatus.USAGE, REVIEW_FILE_ONLY, finder=SELECT_REVIEW_FILE)
        args.run = run_id
    if args.run is not None:
        if args.study is not None or args.file is not None:
            return CommandResult(ExitStatus.USAGE, "neutralise --run takes no --study or FILE")
        return _apply_review(args.run, args, context)
    if args.study is None or args.file is None:
        return CommandResult(ExitStatus.USAGE, "neutralise needs --study and a FILE")
    prepared = prepare_review(
        Path(args.file),
        args.study,
        context.config,
        context.layout,
        ner=context.ner(),
        today=context.today,
    )
    in_icloud = context.host.is_cloud_synchronised(Path(args.file))
    notes = [IN_ICLOUD] if in_icloud else []
    if not prepared.participant_pattern_defined:
        notes.append(NO_PATTERN)
    _show_warnings((*prepared.list_warnings, *notes), args, context)
    _, run_dir = find_run(context.layout, prepared.run_id)
    to_decide = f", {prepared.to_decide} of them to decide" if prepared.to_decide else ""
    return CommandResult(
        ExitStatus.OK,
        f"run {prepared.run_id}: {prepared.items} value(s) proposed for replacement{to_decide};"
        " nothing was replaced yet. Review the file review.xlsx in the run folder, then run"
        f" 'secretum neutralise --run {prepared.run_id}' in a terminal"
        # The warnings above are not shown with --json.
        + ("".join(f". Warning: {note}" for note in notes) if args.json else ""),
        prepared.run_id,
        finder=f"{prepared.items} value(s) to review{to_decide}. Next: fill in and save"
        f" review.xlsx, then use Apply review on it ({prepared.run_id})"
        + "".join(f". Warning: {note}" for note in notes),
        reveal=run_dir / REVIEW_NAME,
    )


def _apply_review(run_id: str, args: argparse.Namespace, context: Context) -> CommandResult:
    context.confirm(
        "apply the review decisions",
        run_id,
        [
            "- The decisions of review.xlsx in the run folder are applied: accepted values"
            " and added terms are replaced, rejected values stay in clear text.",
            "- The result is checked, and exported to the outputs folder if the check passes.",
        ],
    )
    outcome = apply_review(run_id, context.config, context.layout, ner=context.ner())
    _show_warnings(outcome.list_warnings, args, context)
    if outcome.check is not None and not args.json:
        _show("Check of the file", render_check(outcome.check), context.out)
    if outcome.exported:
        return CommandResult(
            ExitStatus.OK,
            f"run {outcome.run_id}: check passed; file exported to the outputs folder",
            outcome.run_id,
            finder="Check passed, file exported. Next: send the selected file, and keep"
            f" {outcome.run_id} in its name for Restore",
            reveal=outcome.exported_to,
        )
    summary = "" if outcome.check is None else f" ({_check_summary(outcome.check)})"
    _, run_dir = find_run(context.layout, outcome.run_id)
    return CommandResult(
        ExitStatus.FINDINGS,
        f"run {outcome.run_id}: check failed{summary}; nothing was exported, the file stays"
        " in the run folder; to export it anyway, use 'secretum check --override'",
        outcome.run_id,
        finder=f"Check failed{summary}: nothing was exported. Next: read the selected"
        f" report.md ({outcome.run_id})",
        reveal=run_dir / REPORT,
    )


def _check(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.override is not None:
        return _override(args, context)
    if args.run is not None:
        return _check_run(args, context)
    if args.study is None or args.file is None:
        return CommandResult(ExitStatus.USAGE, "check needs --study and a FILE")
    outcome = check_path(Path(args.file), args.study, context.layout, ner=context.ner())
    _show_warnings(outcome.list_warnings, args, context)
    if not args.json:
        _show("Check of the file", render_check(outcome.check), context.out)
    if outcome.check.passed:
        return CommandResult(ExitStatus.OK, "check passed")
    return CommandResult(ExitStatus.FINDINGS, f"check failed ({_check_summary(outcome.check)})")


def _check_run(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.study is not None or args.file is not None:
        return CommandResult(ExitStatus.USAGE, "check --run takes no --study or FILE")
    outcome = check_run(args.run, context.config, context.layout, ner=context.ner())
    _show_warnings(outcome.list_warnings, args, context)
    noted = len(outcome.detections)
    if not args.json:
        lines = [render_check(outcome.check)]
        if noted:
            lines.append("New detections, for information (the run was reviewed):")
            lines += [f"  - {f.category} ({f.method}) in {f.where}" for f in outcome.detections]
        _show("Check of the file", "\n".join(lines), context.out)
    where = "in the run folder" if outcome.file_kept_in_run_folder else "in the outputs folder"
    note = f"; {noted} new detection(s) to look at" if noted else ""
    listed = tuple(
        {"category": f.category, "method": f.method, "where": f.where} for f in outcome.detections
    )
    if outcome.check.passed:
        return CommandResult(
            ExitStatus.OK,
            f"run {args.run}: check of the file {where} passed"
            f" (denylist and run values only){note}",
            args.run,
            detections=listed,
        )
    return CommandResult(
        ExitStatus.FINDINGS,
        f"run {args.run}: check of the file {where} failed ({_check_summary(outcome.check)}){note}",
        args.run,
        detections=listed,
    )


def _override(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.study is not None or args.file is not None or args.run is not None:
        return CommandResult(ExitStatus.USAGE, "check --override takes no --study, --run or FILE")
    if args.justification is not None:
        return CommandResult(
            ExitStatus.USAGE,
            "the justification is never given on the command line (it would stay in the shell"
            " history): run 'secretum check --override RUN_ID' and type it when asked",
        )
    operation = "override the failed check"
    find_run(context.layout, args.override)
    justification = " ".join(
        context.ask(
            operation,
            f"Justification for overriding the check of run {args.override}"
            f" ({MIN_JUSTIFICATION} to {MAX_JUSTIFICATION} characters, kept in the run folder"
            " only):\n> ",
        ).split()
    )
    if not MIN_JUSTIFICATION <= len(justification) <= MAX_JUSTIFICATION:
        return CommandResult(
            ExitStatus.REFUSED,
            f"the justification must have {MIN_JUSTIFICATION} to {MAX_JUSTIFICATION} characters",
            args.override,
        )
    context.authenticate(
        operation,
        args.override,
        [
            "- The transformed file is exported to the outputs folder although its check failed.",
            f"- Justification: {justification}",
        ],
    )
    digest = override_check(
        args.override, justification, system_user(), context.config, context.layout
    )
    return CommandResult(
        ExitStatus.OK,
        f"run {args.override}: check overridden; file exported to the outputs folder",
        args.override,
        log_note=f"check overridden; justification SHA-256 {digest}",
    )


def _purge(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.run is None:
        return CommandResult(ExitStatus.USAGE, "purge needs --run")
    context.confirm(
        "purge the run",
        args.run,
        [
            "- Deleted from the run folder: the mapping table, the date keys, the review file,"
            " the override justification, the copy of the source and any transformed file.",
            "- Kept: run.json, report.md and state.json. The run can no longer be restored,"
            " reviewed or overridden.",
        ],
    )
    deleted = purge_run(args.run, context.layout)
    return CommandResult(
        ExitStatus.OK,
        f"run {args.run}: purged, {deleted} file(s) deleted; its values can no longer be"
        " restored. Copies may remain in backups (Time Machine)",
        args.run,
    )


_ANOMALIES: tuple[tuple[AnomalyKind, str], ...] = (
    ("missing", "code(s) of the run not found in the returned file"),
    ("altered", "altered code(s)"),
    ("unknown", "unknown code(s)"),
)


def _restore(args: argparse.Namespace, context: Context) -> CommandResult:
    if args.run is None or args.file is None:
        return CommandResult(ExitStatus.USAGE, "restore needs --run and a FILE")
    context.confirm(
        "restore the original values",
        args.run,
        [
            f"- Returned file: {Path(args.file).name}",
            "- The codes of this run found in the returned file are replaced by their"
            " original values.",
            "- The restored file is written to the 'restored' folder of the confidential"
            " folder,"
            " never to the outputs folder; altered codes are left as they are and reported.",
        ],
    )
    outcome = restore_run(args.run, Path(args.file), context.config, context.layout)
    restored = sum(outcome.result.restored.values())
    anomalies = outcome.result.anomalies
    where = (
        "restored file written to the 'restored' folder of the confidential folder; restore"
        f" report {outcome.report_name} in the run folder"
    )
    absent = len(outcome.result.absent_properties)
    note = f"; {absent} absent with the document properties, for information" if absent else ""
    if anomalies:
        kinds = Counter(anomaly.kind for anomaly in anomalies)
        details = ", ".join(f"{kinds[kind]} {text}" for kind, text in _ANOMALIES if kinds[kind])
        return CommandResult(
            ExitStatus.FINDINGS,
            f"run {args.run}: file restored, {restored} code(s);"
            f" to look at: {details}{note}; {where}",
            args.run,
            finder=f"File restored: {restored} code(s). To look at: {details}{note}."
            f" Next: open the selected file and correct it with {outcome.report_name},"
            f" in the folder of run {args.run}",
            title=FILE_RESTORED,
            reveal=outcome.restored_to,
        )
    return CommandResult(
        ExitStatus.OK,
        f"run {args.run}: {restored} code(s) restored{note}; {where}",
        args.run,
        finder=f"{restored} code(s) restored{note}. Next: open the selected file ({args.run})",
        reveal=outcome.restored_to,
    )


NEW_STUDY = "New study\u2026"
"""Last item of the list of studies of Neutralise; not a valid study name."""


def _create_study(name: str | None, context: Context) -> tuple[StudyDraft, int]:
    """Ask for a new study, confirm (human-only) and create it: what was typed and the
    number of terms of its denylist."""
    operation = "create a study"
    draft = ask_study(
        context.layout, lambda question: context.ask(operation, f"{question}\n"), name
    )
    context.authenticate(operation, None, study_summary(draft))
    return draft, create_study(context.layout, draft)


def _new_study(args: argparse.Namespace, context: Context) -> CommandResult:
    draft, count = _create_study(args.study, context)
    return CommandResult(
        ExitStatus.OK,
        f"study created, with {count} term(s) in its denylist; read denylist.txt in the study"
        " folder, and complete it before the first document",
        finder=f"Study created, {count} term(s) in its denylist. Next: read and complete the"
        " selected denylist.txt, then use Neutralise on a document",
        reveal=context.layout.denylist(draft.name),
    )


def _window(args: argparse.Namespace, context: Context) -> CommandResult:
    """One request of the window; a refusal is explained in the language of the Mac."""
    language = context.language
    needs = Needs(
        context.config, context.layout, context.today, context.ner, context.host, language
    )
    try:
        data = window_answer(args.action, read_request(context.stdin, context.out), needs)
    except WindowRequestError as error:
        return CommandResult(ExitStatus.USAGE, str(error))
    except InvalidAnswer as error:
        return CommandResult(ExitStatus.REFUSED, _in_language(str(error), language))
    except UnsupportedContent as error:
        what = "ce document contient un élément que Secretum ne peut pas traiter : "
        return CommandResult(ExitStatus.REFUSED, (what if language == "fr" else "") + str(error))
    except (EnvironmentRefused, SourceHasCodes) as error:
        return CommandResult(ExitStatus.REFUSED, _in_language(str(error), language))
    except HumanCancelled:
        return CommandResult(ExitStatus.NOT_CONFIRMED, "cancelled", cancelled=True)
    run_id = data.get("run")
    return CommandResult(
        ExitStatus.FINDINGS if data.get("exported") is False else ExitStatus.OK,
        "done",
        run_id if isinstance(run_id, str) else None,
        data=data,
    )


def _in_language(message: str, language: Language) -> str:
    return FRENCH.get(message, message) if language == "fr" else message


def _not_implemented(_args: argparse.Namespace, _context: Context) -> CommandResult:
    return CommandResult(
        ExitStatus.NOT_IMPLEMENTED, "this command is not available in this build of Secretum"
    )


HANDLERS: dict[str, Handler] = {
    "propose": _not_implemented,
    "neutralise": _neutralise,
    "check": _check,
    "restore": _restore,
    "purge": _purge,
    "new-study": _new_study,
    "window": _window,
}


def _run(
    args: argparse.Namespace,
    environ: Mapping[str, str],
    home: Path,
    host: Host | None,
    out: TextIO,
    stdin: TextIO,
    prompt: TextIO,
    prepared: list[DataRootLayout],
    dialogs: Dialogs | None = None,
) -> CommandResult:
    config = load_config(environ, home)
    host = host if host is not None else current_host(home)
    layout = prepare(config, host)
    prepared.append(layout)
    if getattr(args, "file", None) is not None:
        # Before any question or authentication: nobody confirms for nothing.
        require_supported_extension(Path(args.file))
    language = select_language(environ)
    context = Context(
        config, layout, _presidio, date.today(), out, host, stdin, prompt, dialogs, language
    )
    if dialogs is not None:
        missing = _complete_from_finder(args, context, dialogs)
        if missing is not None:
            return missing
    return HANDLERS[args.command](args, context)


def _complete_from_finder(
    args: argparse.Namespace, context: Context, dialogs: Dialogs
) -> CommandResult | None:
    """Fill in what a Quick Action cannot pass: the study, or the run of a file."""
    config, layout = context.config, context.layout
    exported_run = _run_of_exported_file(args, config, layout)
    if exported_run is not None:
        # A file that Secretum exported was reviewed: check it as the file of its run
        # (FR-45), not cold (finding on the reference Mac, 18/12/2026).
        args.run, args.file = exported_run, None
    needs_study = args.command in ("neutralise", "check") and (
        getattr(args, "run", None) is None
        and getattr(args, "override", None) is None
        and getattr(args, "review_file", None) is None
    )
    if needs_study and args.study is None and args.file is not None:
        if args.command == "neutralise":
            document = Path(args.file).resolve()
            require_supported_extension(document)  # an alert that says what to do
            if dialogs.open_window(document):
                return CommandResult(
                    ExitStatus.OK,
                    "the document is opened in the window of Secretum; nothing was replaced yet",
                    title=WINDOW_OPENED,
                    cancelled=True,
                )
        studies, set_aside = find_studies(layout)
        note = (
            f"\n\n{set_aside} folder(s) of the data folder not listed: no denylist.txt, or a"
            " name with a space, an accent or another character that is not allowed."
            if set_aside
            else ""
        )
        # Only the first step can wait for a study to be created (FR-79).
        items = [*studies, NEW_STUDY] if args.command == "neutralise" else studies
        if not items:
            return CommandResult(
                ExitStatus.REFUSED,
                "no study found in the data folder; create one with Neutralise, New study"
                + note.replace("\n\n", "; "),
            )
        chosen = dialogs.choose("Secretum", f"Study of {Path(args.file).name}:{note}", items)
        if chosen is None:
            return CommandResult(
                ExitStatus.NOT_CONFIRMED, "no study chosen; nothing was done", cancelled=True
            )
        if chosen == NEW_STUDY:
            return _new_study_for_a_document(args, context)
        args.study = chosen
    if args.command == "restore" and args.run is None and args.file is not None:
        # The run ID is the last one in the name (FR-62: name, run ID, extension); a
        # run-ID-like string in the original name comes before it.
        found = next(reversed(list(RUN_ID.finditer(Path(args.file).name))), None)
        if found is None:
            return CommandResult(
                ExitStatus.USAGE,
                "the run ID is not in the file name; run 'secretum restore --run RUN_ID FILE'",
            )
        args.run = found.group(0)
    return None


def _new_study_for_a_document(args: argparse.Namespace, context: Context) -> CommandResult | None:
    """Create a study, then go on with the document; stop there if the denylist is empty,
    because nothing of the sponsor would be found."""
    draft, count = _create_study(None, context)
    created = CommandResult(ExitStatus.OK, "study created")
    logged = _log(context.layout, "new-study", created)
    if logged.status is not ExitStatus.OK:
        return logged
    if count == 0 and not draft.already_common:
        return CommandResult(
            ExitStatus.OK,
            "study created with an empty denylist; the document was not processed",
            finder="Study created with an empty denylist, document not processed. Next: write"
            " the terms in the selected denylist.txt, then use Neutralise again",
            title=STUDY_ONLY,
            reveal=context.layout.denylist(draft.name),
        )
    args.study = draft.name
    return None


def _run_of_exported_file(
    args: argparse.Namespace, config: Config, layout: DataRootLayout
) -> str | None:
    """The run of the file selected for Check, when it is a file of the outputs folder
    named with the run ID of an existing run (FR-62); otherwise None."""
    if args.command != "check" or args.file is None or args.run is not None:
        return None
    if args.override is not None or args.study is not None:
        return None
    path = Path(args.file)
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


def _run_named(args: argparse.Namespace) -> str | None:
    """The run named by the command line, or by the file to restore, for the log: only
    a string that has the shape of a run ID, never another text."""
    run = getattr(args, "run", None)
    if run is None and args.command == "restore":
        found = list(RUN_ID.finditer(Path(args.file).name))
        run = found[-1].group(0) if found else None
    return run if run is not None and RUN_ID.fullmatch(run) else None


def _emit(result: CommandResult, command: str, as_json: bool, out: TextIO, err: TextIO) -> None:
    if as_json:
        summary = {
            "secretum_version": __version__,
            "command": command,
            "exit_status": int(result.status),
            "status": result.status.name.lower(),
            "description": DESCRIPTIONS[result.status],
            "message": result.message,
        }
        if result.detections is not None:
            summary["detections"] = list(result.detections)
        if result.data is not None:
            summary["data"] = result.data
        if command == "window":
            summary["cancelled"] = result.cancelled
        out.write(json.dumps(summary, ensure_ascii=False) + "\n")
    if is_terminal(err):  # a person: the result is always shown, one statement per line
        title = f"secretum {command} – {result.title or DESCRIPTIONS[result.status]}"
        text = result.message.replace("; ", ";\n")
        err.write(block(title, sentences(text), terminal_width(err)))
    elif result.status is not ExitStatus.OK:
        err.write(f"secretum {command}: {result.message}\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    home: Path | None = None,
    host: Host | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    stdin: TextIO | None = None,
    dialogs: Dialogs | None = None,
) -> int:
    """Run the command line and return the exit status.

    The keyword arguments exist for tests; the installed command uses the real
    environment, home folder and host checks.
    """
    netguard.install()
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else home
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    stdin = sys.stdin if stdin is None else stdin

    language = select_language(environ)
    if is_terminal(err):
        err.write(block(notice_title(language), sentences(NOTICE[language]), terminal_width(err)))
    else:
        err.write(notice_text(language) + "\n")
    err.flush()

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return int(exit_.code) if isinstance(exit_.code, int) else int(ExitStatus.USAGE)
    if args.command is None:
        parser.print_help(err)
        return int(ExitStatus.USAGE)

    violations_before = netguard.violation_count()
    prepared: list[DataRootLayout] = []
    shown = (dialogs or MacOSDialogs()) if args.dialog else None
    try:
        result = _run(args, environ, home, host, out, stdin, err, prepared, shown)
    except UnsupportedFile as refusal:
        result = CommandResult(
            ExitStatus.REFUSED,
            f"{refusal}; nothing was exported",
            _run_named(args),
            title=UNSUPPORTED_FILE,
        )
    except (
        ConfigError,
        EnvironmentRefused,
        ListError,
        UnsupportedContent,
        SourceHasCodes,
        CsvError,
        EncodingError,
        ReviewError,
        RunInfoError,
    ) as refusal:  # their messages quote no value
        result = CommandResult(ExitStatus.REFUSED, str(refusal) + "; nothing was exported")
    except HumanConfirmationRefused as refused:  # nothing was read or changed
        result = CommandResult(
            ExitStatus.NOT_CONFIRMED, str(refused), cancelled=isinstance(refused, HumanCancelled)
        )
    except DialogError as unavailable:
        result = CommandResult(ExitStatus.NOT_CONFIRMED, str(unavailable))
    except netguard.NetworkBlockedError as blocked:
        result = CommandResult(ExitStatus.NETWORK_BLOCKED, str(blocked))
    except KeyboardInterrupt:
        result = CommandResult(ExitStatus.INTERRUPTED, "interrupted; nothing was exported")
    except Exception as error:  # noqa: BLE001 - fail safe, and never quote the error text
        result = CommandResult(
            ExitStatus.INTERNAL_ERROR,
            f"internal error ({type(error).__name__}); nothing was exported",
        )
    if netguard.violation_count() > violations_before:
        # A component may have caught the error: the attempt still fails the command.
        result = CommandResult(ExitStatus.NETWORK_BLOCKED, str(netguard.NetworkBlockedError()))
    if prepared:  # refusals before the data root is checked cannot be logged there
        result = _log(prepared[0], _logged_as(args), result)
    # The window reads nothing but JSON.
    _emit(result, args.command, args.json or args.command == "window", out, err)
    if shown is not None and _show_in_finder(result, args.command, shown) and not is_terminal(err):
        err.write(RESULT_SHOWN + "\n")
    return int(result.status)


def _logged_as(args: argparse.Namespace) -> str:
    return f"window-{args.action}" if args.command == "window" else str(args.command)


def _show_in_finder(result: CommandResult, command: str, dialogs: Dialogs) -> bool:
    """Show the result of a Quick Action; False if macOS could not show it.

    The message never holds an original value (SR-04). A person who cancelled knows it:
    no message (FR-81).
    """
    if result.cancelled:
        return True
    if result.reveal is not None:  # before the alert, which waits for an answer
        dialogs.reveal(result.reveal)
    description = result.title or DESCRIPTIONS[result.status]
    if result.status is ExitStatus.OK:
        text = result.finder if result.finder is not None else f"{description}: {result.message}"
        return dialogs.report(f"Secretum {command}", text, success=True)
    return dialogs.report(
        f"Secretum – {description}", alert_text(result.finder or result.message), success=False
    )


def _log(layout: DataRootLayout, command: str, result: CommandResult) -> CommandResult:
    """Record the operation in the log (FR-43); a log that cannot be written fails it.

    The log holds the fixed description of the exit status, never the command's
    message, which may name a kind of content found in a file (SR-04). If the log
    cannot be written, a failed command keeps its status; a command that succeeded
    ends with status 6, and the message says that its work was done.
    """
    try:
        append_entry(
            layout.logs,
            command,
            result.status.name.lower(),
            (result.title or DESCRIPTIONS[result.status])
            + (f"; {result.log_note}" if result.log_note else ""),
            result.run_id,
        )
    except (OSError, EnvironmentRefused):
        if result.status is ExitStatus.OK:
            return CommandResult(
                ExitStatus.INTERNAL_ERROR,
                f"{result.message}; the work was done but the log cannot be written",
                result.run_id,
            )
        return CommandResult(
            result.status, f"{result.message}; the log cannot be written", result.run_id
        )
    return result


def entry() -> None:
    """Console script entry point."""
    sys.exit(main())
