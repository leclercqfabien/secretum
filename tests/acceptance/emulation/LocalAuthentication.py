# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Emulated macOS LocalAuthentication framework (acceptance tests only).

The person's answer is set by ``ACCEPTANCE_TOUCH_ID``: ``approve`` (default) or
``cancel`` (the reply then carries the error LAErrorUserCancel, as on a Mac when the
person clicks Cancel). It stands for the person at the Mac, never for an agent: the real
framework is the barrier an agent cannot pass (SRS SR-06).
"""

import os

LAPolicyDeviceOwnerAuthentication = 2
LAPolicyDeviceOwnerAuthenticationWithBiometrics = 1
kLAPolicyDeviceOwnerAuthentication = 2
kLAPolicyDeviceOwnerAuthenticationWithBiometrics = 1

# Error codes of the real framework (LAError.h).
LAErrorAuthenticationFailed = -1
LAErrorUserCancel = -2
LAErrorUserFallback = -3
LAErrorSystemCancel = -4
LAErrorAppCancel = -9
LAErrorDomain = "com.apple.LocalAuthentication"


class _Error:
    """What the real framework passes to the reply when the person cancels: an NSError
    of the LocalAuthentication domain with the code LAErrorUserCancel."""

    def code(self):
        return LAErrorUserCancel

    def domain(self):
        return LAErrorDomain

    def localizedDescription(self):
        return "Canceled by user."


class _Context:
    def init(self):
        return self

    def canEvaluatePolicy_error_(self, policy, error):
        return (True, None)

    def evaluatePolicy_localizedReason_reply_(self, policy, reason, reply):
        approved = os.environ.get("ACCEPTANCE_TOUCH_ID", "approve") == "approve"
        reply(approved, None if approved else _Error())

    def invalidate(self):
        return None


class LAContext:
    @classmethod
    def alloc(cls):
        return _Context()

    @classmethod
    def new(cls):
        return _Context()


def __getattr__(name):
    if name.startswith(("LA", "kLA")):
        return 0
    raise AttributeError(name)
