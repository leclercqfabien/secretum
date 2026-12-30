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
# of the spaCy models verified, the build tool included (SR-09). This is the only time
# Secretum downloads anything (SR-08). The folders are recorded in ~/.config/secretum/config.toml (TR-08);
# they are never created, read or changed here.

set -euo pipefail

# PYTHONPATH and the other PYTHON* variables can make Python load other code than the
# code installed here (found on the reference Mac, 28/12/2026): ignored (SR-16).
unset ${!PYTHON*}

readonly MIN_MACOS=15
readonly PREFIX="${HOME}/.local/share/secretum"
readonly BIN="${HOME}/.local/bin"
readonly VENV="${PREFIX}/venv"
readonly SERVICES="${HOME}/Library/Services"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
readonly REPO

# Language of the messages: French on a French system, otherwise English, by the same
# rule as the notice of use (FR-63, FR-76). say and fail take both texts.
readonly LOCALE="${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}"
case "${LOCALE}" in
    [fF][rR]*) readonly FRENCH=1 ;;
    *) readonly FRENCH=0 ;;
esac

# In a terminal: a blank line before each message, wrapped on whole words, and titles
# between lines of dashes as wide as those of the command (FR-76). Elsewhere: one
# plain line per message.
width="$(tput cols 2>/dev/null || true)"
case "${width}" in
    '' | *[!0-9]*) width=80 ;;
esac
[ "${width}" -le 80 ] || width=80
[ "${width}" -ge 40 ] || width=40
readonly WIDTH="${width}"
after_block=0 # 1 when the text just above already ends with a blank line

# The first letter as a capital, except in the name uv (bash 3.2 has no ${text^}).
sentence() {
    case "$1" in
        uv\ * | --*) printf '%s' "$1" ;;
        *) printf '%s%s' "$(printf '%s' "${1:0:1}" | tr '[:lower:]' '[:upper:]')" "${1:1}" ;;
    esac
}
titled() {
    local rule
    rule="$(printf "%${WIDTH}s" '' | tr ' ' '-')"
    printf '\n%s\n%s\n%s\n%s\n\n' "${rule}" "$1" "${rule}" "$(sentence "$2")" | fold -s -w "${WIDTH}"
}
say() {
    local text="$1"
    [ "${FRENCH}" = 0 ] || text="$2"
    if [ -t 1 ]; then
        [ "${after_block}" = 1 ] || printf '\n'
        after_block=0
        printf '%s\n' "$(sentence "${text}")" | fold -s -w "${WIDTH}"
    else
        printf 'secretum install: %s\n' "${text}"
    fi
}
fail() {
    local text="$1" title="Installation stopped" label="error:"
    if [ "${FRENCH}" = 1 ]; then
        text="$2" title="Installation interrompue" label="erreur :"
    fi
    if [ -t 2 ]; then
        titled "${title}" "${text}" >&2
    else
        printf 'secretum install: %s %s\n' "${label}" "${text}" >&2
    fi
    exit 1
}
finished() {
    local text="$1" title="Installation complete"
    [ "${FRENCH}" = 0 ] || { text="$2" title="Installation terminée"; }
    if [ -t 1 ]; then
        titled "${title}" "${text}"
        after_block=1
    else
        printf 'secretum install: %s\n' "${text}"
    fi
}

