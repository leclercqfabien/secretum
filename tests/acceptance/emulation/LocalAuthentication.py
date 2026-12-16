# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Emulated macOS LocalAuthentication framework (acceptance tests only).

The person's answer is set by ``ACCEPTANCE_TOUCH_ID``: ``approve`` (default) or
``cancel``. It stands for the person at the Mac, never for an agent: the real
framework is the barrier an agent cannot pass (SRS SR-06).
"""

import os

LAPolicyDeviceOwnerAuthentication = 2
LAPolicyDeviceOwnerAuthenticationWithBiometrics = 1
kLAPolicyDeviceOwnerAuthentication = 2
kLAPolicyDeviceOwnerAuthenticationWithBiometrics = 1


class _Context:
    def init(self):
        return self

    def canEvaluatePolicy_error_(self, policy, error):
        return (True, None)

    def evaluatePolicy_localizedReason_reply_(self, policy, reason, reply):
        reply(os.environ.get("ACCEPTANCE_TOUCH_ID", "approve") == "approve", None)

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
