# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Emulated ``fdesetup`` of macOS (acceptance tests only).

The first argument is the emulated FileVault state, ``on`` or ``off``.
"""

import sys

state, *arguments = sys.argv[1:]
if arguments == ["status"]:
    print("FileVault is On." if state == "on" else "FileVault is Off.")
    sys.exit(0)
sys.exit(1)
