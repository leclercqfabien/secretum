# Supported files

| Format | Extensions | Status in this build |
| --- | --- | --- |
| Text | `.txt` | Available |
| Markdown | `.md`, `.markdown` | Available |
| CSV | `.csv` | Available |
| Word | `.docx` | Available |
| Excel | `.xlsx` | Available |

Any other file is refused, and so is a file whose content does not match its extension, for example a Word file renamed `.txt` or a PDF renamed `.csv` (FR-61). The message never repeats the file name.

**Pages and Numbers** documents (`.pages`, `.numbers`) are not supported. In Pages, choose **File > Export To > Word**; in Numbers, **File > Export To > Excel**; then use the exported file. Secretum refuses the document before any question or Touch ID request.

## Text and Markdown (FR-55)

The whole text is processed. The encoding and the line endings (Windows CRLF or Unix LF) are kept. Markdown syntax is left as it is.

## CSV (FR-54)

- **Encoding.** UTF-8, with or without byte order mark, and Windows-1252 (the usual encoding of CSV exports from Excel on Windows). A file in another encoding (UTF-16, Mac Roman…) or with unexpected control characters is refused: save it as UTF-8 first. Valid UTF-8 is accepted whatever characters it holds, except control characters other than tab, line breaks and form feed. A file that is not UTF-8 is read as Windows-1252 only if it holds none of the characters that Mac Roman accented letters turn into (`Ž`, `™`, `ˆ`, `ƒ`…); a Mac Roman file whose only accented letters are rarer ones (`ë`, `î`, `ï`) may still be read as Windows-1252, so save Mac files as UTF-8.
- **Delimiter.** Comma, semicolon or tab, read from the first line. If the first line does not settle it (no delimiter, or as many commas as semicolons), the file is refused.
- **Quoting and layout.** Secretum does not rewrite the file with a CSV library. It replaces values in place: quoted fields stay quoted, unquoted fields stay unquoted (an unquoted value may hold the other delimiters, for example a comma in a semicolon-delimited file), and delimiters, line endings and untouched fields stay byte for byte. Values on several lines inside quotes are supported.
- **Cells.** In v1.0 every cell, header included, is processed as free text (decision Q1; per-column rules come in v1.1). Initials are detected in a column whose header contains the word "initiales" or "initials", alone or joined to other words by a space or an underscore (`Patient_Initials`), but not inside a longer word (`Initialisation`) and not "initial" or "initiale", and in the cells on either side of a cell holding a participant number, whatever their header; there, common clinical acronyms are not taken as initials (FR-69). The headers of name, postcode and year columns are read too ([detection](detection.md)). The header is the first row of the sheet: with a title above the table, the cells are read as free text. The allowlist applies to these cells too (FR-05).

## Word (FR-50, FR-51, FR-52)

**What is processed.** The main text and tables, headers and footers, footnotes and endnotes, text boxes, comments and their authors, tracked insertions and deletions and their authors, the display text and the target of hyperlinks (for example a `mailto:` address), field instructions and field results, the alternative text and names of images and shapes, document variables, custom XML data, watermark text, smart tag properties, the items, title and tag of content controls (drop-down lists, combo boxes), the default value, list entries, help and status text of legacy form fields, style names and aliases, the copies of hyperlink targets kept in the document properties, and the core, extended and custom document properties (title, author, last modified by, company, manager…), wherever the package stores them. A value gets the same code in every part of the document.

**How text is replaced.** Word often splits one word into several pieces with different formatting, spell-check marks or revision marks. Secretum rebuilds the text of each paragraph from these pieces, detects on the rebuilt text, and writes the code into the first piece of the value, which keeps its formatting; the rest of the value is removed from the following pieces. A line break or tab inside a replaced value is removed. Paragraphs, styles, numbering, tables, images and every part without a replaced value are left exactly as they were.

**Special cases.**

- A comment's initials are replaced by the same code as its author when the author is replaced.
- The thumbnail picture of the first page that some files carry (`docProps/thumbnail`) is removed, with its relationship and content type entry, because it may show the original text. Word does not need it.
- Link targets, field instructions, template and image names are read with `%20`-style encoding decoded and with underscores read as spaces (except inside e-mail addresses), so `Velmorance%20Pharma` or `Velmorance_Pharma_SOP.dotx` is found; the code is written in place of the encoded text.
- Tables: initials are detected in the cells of a column headed "Initiales" or "Initials" (FR-69). The header row is the row marked "Repeat as header row", or else the first row; cells are matched by grid column, merged and skipped cells counted. In a two-column table without a marked header row, the first column is also read as labels (key/value layout): a value beside "Initiales" is checked for initials, and a value beside a name label ("Nom du patient") is taken as a name (FR-71), in any row; in the first row of such a table, a column header beside a name header ("Nom | Dose") may therefore be replaced as a name, which the review shows, and the names below "Nom" are found only by the language model: mark the first row as a header row in Word. A header of initials, postcodes or years is read for its own column. A header over merged cells counts for every column below it, in Word and in Excel. This includes a title over the whole table: under "Nom du patient" or "Initiales des participants" merged over the first row, every column is read as names or initials, and cells such as "Femme" or "OUI" are replaced too. Write a neutral title, or put it above the table. A header cell of several paragraphs is read with a space between them ("Patient Initials"). When the layout cannot be determined, the cell is read as free text.
- Style identifiers (the internal names that other parts refer to) are kept, so that references stay valid; only the names shown in Word's Styles pane are replaced.
- Pictures are kept as they are: text inside a picture (a scanned signature, a screenshot) is not read in v1.0. Check pictures before sending.

