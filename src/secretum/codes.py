# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Code categories (Appendix A of the SRS) and code syntax (FR-21)."""

import re

__all__ = ["CATEGORIES", "TWO_DIGIT_CATEGORIES", "code_category", "is_valid_code"]

CATEGORIES = frozenset(
    {
        "SPONSOR", "PRODUCT", "STUDY", "SITE", "INVESTIGATOR", "PERSON", "PATIENT", "DATE",
        "EMAIL", "PHONE", "NIR", "ADDRESS", "POSTCODE", "LOCATION", "ID", "INITIALS", "TERM",
        "CRO", "VENDOR",
    }
)  # fmt: skip
"""Categories of Appendix A, in v1.0."""

TWO_DIGIT_CATEGORIES = frozenset({"SITE", "INVESTIGATOR"})

_CODE = re.compile(r"\{(?P<category>[A-Z]+)(?:_(?P<number>[0-9]+))?\}")


def is_valid_code(code: str, *, allow_unnumbered: bool = True) -> bool:
    """Check *code* against FR-21.

    ``{CATEGORY}`` (unnumbered, denylist only) or ``{CATEGORY_N…N}`` with 2 digits
    for SITE and INVESTIGATOR and 4 digits for every other category. Number 0 is
    not used.
    """
    match = _CODE.fullmatch(code)
    if match is None or match["category"] not in CATEGORIES:
        return False
    number = match["number"]
    if number is None:
        return allow_unnumbered
    width = 2 if match["category"] in TWO_DIGIT_CATEGORIES else 4
    return len(number) == width and int(number) > 0


def code_category(code: str) -> str | None:
    """Return the category of a valid code, else None."""
    match = _CODE.fullmatch(code)
    if match is None or not is_valid_code(code):
        return None
    return match["category"]
