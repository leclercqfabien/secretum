#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# Open the window of Secretum.app in the states of a Mac, and check that it stays open.
#
#   check-window.sh SECRETUM_APP
#
# Each state is an empty home folder with a fictitious `secretum` command, beside the code
# of the application, as after an installation. Nothing of the account is read or changed.

set -euo pipefail

[ "$#" -eq 1 ] || { echo "usage: check-window.sh SECRETUM_APP" >&2; exit 2; }
readonly EXECUTABLE="$1/Contents/MacOS/Secretum" SECONDS_OPEN=8
readonly CODE="$1/Contents/Resources/secretum/src/secretum"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
failed=0

# check STATE [SCRIPT [ARGUMENT…]]: SCRIPT is the body of the fictitious command, if there
# is one; ARGUMENT is given to the application. The command must be asked something, except
# in the state "other-code", where the code installed is not the one of the application:
# there it must never be called.
check() {
    local home="${work}/$1" status=0 pid venv packages expected=called called="not called"
    venv="${home}/.local/share/secretum/venv"
    packages="${venv}/lib/python3.13/site-packages"
    mkdir -p "${home}/.local/bin" "${home}/Library/Services/Secretum – Neutralise.workflow"
    if [ "$#" -ge 2 ]; then
        mkdir -p "${venv}/bin" "${packages}"
        cp -R "${CODE}" "${packages}/secretum"
        [ "$1" != "other-code" ] || echo "# other" >>"${packages}/secretum/cli.py"
        printf '#!/bin/bash\ntouch "${HOME}/called"\n%s\n' "$2" >"${venv}/bin/secretum"
        chmod +x "${venv}/bin/secretum"
        ln -s "${venv}/bin/secretum" "${home}/.local/bin/secretum"
    fi
    [ "$#" -ge 2 ] && [ "$1" != "other-code" ] || expected="not called"
    HOME="${home}" "${EXECUTABLE}" "${@:3}" >"${home}/output" 2>&1 &
    pid=$!
    sleep "${SECONDS_OPEN}"
    if kill -0 "${pid}" 2>/dev/null; then
        kill "${pid}"
        wait "${pid}" 2>/dev/null || true
        [ ! -e "${home}/called" ] || called=called
        if [ "${called}" = "${expected}" ]; then
            echo "ok: $1"
        else
            echo "secretum ${called}, expected ${expected}: $1"
            failed=1
        fi
    else
        wait "${pid}" || status=$?
        echo "closed with status ${status}: $1"
        tail -n 20 "${home}/output"
        failed=1
    fi
}

readonly LISTED='{"message": "", "data": {"studies": [{"name": "STUDY-77", "readable": true,
 "families": {"SITE": 2}, "not_applicable": []}], "reviews": [{"run": "2026-12-30_R0001",
 "study": "STUDY-77", "document": "a.docx", "undecided": 1,
 "to_export": false}], "set_aside": 0,
 "notice": "Notice."}}'
readonly REVIEW='{"message": "", "data": {"run": "2026-12-30_R0001", "study": "STUDY-77",
 "document": "a.docx", "text": "Vauban, 14 March 2027\nVauban\n",
 "sections": [{"start": 0, "part": "body"}, {"start": 22, "part": "header"}],
 "marks": [{"start": 0, "length": 6, "code": "{PERSON_0001}"},
  {"start": 8, "length": 13, "code": "{DATE_0001}"}, {"start": 22, "length": 6, "code": "{PERSON_0001}"}],
 "inside": [{"start": 0, "length": 3, "code": "{PERSON_0002}"}],
 "items": [{"id": 3, "category": "PERSON", "code": "{PERSON_0002}", "value": "Vau",
  "occurrences": 1, "locked": false, "to_decide": true, "decision": "", "moved": false}, {"id": 1, "category": "PERSON", "code": "{PERSON_0001}", "value": "Vauban",
  "occurrences": 2, "locked": false, "to_decide": true, "decision": "", "moved": false},
  {"id": 2, "category": "DATE", "code": "{DATE_0001}", "value": "14 March 2027",
  "occurrences": 1, "locked": false, "to_decide": false, "decision": "", "moved": false}],
 "additions": [{"term": "March", "category": "TERM", "places": [[11, 5]]}]}}'
check "not-installed"
check "older-version" 'echo "usage: secretum" >&2; exit 2'
check "refused" 'cat >/dev/null; echo '"'"'{"message": "Automatic test of the window: nothing to do", "cancelled": false}'"'"'; exit 3'
check "studies" "cat >/dev/null; cat <<'JSON'
${LISTED}
JSON"
check "other-code" "cat >/dev/null; cat <<'JSON'
${LISTED}
JSON"
check "review" "cat >/dev/null
if [ \"\$2\" = review ]; then cat <<'JSON'
${REVIEW}
JSON
else cat <<'JSON'
${LISTED}
JSON
fi" --review 2026-12-30_R0001
exit "${failed}"
