# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""CSV files with their delimiter and quoting preserved (FR-54).

The file is not rewritten by a CSV writer. It is split into fields, each with its
place in the raw text and whether it was quoted; a changed field is written back in
the same place, quoted the same way (a quoted field has exactly one raw form for a
given value). Everything else, delimiters, line endings and unchanged fields
included, stays byte for byte.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

__all__ = ["CsvError", "CsvField", "CsvTable", "parse_csv", "sniff_delimiter"]

DELIMITERS = (",", ";", "\t")


class CsvError(Exception):
    """The CSV text cannot be parsed safely. The message quotes no content."""


@dataclass(frozen=True)
class CsvField:
    """One field: its raw span in the text, its value, quoting, row and column."""

    start: int
    end: int
    value: str
    quoted: bool
    row: int
    column: int

    def raw(self, value: str, delimiter: str, *, quote_if_needed: bool = False) -> str:
        """Raw text of this field holding *value*, quoted like the original.

        An unquoted field stays unquoted; a value that would then hold a quote, a
        line break or the file's own *delimiter* is refused, or quoted when
        *quote_if_needed* (restore writes values that may need quoting).
        """
        if self.quoted:
            return '"' + value.replace('"', '""') + '"'
        if any(c in value for c in ('"', "\r", "\n", delimiter)):
            if quote_if_needed:
                return '"' + value.replace('"', '""') + '"'
            raise CsvError("a replacement would change the structure of the file")
        return value


@dataclass(frozen=True)
class CsvTable:
    """Parsed CSV text."""

    text: str
    delimiter: str
    fields: tuple[CsvField, ...]

    def header(self) -> list[str]:
        return [f.value for f in self.fields if f.row == 0]

    def rebuild(self, values: Sequence[str], *, quote_if_needed: bool = False) -> str:
        """Text with each field's value replaced by *values* (same order as fields)."""
        if len(values) != len(self.fields):
            raise ValueError("one value per field is expected")
        pieces: list[str] = []
        position = 0
        for field, value in zip(self.fields, values, strict=True):
            pieces.append(self.text[position : field.start])
            pieces.append(
                self.text[field.start : field.end]
                if value == field.value
                else field.raw(value, self.delimiter, quote_if_needed=quote_if_needed)
            )
            position = field.end
        pieces.append(self.text[position:])
        return "".join(pieces)


def sniff_delimiter(text: str) -> str:
    """The delimiter among comma, semicolon and tab that splits the header line.

    Counted outside quotes on the first line; ties or absence are refused.
    """
    counts: Counter[str] = Counter()
    in_quotes = False
    for char in text:
        if char == '"':
            in_quotes = not in_quotes
        elif not in_quotes and char in "\r\n":
            break
        elif not in_quotes and char in DELIMITERS:
            counts[char] += 1
    if not counts:
        raise CsvError("the delimiter of the CSV file cannot be determined")
    ranked = counts.most_common()
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        raise CsvError("the delimiter of the CSV file is ambiguous")
    return ranked[0][0]


def parse_csv(text: str, delimiter: str | None = None) -> CsvTable:
    """Split *text* into fields (RFC 4180 quoting, CRLF or LF line ends)."""
    delimiter = delimiter or sniff_delimiter(text)
    fields: list[CsvField] = []
    length = len(text)
    position = 0
    row = column = 0
    while position < length:
        start = position
        if text[position] == '"':
            position += 1
            value_chars: list[str] = []
            while True:
                if position >= length:
                    raise CsvError("a quoted field of the CSV file is not closed")
                char = text[position]
                if char == '"':
                    if position + 1 < length and text[position + 1] == '"':
                        value_chars.append('"')
                        position += 2
                        continue
                    position += 1
                    break
                value_chars.append(char)
                position += 1
            if position < length and text[position] not in (delimiter, "\r", "\n"):
                raise CsvError("text follows a closing quote in the CSV file")
            fields.append(CsvField(start, position, "".join(value_chars), True, row, column))
        else:
            while position < length and text[position] not in (delimiter, "\r", "\n"):
                if text[position] == '"':
                    raise CsvError("a quote appears inside an unquoted CSV field")
                position += 1
            fields.append(CsvField(start, position, text[start:position], False, row, column))
        if position >= length:
            break
        if text[position] == delimiter:
            position += 1
            column += 1
            if position == length:
                fields.append(CsvField(position, position, "", False, row, column))
        else:  # line end
            position += 2 if text.startswith("\r\n", position) else 1
            row += 1
            column = 0
    return CsvTable(text, delimiter, tuple(fields))