check_host() {
    [ "$(id -u)" != "0" ] || fail "run this script as yourself, not with sudo or as root." \
        "lancez ce script avec votre compte, sans sudo ni compte root."
    [ "$(uname -s)" = "Darwin" ] || fail "Secretum runs on macOS only." \
        "Secretum fonctionne uniquement sous macOS."
    local version major
    version="$(sw_vers -productVersion)"
    major="${version%%.*}"
    case "${major}" in
        '' | *[!0-9]*) fail "cannot read the macOS version (${version})." \
        "la version de macOS est illisible (${version})." ;;
    esac
    [ "${major}" -ge "${MIN_MACOS}" ] || fail "macOS ${MIN_MACOS} or later is required (found ${version})." \
        "macOS ${MIN_MACOS} ou plus récent est nécessaire (version trouvée : ${version})."
    command -v uv >/dev/null 2>&1 ||
        fail "uv is not installed. Install it first (see docs/user-guide/installation.md), then run this script again." \
        "uv n'est pas installé. Installez-le d'abord (voir docs/user-guide/installation.md), puis relancez ce script."
    local module
    for module in cli setup_folders host/quickactions; do
        [ -f "${REPO}/src/secretum/${module}.py" ] ||
            fail "this copy of Secretum is incomplete (src/secretum/${module}.py is missing). Delete this folder, download Secretum again and run the script of the new folder." \
        "cette copie de Secretum est incomplète (il manque src/secretum/${module}.py). Supprimez ce dossier, téléchargez de nouveau Secretum et lancez le script du nouveau dossier."
    done
    [ -f "${REPO}/uv.lock" ] && [ -f "${REPO}/pyproject.toml" ] ||
        fail "run this script from a complete copy of Secretum (uv.lock not found)." \
        "lancez ce script depuis une copie complète de Secretum (uv.lock introuvable)."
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

# The command: Python in isolated mode, which ignores the PYTHON* variables, the
# current folder and the packages of the user account (SR-16).
write_command() {
    local python="${VENV}/bin/python" quote="'\\''"
    rm -f "${VENV}/bin/secretum"
    printf "#!/bin/sh\nexec '%s' -I -m secretum \"\$@\"\n" "${python//\'/${quote}}" >"${VENV}/bin/secretum"
    chmod 0755 "${VENV}/bin/secretum"
}

# Prints the folder of the package, or fails if it is not inside the environment.
readonly WHERE_INSTALLED='
import pathlib, sys, secretum
folder = pathlib.Path(secretum.__file__).resolve().parent
sys.exit(1) if not folder.is_relative_to(pathlib.Path(sys.prefix).resolve()) else print(folder)
'

# The installed code must be the code of this copy: a build that reuses older or
# incomplete code is stopped here, before the command is written.
check_installed_code() {
    local installed
    installed="$("${VENV}/bin/python" -I -c "${WHERE_INSTALLED}")" ||
        fail "the installed program cannot be read; no command is available until the installation succeeds." \
        "le programme installé est illisible ; aucune commande n'est disponible tant que l'installation n'a pas réussi."
    diff -rq -x __pycache__ -x .DS_Store "${REPO}/src/secretum" "${installed}" >/dev/null ||
        fail "the installed program is not the one in this folder; no command is available until the installation succeeds. Run 'uv cache clean secretum', then this script again." \
        "le programme installé n'est pas celui de ce dossier ; aucune commande n'est disponible tant que l'installation n'a pas réussi. Lancez « uv cache clean secretum », puis de nouveau ce script."
}

sync_environment() {
    UV_PROJECT_ENVIRONMENT="${VENV}" uv sync \
        --project "${REPO}" --frozen --no-dev --no-editable --quiet "$@"
}

