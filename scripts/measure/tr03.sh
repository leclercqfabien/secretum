#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
#
# TR-03 on the reference Mac, run by a person in the Terminal (Touch ID, three times):
# a short rehearsal, then each file apart, so that the memory is given for each one.
#   tr03.sh CHECKOUT PYTHON
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$1" || exit 1
readonly PYTHON="$2" MEASURE="${HERE}/measure_tr03.py"
"${PYTHON}" "${MEASURE}" --small || { echo "Rehearsal failed: stopped."; exit 1; }
"${PYTHON}" "${MEASURE}" --only xlsx
"${PYTHON}" "${MEASURE}" --only docx
echo "FINISHED"
