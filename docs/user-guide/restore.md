# Restore

`restore` puts the original values back into a text returned from outside, with the mapping table of the run that produced the neutralised file. It is a human-only operation (SR-06, SR-07): the command shows the returned file name and what it will do, then asks for Touch ID or your session password, and no agent can run it.

```
secretum restore --run 2027-01-12_R0001 ~/Downloads/summary.txt
```

The run must have applied its review decisions (`neutralise --run`), and must not have been purged. The command exits with status 0 if every code was restored, and with status 1 if anomalies were found: the restored file is written all the same, and the anomalies are listed in the restore report.

## In the window of Secretum.app (FR-90)

1. Open **Secretum** and drop the document that came back on **Restore a document**.
2. If its name still holds the run ID, macOS asks for Touch ID at once. Otherwise choose the run: it is the number that was in the name of the document you sent, for example `2026-12-31_R0004`. With a wrong run, the values would be wrong.
3. The Finder shows the restored file, and again when you click **Done**. The window gives the number of values put back and the codes to look at.

## What is restored (FR-23)

Only a code written exactly as in the mapping table, for example `{SITE_01}`, is replaced by its original value. A denylist code is restored to the term of its denylist line.

Everything else that looks like a code is reported, and left as it is in the restored text. Secretum never guesses:

| Anomaly | Example | Meaning |
| --- | --- | --- |
| altered | `{SITE_2}`, `{Site_01}`, `{ SITE_03 }`, `{CENTRE_04}`, `INVESTIGATOR_01}` | The model changed a code of the run: number of digits, case, spaces, translated category, missing brace. The report gives the likely code. |
| unknown | `{SITE_07}` | A well-formed code that is not in the mapping table. |
| missing | `{INVESTIGATOR_02}` | A code of the neutralised file that is absent from the returned text, even in an altered form. A code that stood only in the document properties is not an anomaly: see below. |

Correct altered codes by hand in the restored file, using the report.

A code that stood only in the document properties (title, author, company) and is absent from the returned file is given as information: some applications remove the properties, and nothing is missing from the text. A code absent from the text, the headers, the footers, the notes or the comments stays an anomaly. For a run made with a version before 0.1.0b2, Secretum does not know where the codes stood, so every absent code is an anomaly.

With the Quick Action, the message gives the number of codes restored and what to look at, and the Finder shows the restored file, with or without anomalies.

## Restore report (FR-27)

The report is written to the run folder, as `restore-<date and time>.md` (UTC). It gives the run ID, the number of codes restored per category, the list of anomalies, and the codes absent with the document properties. It names codes only, never an original value. An empty section says so ("None.", "No anomalies found.").

## Formats and destination (FR-26, SR-13)

In this build, text, Markdown and CSV files (`.txt`, `.md`, `.csv`) in UTF-8 or Windows-1252 can be restored; the encoding, the byte order mark, if any, and every line ending are kept exactly as they were. A returned file whose encoding cannot be determined, or whose restored values cannot be written in its encoding, is refused and nothing is written. A CSV file is restored field by field, so a restored value never spills into the next field; a value that now holds the delimiter, a quote or a line break is written in quotes, and the rest of the file stays as it was returned. A returned CSV file that cannot be read as CSV (for example an unclosed quote) is refused. Word and Excel files (`.docx`, `.xlsx`) are restored in every part Secretum neutralised: body, tables, headers and footers, notes, comments, tracked changes, hyperlinks, fields, alternative text and document properties for Word; cells, formulas, sheet names, comments, headers and footers and properties for Excel. A code that the returned document spreads over several formatting runs is restored once, with the formatting of its first run, and the rest of the package is kept as it was returned. A returned Word or Excel file that cannot be read as a package is refused and nothing is written. Three known limits: an Excel date cell that held a date value comes back as text in the form `dd/mm/yyyy`, not as a date value, so reapply the date format if needed; a defined name of an Excel workbook keeps its code without braces (for example `Liste_SPONSOR`), because a defined name cannot hold braces, so rename it by hand if needed; and a value restored into a hyperlink target is written as it was stored, so a target that held spaces encoded as `%20` gets plain spaces back. As for text, a variant spelling of a denylist term comes back as the term written in the denylist (FR-23). The restored file is written to the `restored/` sub-folder of the confidential folder, named `<returned name>.restored-<run ID>.<ext>`, without repeating the run ID that the export put in the name (`notes.<run ID>.md` gives `notes.restored-<run ID>.md`), with mode 0600; any folder Secretum creates for it has mode 0700. It is never written to the outputs folder: the folder is recognised by its identity on disk, not only by its name, so another spelling of the same folder or a link to it is refused too, before any folder is created. The file is written whole or not at all, and an existing restored file is never overwritten.

If you edited the returned file in Pages or Numbers, export it to Word (`.docx`) or Excel (`.xlsx`) before you restore it: `.pages` and `.numbers` files are refused ([supported files](formats.md)). Keep the run ID in the file name. Pages removes the document properties (title, author, company) from the file it exports: codes that stood only there are listed as information, not as anomalies, and the rest of the file is restored.

Before restoring, Secretum checks that the mapping table has not changed since the run (SR-01). The restored file is written to `restored/` in the confidential folder, named `<returned name>.restored-<run ID>.<extension>`, the run ID written once; it never replaces a file: if a file of that name exists, nothing is written. If the restore report cannot be written, the restored file is removed and you can run the command again. Two restores in the same second get two reports (`restore-<date and time>-2.md`).