install() {
    check_host
    say "Step 1 of 3: installing the components. This can take a few minutes..." \
        "Étape 1 sur 3 : installation des composants. Cela peut prendre quelques minutes..."
    mkdir -p "${PREFIX}" "${BIN}"
    chmod 0700 "${PREFIX}"
    # 1. The components and the build tool, with the hashes of uv.lock. 2. The secretum
    # package, built with that tool: an isolated build would download one without
    # checking any hash (SR-09), so uv is kept offline. The wheel is rebuilt from the
    # checkout at each run: without --reinstall-package, uv reuses a cached wheel of the
    # same version number and an update installs the old code (found on the reference
    # Mac, 18/12/2026). 3. The build tool is removed. --inexact: if a download fails, the
    # version installed before stays usable.
    {
        sync_environment --group build --no-install-project --inexact &&
            sync_environment --group build --offline --no-build-isolation \
                --reinstall-package secretum &&
            sync_environment --offline --no-build-isolation
    } ||
        fail "uv could not build the environment; the command was neither created nor updated." \
        "uv n'a pas pu installer les composants ; la commande n'a été ni créée ni mise à jour."
    unhide_pth
    [ -x "${VENV}/bin/secretum" ] || fail "the secretum command was not built." \
        "la commande secretum n'a pas été construite."
    # On an update, ~/.local/bin/secretum already points here: the command written by
    # uv is removed until the code is checked, so a refused update leaves no command.
    rm -f "${VENV}/bin/secretum"
    check_installed_code
    write_command
    ln -sfn "${VENV}/bin/secretum" "${BIN}/secretum"
    local version # the notice of use is shown once, by this command (FR-63)
    version="$("${BIN}/secretum" --version)" || fail "the installed command does not start." \
        "la commande installée ne démarre pas."
    after_block=1 # the notice of use
    say "Step 2 of 3: choosing the folders." \
        "Étape 2 sur 3 : choix des dossiers."
    [ ! -t 1 ] || printf '\n'
    # Folders: asked in the terminal, or given as options; same checks as the command.
    "${VENV}/bin/python" -I -m secretum.setup_folders "$@" ||
        fail "the folders were not recorded; the cause is shown just above. Correct it, then run this script again." \
        "les dossiers n'ont pas été enregistrés ; la cause est affichée juste au-dessus. Corrigez-la, puis relancez ce script."
    # Finder Quick Actions (right click on a file): they run secretum with --dialog.
    say "Step 3 of 3: creating the Finder Quick Actions." \
        "Étape 3 sur 3 : création des actions rapides du Finder."
    mkdir -p "${SERVICES}"
    "${VENV}/bin/python" -I -m secretum.host.quickactions install "${SERVICES}" "${BIN}/secretum" ||
        fail "the Finder Quick Actions could not be written." \
        "les actions rapides du Finder n'ont pas pu être créées."
    finished "installed: ${version}" \
        "installé : ${version}"
    say "Finder Quick Actions: right click on a file > Quick Actions > Secretum." \
        "Actions rapides du Finder : clic droit sur un fichier > Actions rapides > Secretum."
    case ":${PATH}:" in
        *":${BIN}:"*) ;;
        *) say "add ${BIN} to your PATH to type 'secretum' in a terminal (see the installation guide)." \
        "ajoutez ${BIN} à votre PATH pour taper « secretum » dans un terminal (voir le guide d'installation)." ;;
    esac
}

uninstall() {
    if [ -x "${VENV}/bin/python" ] && [ -d "${SERVICES}" ]; then
        "${VENV}/bin/python" -I -m secretum.host.quickactions remove "${SERVICES}" || true
    fi
    if [ -L "${BIN}/secretum" ] && [ "$(readlink "${BIN}/secretum")" = "${VENV}/bin/secretum" ]; then
        rm -f "${BIN}/secretum"
    fi
    rm -rf "${PREFIX}"
    say "removed. Your folders and ~/.config/secretum/config.toml were not touched." \
        "désinstallé. Vos dossiers et ~/.config/secretum/config.toml n'ont pas été modifiés."
}

if [ "${1:-}" = "--uninstall" ]; then
    [ "$#" -eq 1 ] || fail "--uninstall takes no other option." \
        "--uninstall s'utilise sans autre option."
    uninstall
    exit 0
fi
# Options are checked before anything is installed.
folders=()
while [ "$#" -gt 0 ]; do
    case "$1" in
        --data-root | --sources | --outputs)
            [ "$#" -ge 2 ] && [ -n "$2" ] || fail "option $1 needs a folder." \
        "l'option $1 demande un dossier."
            folders+=("$1=$2")
            shift 2
            ;;
        *) fail "unknown option $1 (use --data-root, --sources, --outputs or --uninstall)." \
        "option inconnue : $1 (utilisez --data-root, --sources, --outputs ou --uninstall)." ;;
    esac
done
# macOS ships bash 3.2, where an empty array is an error under "set -u".
install ${folders[@]+"${folders[@]}"}
