# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Emulated macOS host for the acceptance tests (loaded only off macOS).

The acceptance tests drive the public command line in a separate process. Off macOS,
this module is put first on ``PYTHONPATH`` so that the process sees a macOS host:

- ``sys.platform`` is ``darwin``;
- the ``fdesetup`` command is answered by ``fdesetup.py`` next to this file, which
  says FileVault is on unless ``ACCEPTANCE_FILEVAULT`` is ``off``;
- the LocalAuthentication framework and the ``_scproxy`` module of macOS Python are
  replaced by the modules next to this file.

Only the operating system is emulated: Secretum's own code runs unchanged.
"""

import os
import subprocess
import sys

sys.platform = "darwin"

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDESETUP = os.path.join(_HERE, "fdesetup.py")
# Read here, in Secretum's process: the command may run with a reduced environment.
_FILEVAULT = os.environ.get("ACCEPTANCE_FILEVAULT", "on")
_Popen = subprocess.Popen


def _emulated(args):
    if isinstance(args, (list, tuple)) and args:
        if os.path.basename(str(args[0])) == "fdesetup":
            return [sys.executable, _FDESETUP, _FILEVAULT, *[str(a) for a in args[1:]]]
    if isinstance(args, str) and os.path.basename(args.split(" ")[0]) == "fdesetup":
        return [sys.executable, _FDESETUP, _FILEVAULT, *args.split(" ")[1:]]
    return args


class _EmulatedPopen(_Popen):
    def __init__(self, args, *rest, **kwargs):
        new = _emulated(args)
        if new is not args:
            kwargs.pop("executable", None)
            kwargs["shell"] = False
        super().__init__(new, *rest, **kwargs)


subprocess.Popen = _EmulatedPopen

# Network witness: with ACCEPTANCE_NET_LOG set, every connection attempt and name
# resolution of the process is written to that file before it is made, so that a test
# can verify that none leaves the loopback address (SRS SR-08), whatever Secretum
# does with it afterwards.
_NET_LOG = os.environ.get("ACCEPTANCE_NET_LOG")
if _NET_LOG:
    import socket

    def _witness(kind, target):
        with open(_NET_LOG, "a", encoding="utf-8") as log:
            log.write(f"{kind}\t{target!r}\n")

    _connect = socket.socket.connect
    _connect_ex = socket.socket.connect_ex
    _getaddrinfo = socket.getaddrinfo

    def _connect_witnessed(self, address):
        _witness("connect", address)
        return _connect(self, address)

    def _connect_ex_witnessed(self, address):
        _witness("connect", address)
        return _connect_ex(self, address)

    def _getaddrinfo_witnessed(host, *args, **kwargs):
        _witness("resolve", host)
        return _getaddrinfo(host, *args, **kwargs)

    _sendto = socket.socket.sendto

    def _sendto_witnessed(self, data, *rest):
        _witness("send", rest[-1])  # the address is the last argument
        return _sendto(self, data, *rest)

    socket.socket.connect = _connect_witnessed
    socket.socket.sendto = _sendto_witnessed
    socket.socket.connect_ex = _connect_ex_witnessed
    socket.getaddrinfo = _getaddrinfo_witnessed
