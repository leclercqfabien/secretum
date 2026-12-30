# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""macOS user authentication: Touch ID or the session password (SR-06).

Uses the LocalAuthentication framework through PyObjC, with the policy "device
owner authentication": Touch ID when available, else the session password. The
prompt is shown by macOS itself; Secretum never sees the password.

Any failure (framework missing, policy not available, timeout) counts as a refusal
(fail safe). A cancel is a refusal too, told apart because it needs no message (FR-81).
"""

import importlib
import threading
from typing import Any

from secretum.host import AuthenticationCancelled

__all__ = ["TIMEOUT_SECONDS", "authenticate_device_owner"]

TIMEOUT_SECONDS = 120.0

_USER_CANCEL = -2  # LAErrorUserCancel


def authenticate_device_owner(reason: str, timeout: float = TIMEOUT_SECONDS) -> bool:
    """Ask macOS to authenticate the user; True only on success.

    Raises AuthenticationCancelled if the person cancelled.

    *reason* is shown in the macOS dialog: fixed text and a run ID, never a value.
    """
    try:
        return _authenticate(reason, timeout)
    except AuthenticationCancelled:
        raise
    except Exception:  # noqa: BLE001 - any failure of the framework is a refusal
        return False


def _authenticate(reason: str, timeout: float) -> bool:
    try:
        framework = importlib.import_module("LocalAuthentication")
    except ImportError:
        return False
    policy = framework.LAPolicyDeviceOwnerAuthentication
    context = framework.LAContext.alloc().init()
    available, _error = context.canEvaluatePolicy_error_(policy, None)
    if not available:
        return False
    done = threading.Event()
    outcome = {"success": False, "cancelled": False}

    def reply(success: bool, error: Any) -> None:
        try:
            outcome["success"] = bool(success)
            outcome["cancelled"] = error is not None and error.code() == _USER_CANCEL
        finally:
            done.set()

    context.evaluatePolicy_localizedReason_reply_(policy, reason, reply)
    if not done.wait(timeout):
        context.invalidate()
        return False
    if outcome["cancelled"] and not outcome["success"]:
        raise AuthenticationCancelled
    return outcome["success"]
