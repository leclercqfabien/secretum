# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS user authentication: Touch ID or the session password (SR-06).

Uses the LocalAuthentication framework through PyObjC, with the policy "device
owner authentication": Touch ID when available, else the session password. The
prompt is shown by macOS itself; Secretum never sees the password.

Any failure (framework missing, policy not available, cancel, timeout) counts as
a refusal (fail safe).
"""

import threading

__all__ = ["TIMEOUT_SECONDS", "authenticate_device_owner"]

TIMEOUT_SECONDS = 120.0


def authenticate_device_owner(reason: str, timeout: float = TIMEOUT_SECONDS) -> bool:
    """Ask macOS to authenticate the user; True only on success.

    *reason* is shown in the macOS dialog: fixed text and a run ID, never a value.
    """
    try:
        from LocalAuthentication import (  # type: ignore[import-not-found]
            LAContext,
            LAPolicyDeviceOwnerAuthentication,
        )
    except ImportError:
        return False
    context = LAContext.alloc().init()
    available, _error = context.canEvaluatePolicy_error_(LAPolicyDeviceOwnerAuthentication, None)
    if not available:
        return False
    done = threading.Event()
    outcome = {"success": False}

    def reply(success: bool, _error: object) -> None:
        outcome["success"] = bool(success)
        done.set()

    context.evaluatePolicy_localizedReason_reply_(LAPolicyDeviceOwnerAuthentication, reason, reply)
    if not done.wait(timeout):
        context.invalidate()
        return False
    return outcome["success"]
