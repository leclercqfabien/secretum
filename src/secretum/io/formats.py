# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""File format identification (FR-61).

A file is accepted only if its extension is supported in this release and its
content agrees with the extension.
"""

import zipfile
from enum import Enum
from pathlib import Path

__all__ = ["AVAILABLE", "FileFormat", "UnsupportedFile", "identify"]


class FileFormat(Enum):
    TEXT = "text"
    MARKDOWN = "markdown"
    CSV = "csv"
    DOCX = "docx"
    XLSX = "xlsx"


_EXTENSIONS = {
    ".txt": FileFormat.TEXT,
    ".md": FileFormat.MARKDOWN,
    ".markdown": FileFormat.MARKDOWN,
    ".csv": FileFormat.CSV,
    ".docx": FileFormat.DOCX,
    ".xlsx": FileFormat.XLSX,
}

AVAILABLE = frozenset(
    {FileFormat.TEXT, FileFormat.MARKDOWN, FileFormat.CSV, FileFormat.DOCX, FileFormat.XLSX}
)
"""Formats that this build can process, listed one by one: a new format is never
turned on without a decision."""

_BINARY_SIGNATURES = (b"PK\x03\x04", b"%PDF", b"\xd0\xcf\x11\xe0", b"{\\rtf", b"\x89PNG")


class UnsupportedFile(Exception):
    """The file cannot be processed. The message quotes no file name."""


def _zip_has(path: Path, member: str) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return False
    return "[Content_Types].xml" in names and member in names


def identify(path: Path, available: frozenset[FileFormat] = AVAILABLE) -> FileFormat:
    """Return the format of *path*, or raise :class:`UnsupportedFile` (FR-61)."""
    file_format = _EXTENSIONS.get(path.suffix.lower())
    if file_format is None:
        raise UnsupportedFile("this file format is not supported")
    try:
        with path.open("rb") as handle:
            head = handle.read(4096)
    except OSError:
        raise UnsupportedFile("the file cannot be read") from None
    if file_format is FileFormat.DOCX:
        if not _zip_has(path, "word/document.xml"):
            raise UnsupportedFile("the file content does not match its .docx extension")
    elif file_format is FileFormat.XLSX:
        if not _zip_has(path, "xl/workbook.xml"):
            raise UnsupportedFile("the file content does not match its .xlsx extension")
    elif head.startswith(_BINARY_SIGNATURES) or b"\x00" in head:
        raise UnsupportedFile("the file content does not match its text extension")
    if file_format not in available:
        raise UnsupportedFile("this file format is not available in this build of Secretum")
    return file_format
