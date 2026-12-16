# Supported files

| Format | Extensions | Status in this build |
| --- | --- | --- |
| Text | `.txt` | Available |
| Markdown | `.md`, `.markdown` | Available |
| CSV | `.csv` | Available |
| Word | `.docx` | Recognised, not yet available (batch 1, task 7) |
| Excel | `.xlsx` | Recognised, not yet available (batch 1, task 8) |

Any other file is refused, and so is a file whose content does not match its extension, for example a Word file renamed `.txt` or a PDF renamed `.csv` (FR-61). The message never repeats the file name.

## Text and Markdown (FR-55)

The whole text is processed. The encoding and the line endings (Windows CRLF or Unix LF) are kept. Markdown syntax is left as it is.

## CSV (FR-54)

- **Encoding.** UTF-8, with or without byte order mark, and Windows-1252 (the usual encoding of CSV exports from Excel on Windows). A file in another encoding (UTF-16, Mac Roman…) or with unexpected control characters is refused: save it as UTF-8 first. Valid UTF-8 is accepted whatever characters it holds, except control characters other than tab, line breaks and form feed. A file that is not UTF-8 is read as Windows-1252 only if it holds none of the characters that Mac Roman accented letters turn into (`Ž`, `™`, `ˆ`, `ƒ`…); a Mac Roman file whose only accented letters are rarer ones (`ë`, `î`, `ï`) may still be read as Windows-1252, so save Mac files as UTF-8.
- **Delimiter.** Comma, semicolon or tab, read from the first line. If the first line does not settle it (no delimiter, or as many commas as semicolons), the file is refused.
- **Quoting and layout.** Secretum does not rewrite the file with a CSV library. It replaces values in place: quoted fields stay quoted, unquoted fields stay unquoted (an unquoted value may hold the other delimiters, for example a comma in a semicolon-delimited file), and delimiters, line endings and untouched fields stay byte for byte. Values on several lines inside quotes are supported.
- **Cells.** In v1.0 every cell, header included, is processed as free text (decision Q1; per-column rules come in v1.1). Initials are detected in a column whose header contains the word "initiales" or "initials", alone or joined to other words by a space or an underscore (`Patient_Initials`), but not inside a longer word (`Initialisation`) and not "initial" or "initiale", and in the cells on either side of a cell holding a participant number, whatever their header; there, common clinical acronyms are not taken as initials (FR-69). The allowlist applies to these cells too (FR-05).

## File name (FR-62)

The name of the transformed file is the source name, neutralised like the content, followed by the run ID: `VLM-2817-202_visit-report.docx` becomes `{STUDY_0001}_visit-report.2027-01-12_R0001.docx`. Underscores, and dots between words (`Dr.Marie.Blanc_CRV.docx`), are read as spaces for detection and kept; a dotted date such as `12.01.2027` is still found whole. Hyphens are kept as part of words, because study and site names hold them (`VLM-2817-202`, `Saint-Aurèle`): a name written `Velmorance-Pharma` is found only if that spelling is on the denylist.

## Files that already contain codes (FR-25)

A file that already holds strings shaped like codes (`{SPONSOR}`, `{SITE_01}`…) is refused, because restore could not tell them apart from new codes.
