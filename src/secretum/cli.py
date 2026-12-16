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
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TextIO

from secretum import __version__, netguard
from secretum.config import ConfigError, load_config
from secretum.environment import EnvironmentRefused, prepare
from secretum.exitcodes import DESCRIPTIONS, ExitStatus, help_table
from secretum.host import Host, current_host
from secretum.notice import notice_text, select_language

__all__ = ["CommandResult", "build_parser", "entry", "main"]


@dataclass(frozen=True)
class CommandResult:
    """Outcome of a command. ``message`` is fixed text from Secretum, never data."""

    status: ExitStatus
    message: str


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
        help="override the failed check of this run, with a written justification." + _HUMAN_ONLY,
    )
    check.add_argument(
        "--justification", metavar="TEXT", help="written justification required by --override"
    )

    restore = _subparser(
        commands,
        "restore",
        "put the original values back into a returned text",
        "Restore the original values of a run into a text returned from outside, and "
        "report altered, unknown and missing codes. The restored file is written to the "
        "sources folder, never to the outputs folder." + _HUMAN_ONLY,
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

    return parser


Handler = Callable[[argparse.Namespace], CommandResult]


def _not_implemented(_args: argparse.Namespace) -> CommandResult:
    return CommandResult(
        ExitStatus.NOT_IMPLEMENTED, "this command is not available in this build of Secretum"
    )


HANDLERS: dict[str, Handler] = {
    "propose": _not_implemented,
    "neutralise": _not_implemented,
    "check": _not_implemented,
    "restore": _not_implemented,
    "purge": _not_implemented,
}


def _run(
    args: argparse.Namespace, environ: Mapping[str, str], home: Path, host: Host | None
) -> CommandResult:
    config = load_config(environ, home)
    prepare(config, host if host is not None else current_host(home))
    return HANDLERS[args.command](args)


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
        out.write(json.dumps(summary, ensure_ascii=False) + "\n")
    if result.status is not ExitStatus.OK:
        err.write(f"secretum {command}: {result.message}\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    home: Path | None = None,
    host: Host | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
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

    err.write(notice_text(select_language(environ)) + "\n")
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
    try:
        result = _run(args, environ, home, host)
    except (ConfigError, EnvironmentRefused) as refusal:
        result = CommandResult(ExitStatus.REFUSED, str(refusal))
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
    _emit(result, args.command, args.json, out, err)
    return int(result.status)


def entry() -> None:
    """Console script entry point."""
    sys.exit(main())
