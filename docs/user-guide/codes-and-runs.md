# Codes, mapping tables and runs

## Codes (FR-21)

Secretum replaces each detected value by a code such as `{SPONSOR}`, `{SITE_01}`, `{INVESTIGATOR_03}` or `{PERSON_0012}`: an opening brace, the category in upper case, an optional underscore and number, a closing brace. Sites and investigators have 2 digits, the other categories 4. The categories are those of Appendix A of the SRS.

## How codes are given (FR-17, FR-20)

- A value that matches a denylist term or one of its variants always gets the code written in the denylist, in every run of the study.
- Any other value gets the next free number of its category, after the numbers already used in the denylist: if the denylist uses `{SITE_01}` to `{SITE_06}`, the first other site found is `{SITE_07}`.
- Within a run, the same value always gets the same code, and two different values never share one. Two spellings that list matching treats as equal (case, accents, spaces) are the same value.
- Codes follow the order in which values appear, so a replay of the same run gives the same codes (FR-49).

When a category has no free number left (99 sites or investigators, 9999 for the others), the run stops.

## Source files that already contain codes (FR-25)

Before replacement, Secretum searches the source for strings shaped like codes (`{WORD}` or `{WORD_123}` in upper case). If it finds any, the run stops: restore could not tell an original string from a code. This happens, for example, when a file that was already neutralised is processed again.

## Runs and mapping tables (FR-22, SR-01)

Each processing of a file is a run, with an ID such as `2027-01-12_R0001` (date, then a number that is unique across all studies of the data root). A number is never given again, even after the run is purged: the highest one is kept in the hidden file `.last-run` of the data root. The folder `run-numbers/` of the earlier versions is taken over at the first run, then removed. After run number 9999 the data root is full: archive it and start a new data root. Its folder is `<STUDY>/runs/<run ID>/`, with mode 0700. It holds:

| File | Content | Original values |
| --- | --- | --- |
| `mapping.json` | Each code of the run with its original value and category. A denylist code restores to the term of its denylist line; another code to the first spelling met in the run, with line breaks joined, repeated spaces reduced to one and invisible characters (soft hyphens, zero-width spaces) removed. The table and `run.json` are each written whole or not at all and flushed to disk before the run goes on. A `run.json` or a table that is unreadable or malformed is refused, without showing its content. | Yes: confidential document, mode 0600, not encrypted by Secretum (protected by FileVault and the folder permissions) |
| `run.json` | Run ID, study, SHA-256 of the source file and of `mapping.json`, list versions, Secretum version | No |

`restore` refuses a mapping table whose SHA-256 no longer matches the one recorded for the run (SR-01).

The transformed file is named after the source, with its name neutralised like its content, followed by the run ID: `{STUDY_0001}-protocol.2027-01-12_R0001.docx` (FR-62).
