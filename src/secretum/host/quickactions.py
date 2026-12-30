# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Finder Quick Actions, written by the installer (TR-02, section 5 of the SRS).

Each Quick Action is an Automator service bundle in ``~/Library/Services`` that runs
the installed ``secretum`` command on the selected files with ``--dialog``: the
study is chosen in a list, human-only operations are shown in a macOS dialog and
confirmed by macOS authentication, and the result is shown in a notification or
an alert (decision of 17/12/2026). The bundles hold no value and no path other
than the command's.

Run by the installer: ``python -m secretum.host.quickactions install SERVICES SECRETUM``
or ``... remove SERVICES``.
"""

import plistlib
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from secretum.exitcodes import RESULT_SHOWN

__all__ = ["QUICK_ACTIONS", "QuickAction", "install", "main", "remove", "shell_script"]


@dataclass(frozen=True)
class QuickAction:
    """A Finder Quick Action: its menu name and the command run on each file."""

    name: str
    arguments: str  # the secretum arguments before the selected file


QUICK_ACTIONS = (
    QuickAction("Secretum – Neutralise", "neutralise --dialog"),
    QuickAction("Secretum – Apply review", "neutralise --dialog --review-file"),
    QuickAction("Secretum – Check", "check --dialog"),
    QuickAction("Secretum – Restore", "restore --dialog"),
)


NOT_SHOWN = "Secretum could not start or show its result. Install it again."
"""The only text that macOS shows itself, in the error window of the Quick Action."""


def shell_script(action: QuickAction, secretum: Path) -> str:
    """The zsh script of *action*: the selected files arrive as arguments.

    macOS shows the whole error output of a script that fails in a window of its own,
    on top of the alert of Secretum. The script therefore fails only if Secretum did
    not say that the person has seen the result (FR-81).
    """
    command = shlex.quote(str(secretum))
    # The selected file is passed as it is; for Apply review, Secretum itself checks
    # that it is the review.xlsx of a run folder (found on the reference Mac,
    # 18/12/2026: the folder name alone let another file be taken for the review).
    line = f'{command} {action.arguments} "$f"'
    return (
        "failed=\n"
        'for f in "$@"; do\n'
        f"  output=$({line} 2>&1 >/dev/null) && continue\n"
        f'  case "$output" in *"{RESULT_SHOWN}"*) ;; *) failed=1 ;; esac\n'
        "done\n"
        f'if [ -n "$failed" ]; then echo "{NOT_SHOWN}" >&2; exit 1; fi\n'
    )


def _info(action: QuickAction) -> dict[str, object]:
    return {
        "NSServices": [
            {
                "NSMenuItem": {"default": action.name},
                "NSMessage": "runWorkflowAsService",
                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                "NSSendFileTypes": ["public.item"],
            }
        ]
    }


def _document(action: QuickAction, secretum: Path) -> dict[str, object]:
    return {
        "AMApplicationBuild": "523",
        "AMApplicationVersion": "2.10",
        "AMDocumentVersion": "2",
        "actions": [
            {
                "action": {
                    "AMAccepts": {
                        "Container": "List",
                        "Optional": True,
                        "Types": ["com.apple.cocoa.string"],
                    },
                    "AMActionVersion": "2.0.3",
                    "AMApplication": ["Automator"],
                    "AMParameterProperties": {
                        "COMMAND_STRING": {},
                        "CheckedForUserDefaultShell": {},
                        "inputMethod": {},
                        "shell": {},
                        "source": {},
                    },
                    "AMProvides": {
                        "Container": "List",
                        "Types": ["com.apple.cocoa.string"],
                    },
                    "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
                    "ActionName": "Run Shell Script",
                    "ActionParameters": {
                        "COMMAND_STRING": shell_script(action, secretum),
                        "CheckedForUserDefaultShell": True,
                        "inputMethod": 1,  # as arguments
                        "shell": "/bin/zsh",
                        "source": "",
                    },
                    "BundleIdentifier": "com.apple.RunShellScript",
                    "CFBundleVersion": "2.0.3",
                    "CanShowSelectedItemsWhenRun": False,
                    "CanShowWhenRun": True,
                    "Category": ["AMCategoryUtilities"],
                    "Class Name": "RunShellScriptAction",
                    "InputUUID": "6A4D8F5C-1B7E-4C2A-9E3F-5D0B8A7C6E21",
                    "Keywords": ["Shell", "Script", "Command", "Run", "Unix"],
                    "OutputUUID": "0C9B3E2D-7F4A-4B1C-8D6E-2A5F9C3B1E47",
                    "UUID": "3F2E1D0C-9B8A-4C7D-6E5F-4A3B2C1D0E9F",
                    "UnlocalizedApplications": ["Automator"],
                    "arguments": {},
                    "isViewVisible": 1,
                    "location": "309.000000:253.000000",
                },
                "isViewVisible": 1,
            }
        ],
        "connectors": {},
        "workflowMetaData": {
            "applicationBundleID": "com.apple.finder",
            "applicationBundleIDsByPath": {},
            "applicationPath": "/System/Library/CoreServices/Finder.app",
            "applicationPaths": ["/System/Library/CoreServices/Finder.app"],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing",
            "presentationMode": 15,
            "processesInput": False,
            "serviceApplicationBundleID": "com.apple.finder",
            "serviceApplicationPath": "/System/Library/CoreServices/Finder.app",
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing",
            "serviceProcessesInput": False,
            "systemImageName": "NSActionTemplate",
            "useAutomaticInputType": False,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }


def _bundle(services: Path, action: QuickAction) -> Path:
    return services / f"{action.name}.workflow"


def install(services: Path, secretum: Path) -> list[Path]:
    """Write every Quick Action into *services*, replacing an earlier version."""
    written = []
    for action in QUICK_ACTIONS:
        bundle = _bundle(services, action)
        if bundle.exists():
            shutil.rmtree(bundle)
        contents = bundle / "Contents"
        contents.mkdir(parents=True)
        (contents / "Info.plist").write_bytes(plistlib.dumps(_info(action)))
        (contents / "document.wflow").write_bytes(plistlib.dumps(_document(action, secretum)))
        written.append(bundle)
    return written


def remove(services: Path) -> None:
    """Remove the Quick Actions written by :func:`install`, and nothing else."""
    for action in QUICK_ACTIONS:
        bundle = _bundle(services, action)
        if bundle.exists():
            shutil.rmtree(bundle)


def main(argv: list[str]) -> int:
    """``install SERVICES SECRETUM`` or ``remove SERVICES``; 0 on success."""
    if len(argv) == 3 and argv[0] == "install":
        install(Path(argv[1]), Path(argv[2]))
        return 0
    if len(argv) == 2 and argv[0] == "remove":
        remove(Path(argv[1]))
        return 0
    sys.stderr.write("usage: install SERVICES SECRETUM | remove SERVICES\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
