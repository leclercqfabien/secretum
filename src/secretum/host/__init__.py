# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Operating system checks, behind a small interface (TR-04).

Only :mod:`secretum.host.macos` knows macOS. Another system gets
:class:`UnsupportedHost`, which fails safe: it cannot confirm disk encryption, so
every command that processes data is refused.
"""

import sys
from pathlib import Path
from typing import Protocol

__all__ = ["AuthenticationCancelled", "Host", "UnsupportedHost", "current_host"]


class AuthenticationCancelled(Exception):
    """The person cancelled the authentication shown by the system: a refusal that they
    chose, so it needs no message."""


class Host(Protocol):
    """What Secretum needs to know about the machine it runs on."""

    def disk_encryption_enabled(self) -> bool:
        """Return True only if full-disk encryption (FileVault) is confirmed on."""
        ...

    def is_cloud_synchronised(self, path: Path) -> bool:
        """Return True if *path* is, or may be, inside a folder synchronised by iCloud Drive."""
        ...

    def authenticate_user(self, reason: str) -> bool:
        """Return True only if the system authenticated the user (Touch ID, SR-06).

        Raises AuthenticationCancelled if the system says that the person cancelled."""
        ...


class UnsupportedHost:
    """A system where Secretum cannot verify its security prerequisites."""

    def disk_encryption_enabled(self) -> bool:
        return False

    def is_cloud_synchronised(self, path: Path) -> bool:
        return False

    def authenticate_user(self, reason: str) -> bool:
        return False


def current_host(home: Path) -> Host:
    """Return the host checks for the running system."""
    if sys.platform == "darwin":
        from secretum.host.macos import MacOSHost

        return MacOSHost(home)
    return UnsupportedHost()
