# Known limitations (FR-64)

Secretum helps you to find confidential content and personal data. It does not guarantee that everything is found, and its result is not anonymised. Read the whole document in the review, not only the list of values, and read the exported file before you send it.

## What the result is

- **Pseudonymised, not anonymised.** The mapping table gives the original values back, and the text that stays can be enough to recognise a person or a study: a rare disease, an unusual course of events, an age, a set of dates. The rules on personal data still apply to the file you send.
- **Not a validated version.** Validation qualifies a version of Secretum on fictitious studies, on one reference Mac. Qualify it in your own environment, on your own documents, before you rely on it (FR-66).

## What Secretum can miss

| Limitation | What to do |
| --- | --- |
| The names of the product and of the study have no form that can be recognised | Put them in the denylist before the first document |
| The sponsor, the service providers and the sites are found only beside a label ("Sponsor", "Site") or with a usual word ("Hospital") | Put them in the denylist |
| Some names of persons: in capitals, a first name alone, a foreign name far from any sentence | Read the text; add the name in the review |
| A name that is also a common word, or a country | Read the text; put it in the denylist |
| In the addresses of other countries: a street without a number, a postcode with no country, label or street near it, a town that stands alone | Add them in the review |
| A national telephone number of another country that does not start with a zero and has no label | Add it in the review |
| A range of two months without a space ("01/2027-12/2027") | Add it in the review, above all in a patient document |
| In a table, a postcode or a year of birth alone in its column, when the header of the column is not in the first row (a title stands above the table), does not say what the column holds, or is written in one word (`YearOfBirth`, `PostalCode`); a year written `1950.0` | Look at the whole column; add each value in the review, or take the title out of the table |
| In a Word table of two columns without a marked header row, some names below "Nom" or "Name" | Mark the first row as a header row in Word (**Repeat as header row**) before the run, or add the names in the review |
| A year alone in a sentence ("depuis 2019"), except a year of birth ("née en 1950", "né à Rennes en 1950"), and ages. A year of birth is missed when other words stand in between ("né d'une mère suivie en 1950") | Add them in the review when they help to recognise a person |
| A document in a language other than French or English | Names are less well found: read the whole result |
| Pictures: logo, scanned page, signature, text inside a picture | Pictures are kept as they are and are not read. Look at each one, and take it out of the document if needed |

The page [Detection](detection.md#known-limitations) gives the details of each form.

## What Secretum can replace by mistake

A common word, a medical eponym or a heading can be taken for a name. Keep it in clear in the review, and add it to the allowlist if it comes back. A 9-digit number can be taken for a SIREN number.

## Files

- Word (`.docx`), Excel (`.xlsx`), CSV, text and Markdown files only. PDF files, `.doc`, `.xls`, `.pages` and `.numbers` files are refused.
- A file that holds a part that cannot be processed (an embedded object, for example) is refused, not processed in part ([Supported files](formats.md)).
- Very large tables take a long time: on the reference Mac, 5,000 rows of 200 columns take about one minute and 3.4 GB of memory. Split them if you can.

## Restore

- Only codes written exactly as they were sent are restored. Changed codes are listed, and left to you.
- All the spellings of a denylist term come back as the first one, the term of the list.
- An Excel date comes back as text. A defined name keeps its code ([Restore](restore.md)).

## Protection on the Mac

- Secretum does not encrypt the lists, the mapping tables or the review files. FileVault and the permissions of the folder protect them: a program that runs in your session can read them.
- The data folder is refused in iCloud Drive. Other synchronised folders (Dropbox, OneDrive, Google Drive) are not recognised: do not put it there.
- After `purge`, copies may remain in backups such as Time Machine.