**Content that stops the run (FR-52).** The run stops, before anything is written, if the document contains an embedded object (for example an Excel table pasted as an object), a chart, a SmartArt graphic, ink, an embedded font, an ActiveX control, macros or imported content (alternative format chunk). The message names the kind of content, never a value. Remove that content from a copy of the document (or paste it as plain text or as a picture) and run again.

**Files Secretum refuses.** Password-protected files, damaged packages, files with a document type declaration inside a part, files saved as Strict Open XML, and files whose main document, header, footer, notes or comments part is not recognised as Word text (so that no text can be left unprocessed). Save such a file again in Word as a Word document (.docx). Refusal messages name a kind of content, never a path from inside the file.

## Excel (FR-53)

**What is processed.** Every cell value, in visible and hidden sheets, rows and columns; the text inside formulas (for example `CONCATENATE("Étude ","VLM-2817-202")`) and the last calculated result of text formulas; sheet names; defined names; comments, threaded comments and their authors; headers and footers; hyperlinks (display text and tooltip); data validation messages; AutoFilter criteria; conditional formatting text and formulas (x14 extensions included); table column names, total row labels, calculated column and total row formulas; image names and descriptions; the user name of the file-sharing settings; and the core, extended and custom document properties. In v1.0 every cell is processed as free text (decision Q1). Initials are detected in a column whose first-row header contains the word "initiales" or "initials" (FR-69). A shared string that no cell uses any more once values are replaced is emptied, so the original never stays in the workbook.

**What is kept.** Cell styles, number formats, column widths, hidden and visible states, formulas and every part without a replaced value.

**Special cases.**

- **Dates stored as numbers.** A cell whose number format shows a date (for example `dd/mm/yyyy`) is read as the date it shows (`18/01/2027`). When it is replaced, the cell holds the code as text and keeps its style. Durations and times (`[h]:mm`) are not dates. A date calculated by a formula is kept, because Excel recalculates it.
- **Other numbers** are read as they are stored; a number that is replaced (for example a telephone number stored as a number) becomes text.
- **Sheet names and defined names.** When a sheet is renamed, every formula, defined name and hyperlink that refers to it is rewritten. Defined names and table names cannot contain braces: they take the code without its braces, for example `Liste_Velmorance` becomes `Liste_SPONSOR`. Underscores in names are read as spaces for detection.
- A sheet name cannot be longer than 31 characters or hold `[ ] : * ? / \`. If a replaced name would break these rules, the run stops and nothing is written; shorten the sheet name and run again.
- Mentions in threaded comments are removed when the comment text is replaced (their positions would no longer match); the mentioned person stays in the comment's list of people.
- Every sheet listed by the workbook must be found, and every sheet part must be listed; otherwise the run stops (fail safe).
- Formatting codes of headers and footers (`&C`, `&"Arial,Bold"`, `&12`) are kept and do not hide the values next to them.
- The thumbnail picture is removed, as for Word.

**Content that stops the run (SR-11).** Pivot tables and their caches, charts and chart sheets, links to other workbooks, data connections and query tables, embedded objects, slicers and timelines, data models, rich data types, form and ActiveX controls, macros, and text inside drawing shapes. The message names the kind of content, never a value. Remove that content from a copy of the workbook (for example by pasting a pivot table as values) and run again. A table column name that would be renamed stops the run whenever any formula of the workbook uses a structured reference (`Tableau1[...]`), because Secretum cannot rewrite structured references yet.

## File name (FR-62)

The name of the transformed file is the source name, neutralised like the content, followed by the run ID: `VLM-2817-202_visit-report.docx` becomes `{STUDY_0001}_visit-report.2027-01-12_R0001.docx`. Underscores, and dots between words (`Dr.Marie.Blanc_CRV.docx`), are read as spaces for detection and kept; a dotted date such as `12.01.2027` is still found whole. Hyphens are kept as part of words, because study and site names hold them (`VLM-2817-202`, `Saint-Aurèle`): a name written `Velmorance-Pharma` is found only if that spelling is on the denylist.

## Files that already contain codes (FR-25)

A file that already holds strings shaped like codes (`{SPONSOR}`, `{SITE_01}`…) is refused, because restore could not tell them apart from new codes.
