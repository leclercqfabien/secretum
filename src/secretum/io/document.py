# SPDX-License-Identifier: EUPL-1.2
# Copyright (c) Fabien Leclercq
"""The texts of a whole file with their table headers, read before the detection (FR-83)."""

from secretum.detect.labels import DocumentText
from secretum.io.csvfile import parse_csv
from secretum.io.docx import WordPackage
from secretum.io.formats import FileFormat
from secretum.io.textfile import decode
from secretum.io.xlsx import ExcelPackage

__all__ = ["document_texts"]


def document_texts(data: bytes, file_format: FileFormat) -> list[DocumentText]:
    """Every text of the file that is read for names, in order."""
    if file_format is FileFormat.DOCX:
        return [
            DocumentText(unit.text, unit.column, unit.beside)
            for unit in WordPackage(data).units()
            if unit.names
        ]
    if file_format is FileFormat.XLSX:
        return [
            DocumentText(unit.text, unit.column)
            for unit in ExcelPackage(data).units()
            if unit.names
        ]
    if file_format is FileFormat.CSV:
        table = parse_csv(decode(data).text)
        header = table.header()
        return [
            DocumentText(
                field.value,
                header[field.column] if field.row > 0 and field.column < len(header) else None,
            )
            for field in table.fields
        ]
    return [DocumentText(decode(data).text)]
