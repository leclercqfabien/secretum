# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""Encoding detection and text files (FR-54, FR-55).

Supported encodings are UTF-8, with or without a byte order mark, and Windows-1252.
Valid UTF-8 is accepted unless it holds C0 control characters other than tab, line
feed, carriage return and form feed. A file that is not valid UTF-8 is read as
Windows-1252 only if every character is printable or one of those four, and none
is a character that Windows-1252 places in 0x80-0x9F but that French or English
text does not use: those are what Mac Roman accented letters turn into (``é`` in
Mac Roman reads as ``Ž``). Otherwise the encoding cannot be determined and the
file is refused. Text is decoded without newline translation, so line endings are
written back unchanged.
"""

import unicodedata
from dataclasses import dataclass

__all__ = ["EncodedText", "EncodingError", "decode", "encode"]

UTF8 = "utf-8"
CP1252 = "cp1252"
_BOM = b"\xef\xbb\xbf"
_UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


class EncodingError(Exception):
    """The encoding cannot be determined, or the text cannot be written back in it."""


@dataclass(frozen=True)
class EncodedText:
    """Decoded text with the encoding needed to write it back identically."""

    text: str
    encoding: str
    bom: bool


_ALLOWED_CONTROLS = "\t\r\n\f"
# Windows-1252 characters of 0x80-0x9F that Mac Roman accented letters decode to and
# that clinical text in French or English does not use (Œ, œ, €, quotes and dashes
# are kept).
_UNLIKELY_CP1252 = frozenset(
    "\u0192\u201e\u2020\u2021\u02c6\u2030\u0160\u2039\u017d\u02dc\u2122\u0161\u203a\u017e\u0178"
)


def _valid_utf8_text(text: str) -> bool:
    """Valid UTF-8 is unambiguous: only C0 controls make it suspect."""
    return not any(ord(c) < 0x20 and c not in _ALLOWED_CONTROLS for c in text)


def _plausible(text: str) -> bool:
    for char in text:
        if char in _ALLOWED_CONTROLS:
            continue
        if char in _UNLIKELY_CP1252:
            return False
        category = unicodedata.category(char)
        if category in ("Cc", "Cs", "Co", "Cn"):
            return False
    return True


def decode(data: bytes) -> EncodedText:
    """Decode UTF-8 (with or without BOM) or Windows-1252; refuse anything else."""
    if data.startswith(_BOM):
        try:
            text = data[len(_BOM) :].decode(UTF8)
        except UnicodeDecodeError:
            raise EncodingError("the file is marked UTF-8 but is not valid UTF-8") from None
        if not _valid_utf8_text(text):
            raise EncodingError("the file holds control characters; its encoding is uncertain")
        return EncodedText(text, UTF8, True)
    if data.startswith(_UTF16_BOMS):
        raise EncodingError("UTF-16 files are not supported; save the file as UTF-8")
    try:
        text = data.decode(UTF8)
    except UnicodeDecodeError:
        pass
    else:
        if _valid_utf8_text(text):
            return EncodedText(text, UTF8, False)
        raise EncodingError("the file holds control characters; its encoding is uncertain")
    try:
        text = data.decode(CP1252)
    except UnicodeDecodeError:
        raise EncodingError("the encoding of the file cannot be determined") from None
    if not _plausible(text):
        raise EncodingError("the encoding of the file cannot be determined")
    return EncodedText(text, CP1252, False)


def encode(text: str, like: EncodedText) -> bytes:
    """Encode *text* as the original file was encoded."""
    try:
        data = text.encode(like.encoding)
    except UnicodeEncodeError:
        raise EncodingError("the result cannot be written in the original encoding") from None
    return (_BOM + data) if like.bom else data
