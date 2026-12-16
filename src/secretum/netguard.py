# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Run-time network block (SR-08).

Secretum makes no network connection at run time. :func:`install` adds a Python
audit hook that refuses, inside the Secretum process, every socket operation that
would reach a non-loopback address: connection, datagram send, name resolution and
binding. Loopback addresses (``127.0.0.0/8``, ``::1``, ``localhost``) and Unix
sockets stay allowed, for Ollama on ``127.0.0.1:11434`` (SR-08 (a)).

:func:`install` also disables HTTP proxies for the process (all ``*_proxy``
variables removed, ``no_proxy=*``): a proxy listening on a loopback address would
otherwise relay a request to any host, and Python's ``urllib`` would also pick up
the macOS system proxy settings.

An audit hook cannot be removed once added, so the block cannot be switched off by
a component loaded later. A blocked attempt raises :class:`NetworkBlockedError`
and is counted, so that the command fails even if a component swallows the
exception.

Limits: the hook sees socket operations made through Python's ``socket`` module.
A native library that opens sockets itself, or a child process, is not covered;
those cases are verified by demonstration (SR-08, method D).
"""

import ipaddress
import os
import socket
import sys
import threading
from typing import Any

__all__ = [
    "NetworkBlockedError",
    "install",
    "installed",
    "is_loopback_host",
    "violation_count",
]


class NetworkBlockedError(PermissionError):
    """A non-loopback network operation was attempted at run time."""

    def __init__(self) -> None:
        # The address is deliberately left out: it may derive from document content.
        super().__init__("network access blocked: Secretum makes no network connection (SR-08)")


_LOOPBACK_NAMES = frozenset({"localhost", "localhost.", "ip6-localhost", "ip6-loopback"})
_LOCAL_FAMILIES = frozenset(
    family for family in (getattr(socket, "AF_UNIX", None),) if family is not None
)

_lock = threading.Lock()
_installed = False
_violations = 0


def is_loopback_host(host: object) -> bool:
    """Return True if *host* is a loopback name or address literal.

    Host names other than ``localhost`` are refused without resolution, since the
    resolution itself would use the network.
    """
    if isinstance(host, bytes):
        try:
            host = host.decode("ascii")
        except UnicodeDecodeError:
            return False
    if not isinstance(host, str):
        return False
    name = host.strip().lower()
    if name in _LOOPBACK_NAMES:
        return True
    if name.startswith("[") and name.endswith("]"):
        name = name[1:-1]
    name = name.split("%", 1)[0]  # IPv6 zone index
    try:
        address = ipaddress.ip_address(name)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped.is_loopback
    return address.is_loopback


def _address_allowed(sock: Any, address: Any) -> bool:
    family = getattr(sock, "family", None)
    if family in _LOCAL_FAMILIES:
        return True
    if isinstance(address, tuple) and address:
        return is_loopback_host(address[0])
    return False


def _block() -> None:
    global _violations
    with _lock:
        _violations += 1
    raise NetworkBlockedError()


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if not event.startswith("socket."):
        return
    if event in ("socket.connect", "socket.sendto"):
        if not _address_allowed(args[0], args[1]):
            _block()
    elif event == "socket.sendmsg":
        # address None means a connected socket, already checked at connect.
        if args[1] is not None and not _address_allowed(args[0], args[1]):
            _block()
    elif event == "socket.bind":
        if not _address_allowed(args[0], args[1]):
            _block()
    elif event == "socket.getaddrinfo":
        host = args[0]
        if host is not None and not is_loopback_host(host):
            _block()
    elif event in ("socket.gethostbyname", "socket.gethostbyaddr"):
        if not is_loopback_host(args[0]):
            _block()
    elif event == "socket.getnameinfo":
        sockaddr = args[0]
        if not (isinstance(sockaddr, tuple) and sockaddr and is_loopback_host(sockaddr[0])):
            _block()


def _disable_proxies() -> None:
    # urllib treats every variable named "<scheme>_proxy" as a proxy setting.
    for name in list(os.environ):
        lowered = name.lower()
        if lowered.endswith("_proxy") and lowered != "no_proxy":
            del os.environ[name]
    # "no_proxy=*" also stops urllib from reading the macOS system proxy settings.
    os.environ["no_proxy"] = "*"
    os.environ["NO_PROXY"] = "*"


def install() -> None:
    """Install the network block for the rest of the process. Idempotent."""
    global _installed
    with _lock:
        _disable_proxies()
        if _installed:
            return
        sys.addaudithook(_hook)
        _installed = True


def installed() -> bool:
    """Return True once :func:`install` has run in this process."""
    return _installed


def violation_count() -> int:
    """Number of blocked attempts since the process started."""
    return _violations
