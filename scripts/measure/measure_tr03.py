# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Measure TR-03 on the reference workstation, fictitious STUDY-99 files only.

Run at a real terminal, from the root of a checkout of the commit to measure:

    uv sync --locked --python 3.13.14
    uv run --with python-docx python /path/to/measure_tr03.py [--small | --only docx|xlsx]

Everything is written in a new temporary folder, never in ~/IA. macOS asks for
Touch ID (or the password) once per file: the real authentication is not bypassed.
The time spent answering it is included in the second step. --small is a short
rehearsal on a small fixture. The result, without any value, is printed at the end.
"""

import os
import platform
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import openpyxl

REPO = Path.cwd()
FIXTURES = REPO / "tests" / "fixtures" / "study99"
FILES = [("perf-300-pages.docx", 300), ("perf-5k-rows.xlsx", 600)]


def accept_yellow(review: Path) -> None:
    book = openpyxl.load_workbook(review)
    sheet = book["Review"]
    column = [cell.value for cell in sheet[1]].index("Decision") + 1
    for row in range(2, sheet.max_row + 1):
        cell = sheet.cell(row, column)
        if cell.value is None and cell.fill.fill_type is not None:
            cell.value = "accept"
    book.save(review)


def main() -> int:
    if not (FIXTURES / "generate.py").is_file():
        sys.exit("Run this from the root of a Secretum checkout.")
    root = Path(tempfile.mkdtemp(prefix="secretum-tr03-")).resolve()
    data, sources, outputs = root / "data", root / "sources", root / "outputs"
    study, common = data / "STUDY-99", data / "common"
    for folder in (data, sources, outputs, study, common):
        folder.mkdir(mode=0o700)
    lists = FIXTURES / "lists"
    shutil.copyfile(lists / "common-allowlist.txt", common / "allowlist.txt")
    shutil.copyfile(lists / "denylist.txt", study / "denylist.txt")
    shutil.copyfile(lists / "allowlist.txt", study / "allowlist.txt")
    (study / "study.toml").write_text('participant_pattern = "202-NN-NNN"\n', encoding="utf-8")
    for path in (*common.iterdir(), *study.iterdir()):
        path.chmod(0o600)
    env = os.environ | {
        "SECRETUM_CONFIG": str(root / "config.toml"),
        "SECRETUM_DATA_ROOT": str(data),
        "SECRETUM_SOURCES": str(sources),
        "SECRETUM_OUTPUTS": str(outputs),
    }
    secretum = [sys.executable, "-m", "secretum"]

    small = "--small" in sys.argv
    generate = [sys.executable, str(FIXTURES / "generate.py"), str(root / "generated")]
    subprocess.run(generate + ([] if small else ["--perf"]), check=True, stdout=subprocess.DEVNULL)
    files = FILES
    if "--only" in sys.argv:  # --only docx or --only xlsx
        files = [f for f in FILES if f[0].endswith(sys.argv[sys.argv.index("--only") + 1])]
    if small:
        files = [(next((root / "generated").rglob("*.docx")).name, 300)]

    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    lines = [
        f"commit {commit}",
        f"macOS {platform.mac_ver()[0]} {platform.machine()}, Python {platform.python_version()}",
    ]
    failed = False
    for name, limit in files:
        source = sources / name
        shutil.copyfile(next((root / "generated").rglob(name)), source)
        runs = study / "runs"
        before = set(runs.iterdir()) if runs.is_dir() else set()
        print(f"\n{name}: detection...", flush=True)
        start = time.monotonic()
        first = subprocess.run(
            [*secretum, "neutralise", "--study", "STUDY-99", str(source)], env=env, check=False
        )
        detection = time.monotonic() - start
        new = (set(runs.iterdir()) if runs.is_dir() else set()) - before
        if first.returncode != 0 or len(new) != 1:
            lines.append(f"{name}: first step FAILED, status {first.returncode}")
            failed = True
            continue
        run = new.pop()
        accept_yellow(run / "review.xlsx")
        print(f"{name}: replacement and check, authenticate when macOS asks...", flush=True)
        start = time.monotonic()
        second = subprocess.run(
            [*secretum, "neutralise", "--run", run.name], env=env, check=False
        )
        replacement = time.monotonic() - start
        total = detection + replacement
        # 0: exported; 1: the check found something and the file stays in the run folder.
        met = second.returncode in (0, 1) and total < limit
        failed |= not met
        lines.append(
            f"{name}: detection {detection:.0f} s, replacement and check {replacement:.0f} s, "
            f"total {total:.0f} s, limit {limit} s, status {second.returncode}: "
            f"{'MET' if met else 'NOT MET'}"
        )
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    peak_gb = peak / 1e9 if sys.platform == "darwin" else peak / 1e6
    lines.append(f"largest memory of one process: {peak_gb:.1f} GB")
    print("\n=== TR-03 ===\n" + "\n".join(lines))
    print(f"\nTemporary folder, fictitious data, to delete: {root}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
