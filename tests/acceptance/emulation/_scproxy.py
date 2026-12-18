# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Emulated ``_scproxy`` of macOS Python: no system proxy (acceptance tests only)."""


def _get_proxy_settings():
    return {"exclude_simple": False, "exceptions": []}


def _get_proxies():
    return {}
