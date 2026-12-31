# Review file (FR-40)

Before replacement, Secretum lists what it proposes to replace in a review file, `runs/<run ID>/review.xlsx` in the study folder of the data root. You open it in Numbers or Excel, write your decisions, save it, then apply them with `secretum neutralise --run <run ID>`, a human-only operation confirmed by Touch ID or your session password (SR-06, SR-07).

> `secretum neutralise --study STUDY FILE` creates the run and this file, and replaces nothing. A rejected value stays in clear text in the exported file and does not fail the check; an added term is replaced wherever it appears, and searched for by the check like a denylist term. After the review, the check of the second step does not stop on a new detection in a paragraph or cell that holds a code, because replacing values by codes changes the sentence the model reads and you have already seen the source: such detections are listed in the report under "Detections next to codes, not accepted in the review (not blocking)", by part and category (the line of a text file, or the number of the paragraph, cell or field), so look at those places before sending. A detection that holds a value you accepted, as a whole word, still stops the export, and so does a denylist term or an added term. Accepted values keep the code shown in the file, and are replaced at every occurrence in the file, also where the detection missed them (except inside an allowlisted term); a value with fewer than 4 letters or digits, a town such as "Tours" or a company name of a single word, is replaced only where it was detected, and the run report counts them. The Occurrences column gives the number of occurrences that an accept replaces; when Secretum finds the value at more places than the detection flagged, the context starts with, for example, "[1 of 3 detected]": check that the other occurrences are the same person or place (a surname that is also a common word, such as Blanc and blanc, is replaced everywhere). Added terms get the next free numbers of their category. See [command line](command-line.md).

You can also take the decisions [in the window of Secretum](neutralise.md): it keeps them in this same file. Use one or the other at a time: save and close the spreadsheet before you open the review in the window.

## Review sheet

The file opens on the Review sheet; a third sheet, **How to review**, sums up the rules below. On the Review sheet only the Decision cells can be changed: the other columns are protected against accidental changes (a protection without password, which Numbers may drop when it exports the file).

One row per proposed code, sorted by category, then in order of first appearance:

| Column | Content |
| --- | --- |
| ID | Row number given by Secretum; do not change it |
| Category | `PERSON`, `SITE`, `DATE`… (Appendix A of the SRS); do not change it |
| Methods | How the value was found: `denylist`, `pattern:<name>` (known format), `list:<name>` (French town or hospital), `rule:<name>` (establishment, or value beside a label), `presidio:<entity>` (language model) |
| Proposed code | The code that will replace the value; do not change it |
| Value | The original value. A character that cannot be seen is shown as `<U+XXXX>`, for example `tirvo<U+00AD>platide` for a soft hyphen |
| Occurrences | How many times the value is replaced in the file |
| Context | About 40 characters on each side of the first occurrence, the value in brackets; invisible characters shown as in Value |
| Decision | `accept`, `reject`, or empty. A yellow cell must be filled in |

- A **yellow** decision cell must be filled in, with `accept` or `reject`: only the language model found this name or place, or it comes from a [label of the document](detection.md#names-given-by-the-document-fr-83) ("Sponsor", "Site"), or it is a town whose name has another usual meaning ("Tours", "Vienne") or is also a first name or a surname ("Albert"), or it is a number before a town that may be the postcode of another country ("Kaaiweg 57, 2018 Antwerpen"), or a year or a code of the same form ("2019 Barcelona, Spain", "P-1234 Protocol"). Secretum refuses to apply the review while one is empty, and says how many are left. The first step also gives their number ("… to decide").
- Any other empty decision means **accepted**: the value has a known format, or is on a list. Reject what is not data, in particular short fragments (a single letter, "and"): an accepted value of 4 letters or digits or more is replaced everywhere in the file. Never clear or delete a row to reject a value: write `reject` in its Decision cell.
- `reject` keeps the value in clear text everywhere in the file. Reject only what you are sure is not confidential and not personal data (for example a medical eponym taken for a name). A French town or hospital inside a rejected value stays in clear text with it: if you reject "chapelle Sainte-Marie", the town Sainte-Marie is not replaced there.
- Denylist matches show `accept (denylist)`: they are listed for information and cannot be rejected. To stop replacing a denylist term, change the denylist (see [lists](lists.md)).

## Add sheet

To replace a value that Secretum missed, add a row with the term and its category (for example `Hôpital Saint-Aurèle` and `SITE`). The term is then replaced wherever it appears in the file. A term has 1 to 200 characters and no `{`, `}`, tab or line break.

## Save under its own name

Secretum reads only `review.xlsx` in the run folder. Save your decisions in that file, under that name: in Numbers, export to Excel and replace `review.xlsx` in the run folder. A copy or an export under another name is never read. If another spreadsheet in the run folder is newer than `review.xlsx`, applying the review stops, because your decisions may be in that copy; an older copy is reported as a warning. Copies hold original values: delete them, or purge the run, which deletes them (SR-05).

## What stops the run

Secretum reads the file strictly. The run stops, and nothing is replaced or exported, if:

- the file cannot be read (damaged, saved in another format);
- another spreadsheet in the run folder is newer than `review.xlsx`;
- the Review sheet or its columns were renamed, or the Add sheet's columns were changed;
- a row was deleted, duplicated or added, or its ID, category, methods, code, value or number of occurrences was changed (only the Decision column is yours to fill);
- a yellow decision cell is empty;
- a decision is not `accept`, `reject` or empty, or a denylist match is rejected;
- an added term is empty, too long or holds a code character, its category is unknown, or it was already added on another row (whatever its case or category).

The message names the sheet and row, never a value of the file.

## Confidentiality

The review file holds original values. It is created only in the run folder, with mode 0600, never in the outputs folder (SR-05), and it is deleted with the run's mapping table by `secretum purge` (FR-24), together with any copy of it saved in the run folder. Values are written as text: a value that starts with `=`, `+`, `-` or `@` never becomes a formula, and can be copied as it is, unless it holds a character shown as `<U+XXXX>` (write such a term on the Add sheet without the mark). The outputs folder is recognised by its identity, not its name, so a run folder placed inside it is refused too. An error message gives the real row number in the spreadsheet, never a value. Until the export, the run folder also holds a copy of the source (`source/`), deleted after the export, and `state.json`, which records where the run stands and the hash of the checked file, without any value.
