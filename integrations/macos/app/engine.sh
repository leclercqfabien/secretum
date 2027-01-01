#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# What Secretum.app runs to install, update or remove Secretum (TR-02).
#
#   engine.sh install                  keep the folders already recorded, or use the defaults
#   engine.sh install WORKING_FOLDER   record the three folders inside WORKING_FOLDER
#   engine.sh uninstall                remove the program and its Quick Actions
#   engine.sh current                  succeed only if the Secretum installed is the one of
#                                      this application, compared file by file
#
# It only prepares the environment of scripts/install.sh, which does the work: the uv
# of the application is used, never one of the user, and Python and the uv cache stay
# in the program folder, so that uninstalling leaves nothing behind.

set -euo pipefail

RESOURCES="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly RESOURCES
readonly INSTALLER="${RESOURCES}/secretum/scripts/install.sh"
readonly PREFIX="${HOME}/.local/share/secretum"

# Settings of the user for uv (index, cache, Python) must not change what is installed.
unset ${!UV_*}
export PATH="${RESOURCES}/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export UV_NO_CONFIG=1
export UV_CACHE_DIR="${PREFIX}/cache"
export UV_PYTHON_INSTALL_DIR="${PREFIX}/python"
export UV_PYTHON_PREFERENCE=only-managed
export UV_PYTHON=3.13.14 # its hash is in uv, whose version is set by build.sh
# Certificates of the Mac, so that the proxy of a company network is accepted.
export UV_SYSTEM_CERTS=1

case "${1:-}" in
    install)
        # Needed only during the installation, whether it succeeds or not.
        trap 'rm -rf "${UV_CACHE_DIR}"' EXIT
        # No automatic sleep while downloading: it can cut the network.
        # A closed lid still puts the Mac to sleep.
        if [ -x /usr/bin/caffeinate ]; then
            /usr/bin/caffeinate -i -w $$ >/dev/null 2>&1 &
        fi
        if [ "$#" -ge 2 ]; then
            working="${2%/}"
            /bin/bash "${INSTALLER}" \
                --data-root "${working}/Secretum" \
                --sources "${working}/Confidentiel" \
                --outputs "${working}/Sorties-IA"
        else
            /bin/bash "${INSTALLER}"
        fi
        ;;
    uninstall)
        /bin/bash "${INSTALLER}" --uninstall
        ;;
    current)
        # In doubt, fail: the window then asks for the update. The version number is not
        # enough: two builds can share it.
        [ "$(readlink "${HOME}/.local/bin/secretum")" = "${PREFIX}/venv/bin/secretum" ] || exit 1
        [ -f "${RESOURCES}/secretum/src/secretum/cli.py" ] || exit 1
        # Same comparison as install.sh. More than one Python folder: refused by diff.
        diff -rq -x __pycache__ -x .DS_Store "${RESOURCES}/secretum/src/secretum" \
            "${PREFIX}"/venv/lib/python*/site-packages/secretum >/dev/null 2>&1 || exit 1
        ;;
    *)
        echo "usage: engine.sh install [WORKING_FOLDER] | uninstall | current" >&2
        exit 2
        ;;
esac
