# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Secretum: neutralise and pseudonymise clinical study documents, then restore them."""

from importlib.metadata import version

# The one source of the version number is pyproject.toml (change-control.md, section 5).
__version__ = version("secretum")
