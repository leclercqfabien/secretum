#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# Install Secretum for the current user, without administrator rights (TR-02).
#
#   scripts/install.sh             install, or update to the version of this copy
#                                  of Secretum; asks for the working folder
#   scripts/install.sh [--data-root DIR] [--sources DIR] [--outputs DIR]
#                                  the same, with these folders, asking nothing
#   scripts/install.sh --uninstall remove the program and its Quick Actions; never
#                                  touches the data folder
#
# The environment is built by uv from uv.lock, with the hash of every package and
# of the spaCy model verified (SR-09). This is the only time Secretum downloads
# anything (SR-08). The folders are recorded in ~/.config/secretum/config.toml (TR-08);
# they are never created, read or changed here.

set -euo pipefail

readonly MIN_MACOS=15
readonly PREFIX="${HOME}/.local/share/secretum"
readonly BIN="${HOME}/.local/bin"
readonly VENV="${PREFIX}/venv"
readonly SERVICES="${HOME}/Library/Services"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly REPO

say() { printf 'secretum install: %s\n' "$*"; }
fail() {
    printf 'secretum install: error: %s\n' "$*" >&2
    exit 1
}

check_host() {
    [ "$(id -u)" != "0" ] || fail "run this script as yourself, not with sudo or as root."
    [ "$(uname -s)" = "Darwin" ] || fail "Secretum runs on macOS only."
    local version major
    version="$(sw_vers -productVersion)"
    major="${version%%.*}"
    case "${major}" in
        '' | *[!0-9]*) fail "cannot read the macOS version (${version})." ;;
    esac
    [ "${major}" -ge "${MIN_MACOS}" ] || fail "macOS ${MIN_MACOS} or later is required (found ${version})."
    command -v uv >/dev/null 2>&1 ||
        fail "uv is not installed. Install it first (see docs/user-guide/installation.md), then run this script again."
    [ -f "${REPO}/uv.lock" ] && [ -f "${REPO}/pyproject.toml" ] ||
        fail "run this script from a complete copy of Secretum (uv.lock not found)."
}

# uv writes .pth files that macOS may flag as hidden when the folder is under
# ~/Documents or synced; Python 3.13 skips hidden .pth files and Secretum then
# cannot start ("No module named 'secretum'").
unhide_pth() {
    command -v chflags >/dev/null 2>&1 || return 0
    local pth
    for pth in "${VENV}"/lib/python*/site-packages/*.pth; do
        [ -e "${pth}" ] || continue
        chflags nohidden "${pth}"
    done
}

install() {
    check_host
    say "building the environment in ${VENV} from uv.lock (hashes verified)..."
    mkdir -p "${PREFIX}" "${BIN}"
    chmod 0700 "${PREFIX}"
    # The secretum wheel is rebuilt from the checkout at each run: without
    # --reinstall-package, uv reuses a cached wheel of the same version number and
    # an update installs the old code (found on the reference Mac, 18/12/2026).
    UV_PROJECT_ENVIRONMENT="${VENV}" uv sync \
        --project "${REPO}" --frozen --no-dev --no-editable \
        --reinstall-package secretum --quiet ||
        fail "uv could not build the environment; nothing was linked."
    unhide_pth
    [ -x "${VENV}/bin/secretum" ] || fail "the secretum command was not built."
    ln -sfn "${VENV}/bin/secretum" "${BIN}/secretum"
    "${BIN}/secretum" --version >/dev/null || fail "the installed command does not start."
    # Folders: asked in the terminal, or given as options; same checks as the command.
    "${VENV}/bin/python" -m secretum.setup_folders "$@" ||
        fail "the folders were not recorded. Run this script again to choose them."
    # Finder Quick Actions (right click on a file): they run secretum with --dialog.
    mkdir -p "${SERVICES}"
    "${VENV}/bin/python" -m secretum.host.quickactions install "${SERVICES}" "${BIN}/secretum" ||
        fail "the Finder Quick Actions could not be written."
    say "installed: $("${BIN}/secretum" --version)"
    say "Finder Quick Actions: right click on a file > Quick Actions > Secretum."
    case ":${PATH}:" in
        *":${BIN}:"*) ;;
        *) say "add ${BIN} to your PATH to type 'secretum' in a terminal (see the installation guide)." ;;
    esac
}

uninstall() {
    if [ -x "${VENV}/bin/python" ] && [ -d "${SERVICES}" ]; then
        "${VENV}/bin/python" -m secretum.host.quickactions remove "${SERVICES}" || true
    fi
    if [ -L "${BIN}/secretum" ] && [ "$(readlink "${BIN}/secretum")" = "${VENV}/bin/secretum" ]; then
        rm -f "${BIN}/secretum"
    fi
    rm -rf "${PREFIX}"
    say "removed. Your folders and ~/.config/secretum/config.toml were not touched."
}

if [ "${1:-}" = "--uninstall" ]; then
    [ "$#" -eq 1 ] || fail "--uninstall takes no other option."
    uninstall
    exit 0
fi
# Options are checked before anything is installed.
folders=()
while [ "$#" -gt 0 ]; do
    case "$1" in
        --data-root | --sources | --outputs)
            [ "$#" -ge 2 ] && [ -n "$2" ] || fail "option $1 needs a folder."
            folders+=("$1=$2")
            shift 2
            ;;
        *) fail "unknown option $1 (use --data-root, --sources, --outputs or --uninstall)." ;;
    esac
done
# macOS ships bash 3.2, where an empty array is an error under "set -u".
install ${folders[@]+"${folders[@]}"}
