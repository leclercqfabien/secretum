# Secretum: Software Requirements Specification (SRS)

| Item | Value |
| --- | --- |
| Document | `docs/validation/SRS.md`, first annex of the validation package |
| Version | 0.9, draft for review |
| Date | 30 December 2026 |
| Author | Fabien Leclercq |
| Status | Not approved. To be approved together with the Validation Master Plan (`VMP.md`) |
| Source | Requirements specification v0.4 (*cahier des charges*, French), 16 December 2026 |
| Target release | Secretum v1.0 (planned 26 March 2027); current version: 0.1 beta |

## 1. Introduction

### 1.1 Purpose

This document states what Secretum shall do, so that it can be built, tested and qualified. It is the reference for every change to the code, the tests, the traceability matrix and the user guide. It translates and refines the French requirements specification v0.3. Where the two differ, this document prevails once approved; the differences are listed in section 9.

### 1.2 Product overview

Secretum is a local command-line tool for macOS. It prepares clinical study documents before they are processed by an AI service outside the controlled environment, and it brings the processed text back to its original form:

- it **neutralises** confidential sponsor content (sponsor, product, study, sites, investigators), confidentiality level C2;
- it **pseudonymises** personal data of participants, reversibly, confidentiality level C3;
- it **restores** the original values into text returned from outside;
- it **checks** a file before it leaves the controlled environment.

Secretum does not anonymise. It shall never claim that its output is anonymous within the meaning of the GDPR. It never sends anything to an external service: sending remains a user action, after a passed check.

Secretum is published as open source under the European Union Public Licence 1.2 (EUPL-1.2), by Fabien Leclercq as sole copyright holder.

### 1.3 Scope of this version of the SRS

This SRS lists all known requirements with the release that delivers each of them. Requirements tagged **v1.0** are in scope for the first validated release. Requirements tagged with a later release are recorded for traceability and to constrain the v1.0 design (for example, the date shift of v1.1 shall be addable without changing the mapping table format). They are not implemented, tested or qualified in v1.0. No function planned for v1.1 or later shall be added to v1.0 without a change to this SRS.

v1.0 covers use cases U1 (neutralise a sponsor document, then restore) and U4 (check before sending), on Word, Excel, CSV and text files, in "light mode": denylist, regular expressions, a list of French towns and hospitals, and Presidio with the French and English spaCy models, without PyTorch, eds-pseudo or a Hugging Face account.

Releases are numbered as follows (decision of Fabien Leclercq, 28/12/2026: versions to come stay in 1.x, the current version is 0.1 beta). The order of the releases is unchanged. On 30/12/2026, Fabien Leclercq brought forward to the 0.1 beta the review and the studies in the window of `Secretum.app`, which replaces the browser interface planned for v1.2 and a large part of v1.6, and the additions to the lists proposed from the review (FR-14, FR-75). Decisions and history entries dated before 28 December 2026 use the former numbers.

| Release | Former number | Main content |
| --- | --- | --- |
| 0.1 beta | 1.0.0-beta | v1.0 requirements available so far, tried by beta testers before v1.0: installation without the Terminal, documents in French and in English, French towns and hospitals, studies and review in the window of `Secretum.app`; not a validated version |
| v1.0 | v1.0 | First validated release: use cases U1 and U4 |
| v1.1 | v1.1 | Use cases U2 and U3: date shift, participant tables, optional clinical free text module |
| v1.2 | v1.2 | PDF with text |
| v1.3 | v2.0 | MCP server, PowerPoint, PDF processed in place, glossary, maintainability audit |
| v1.4 | v2.1 | Scanned PDF and images |
| v1.5 | v3.0 | SAS and XPT exports, other cloud services refused |
| v1.6 | v4.0 | macOS application signed and notarised by Apple (TR-13); its window is brought forward to the 0.1 beta |
| v1.7 | v5.0 | Windows port |

### 1.4 Definitions

| Term | Meaning |
| --- | --- |
| neutralise | Replace confidential sponsor elements (level C2) by codes, reversibly. |
| pseudonymise | Replace personal data (level C3) by codes or shifted values, reversibly. The data remain personal data under the GDPR (Article 4(5)). |
| anonymise | Irreversible transformation preventing re-identification (GDPR Recital 26). Out of scope. |
| denylist | Terms that shall always be replaced. One common list, and one list per study. |
| allowlist | Terms that shall never be replaced (medical terms, public substance names, scale names). |
| code | Placeholder that replaces an original value, for example `{SPONSOR}` or `{SITE_01}`. |
| mapping table | Table, for one run, linking each code to its original value. It has the status of a confidential document (SR-01). |
| date key | Per-participant date shift, for one run (v1.1). |
| run | One processing of one source file, identified by a run ID. |
| review file | Spreadsheet listing the proposed replacements of a run, for the user's decisions. |
| check | Independent control after replacement. A failed check blocks the export. |
| restore | Reinsertion of the original values into a text returned from outside. |
| purge | Permanent deletion of a run's mapping table, date keys and review file. |
| human-only operation | Operation that an agent shall never be able to perform: validating a list, applying the review decisions of a run, overriding a failed check, restoring, purging (section 6, SR-07). |
| data root | `~/IA/Secretum/`, which holds the lists, the runs and the log. |
| outputs folder | The only folder from which files may be sent outside, `~/IA/Sorties-IA/` by default. |
| STUDY-99 | The fictitious study used for all examples and tests. |

### 1.5 Conventions

- "Shall" marks a requirement. "Should" marks a recommendation, which is not tested. Notes in *italics* are informative.
- Identifiers: `FR-xx` functional, `TR-xx` technical, `SR-xx` security. An identifier is never reused, even if the requirement is withdrawn.
- Where possible, FR, TR and SR numbers keep the numbers of the French source (EF-xx, ET-xx, ES-xx). Requirements created by this SRS use free numbers in the same block.
- Verification method: **T** automated test, **I** inspection (of code, documentation or configuration), **D** demonstration on the reference workstation, **A** analysis.
- Each test that verifies a requirement carries `@pytest.mark.req("FR-20")`, and `docs/validation/traceability.csv` links each requirement to its tests.

### 1.6 Related documents

| Document | Location |
| --- | --- |
| Validation Master Plan, with acceptance criteria | `docs/validation/VMP.md` (to be written) |
| Risk assessment | `docs/validation/risk-assessment.md` (to be written) |
| Traceability matrix | `docs/validation/traceability.csv` |
| Component list, with versions and licences | `docs/validation/components.md` |
| User guide | `docs/user-guide/` |
| Requirements specification v0.4 (French source) | Outside the repository |

## 2. Context, users and constraints

### 2.1 Use cases

| ID | Use case | Input | Output | Restore | Release |
| --- | --- | --- | --- | --- | --- |
| U1 | Have a sponsor document (protocol, synopsis, monitoring plan) reviewed or summarised by an online model, with the sponsor's agreement | Word; PDF from v1.2 | Neutralised file with codes `{SPONSOR}`, `{PRODUCT}`, `{STUDY}`, `{SITE_01}` | Yes, on the text returned by the model | v1.0 |
| U2 | Build a realistic test data set from a database extract | Excel or CSV, level C3 | Pseudonymised file: identifiers recoded, dates shifted per participant, free text processed | Usually not; mapping kept for traceability | v1.1 |
| U3 | Prepare free text (CRF comments, adverse event narratives, visit reports) before automated processing | Text, Word, Excel | Pseudonymised and neutralised text | Yes | v1.1 |
| U4 | Check a document before it leaves the controlled environment | Any supported format | Check report: remaining suspect elements, metadata, unresolved codes | Not applicable | v1.0 |

### 2.2 Users and volumes

- First user: one person, on the reference workstation (MacBook Pro, Apple M5 Pro, 48 GB memory, macOS 26).
- Later: clients who install the tool on their own Macs. They are not developers. Installation, documentation and qualification shall be designed for them from v1.0.
- Volumes: documents up to 300 pages; tables up to 100,000 rows and 200 columns; a few dozen runs per month.

### 2.3 Design constraints

These constraints apply to every requirement.

1. **The model never decides.** Detection may use a model. Replacement, restore and checks are deterministic code. A local language model may only propose; its proposals are applied only after a human decision.
2. **No network at run time**, except Ollama on `127.0.0.1:11434` and a one-time, explicit model download by the installer (SR-08).
3. **No original value leaves the data root** (SR-04).
4. **Fail safe.** When in doubt, block the export and explain why, without quoting an original value (SR-11).
5. **No real data in the repository.** Tests and examples use STUDY-99 only (TR-06).
6. **Language.** Code, messages, documentation and validation documents are in English, British spelling. The notice of use (FR-63) and the messages of the installer (FR-76) also exist in French.

### 2.4 Processing chain (informative)

| Step | What happens | v1.0 component |
| --- | --- | --- |
| 1. Read | Extract text and its position, including hidden parts; for Word, rebuild each paragraph from its runs | python-docx and direct XML access; openpyxl; Python `csv` |
| 2. Detect | Denylist, regular expressions, named entity recognition, then allowlist | Secretum detectors; Presidio with spaCy `fr_core_news_md` and `en_core_web_md` |
| 3. Review | Proposed replacements with context; accept, reject, add | Review file (`review.xlsx`) |
| 4. Replace | Stable codes, replacement spread over Word runs, file written with its formatting | Secretum core |
| 5. Check | New detection and independent denylist search, including in raw XML; export blocked on failure | Secretum core |
| 6. Restore | Original values put back into the returned text; alert on altered or missing codes | Secretum core |

## 3. Functional requirements

### 3.1 Detection

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-01 | Secretum shall detect direct identifiers of persons: (a) in v1.0, e-mail addresses, French and international telephone numbers, French social security numbers (NIR, with key check), French postcodes, and person and location names found by Presidio; (b) in v1.1, the same identifiers in clinical free text, using the optional eds-pseudo module. | v1.0 (a); v1.1 (b) | EF-01 | T |
| FR-02 | Secretum shall detect dates by regular expressions: full numeric dates (for example `12/01/2027`, `2027-01-12`), partial dates (month and year, year in a date context), and dates written in words in French and English (for example "12 janvier 2027", "douze janvier deux mille vingt-sept", "January 12, 2027"), with or without the day of the week. | v1.0 | EF-02 | T |
| FR-03 | Secretum shall detect, from the study denylist and the common denylist, the sponsor name, the product and its codes, the study number, the sites and the investigators. Every occurrence of a denylist term shall be detected. | v1.0 | EF-03 | T |
| FR-04 | Detection shall combine the denylist, regular expressions for known formats, the list of French towns and hospitals (FR-82) and Presidio with the French and English spaCy models. The main language of the document, French or English, chooses the model; it is told by a count of the most frequent small words of each language in the text of the document (not the names of Word styles), without a model, French when nothing tells. A line that is clearly in the other language is read with the model of that language. An English line is also read with the French model, of which only the names of persons made of two proper nouns or more are kept, because the English model misses French names in lists and tables. The run report gives the language. A document in another language is read as one of the two: its names are less well found, and the user guide says so. The v1.0 installation shall not require PyTorch, eds-pseudo or a Hugging Face account. | v1.0 | EF-04 | T, I |
| FR-05 | Secretum shall apply the allowlists (common and study) after detection, so that an allowlisted term is not replaced when it was found by a regular expression or by Presidio. A Presidio span that overlaps an allowlisted term without lying inside it shall be cut: the allowlisted part is not replaced, and each remaining part is replaced only if it still holds a word of at least two letters (decision of Fabien Leclercq, 16/12/2026, anomaly #20). A pattern detection that overlaps an allowlisted term without lying inside it is replaced whole. A term found through the denylist shall always be replaced, even if it is also allowlisted; the conflict shall be reported in the run report and by list validation (FR-16). | v1.0 | EF-05 | T |
| FR-06 | Denylist and allowlist matching shall tolerate: letter case; accents (for example "Hopital" and "Hôpital"); non-breaking and narrow non-breaking spaces; line breaks and soft hyphens inside a term; a term attached to punctuation, quotes or brackets; typographic and straight apostrophes and hyphens. Abbreviations are matched when they are listed as variants in the denylist (FR-10). Matching shall respect word boundaries, so that a term is not found inside a longer word. | v1.0 | EF-06 | T |
| FR-07 | Each detection shall record its category, its detection method (denylist, pattern name, Presidio entity, allowlist exclusion) and its position, for the review file and the report. | v1.0 | EF-40 | T |
| FR-08 | For the same source file, lists, configuration and tool version, detection shall give the same result at every execution. | v1.0 | §2, replayability | T |
| FR-09 | Detection of the indirect identifiers other than dates (ages, institutions, departments, professions) and signalling of rare combinations. | v1.1 | EF-02 | T |

*Note on FR-01 and FR-02: the component trial of 16 December 2026 showed that Presidio misses dates written in words, and took a medical acronym for a person name. FR-02 therefore relies on Secretum's own patterns, and the STUDY-99 test set shall include both traps.*

### 3.2 Denylists and allowlists

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-10 | Secretum shall use one common denylist and allowlist (`common/`) and one denylist and allowlist per study (`<STUDY>/`). Each list is a UTF-8 text file, one term per line. A denylist line holds `term ; category ; code`, optionally followed by `; variant | variant`. An allowlist line holds the term only. Lines starting with `#` are comments. | v1.0 | EF-10 | T |
| FR-11 | Each change to a list shall be dated and attributed (macOS user name), and the previous version shall be kept in `history/`. Each list version shall be identified by the SHA-256 hash of its content. Each run shall record the version of every list it used. | v1.0 | EF-11 | T |
| FR-12 | The `propose` command shall send the documents supplied by the user (protocol, list of sites, investigator's brochure, monitoring plan) to a local model served by Ollama, and store the proposed denylist terms (with category and code) and allowlist terms in `<STUDY>/proposals/`. The proposals shall not be applied to any list by this command. | v1.0 | EF-12 | T |
| FR-13 | Each proposed term shall be validated by a human before it is added to a list (human-only operation, SR-07). Secretum shall keep the raw model output, the model name and digest, the prompt version, and the user's decision on each term with its date and author. | v1.0 | EF-13 | T |
| FR-14 | Proposal to add to the study denylist any element detected during a run and confirmed by the user, after validation by a human (SR-07). Brought forward from v1.2 (decision of Fabien Leclercq, 30/12/2026): the proposal is made in the window of `Secretum.app`, at the end of the review. | v1.0 | EF-14 | T |
| FR-15 | The user guide shall describe the procedure for reviewing the study denylist whenever a source document changes (amendment, new list of sites). | v1.0 | EF-15 | I |
| FR-16 | Secretum shall validate a list before using it and refuse a list that has a syntax error, an unknown category, a code that does not follow FR-21, one code used on several lines (the variants of a term go on its own line, so that a code always names one value at restore; decision of Fabien Leclercq, 16/12/2026, answer "1. Ok" to the proposal to refuse a shared code), or one term with two codes. A term present in both the denylist and the allowlist shall be reported as a warning. | v1.0 | New | T |
| FR-17 | The codes set in a study denylist (sponsor, product, study, sites, investigators) shall be the same in every run of that study, so that two documents of the same study use the same codes. | v1.0 | §11 of source | T |

### 3.3 Replacement and restore

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-20 | Secretum shall replace each detected element by a code. Within one run, the same value shall always receive the same code, and two different values shall never receive the same code. Two spellings that FR-06 treats as equal are the same value. | v1.0 | EF-20 | T |
| FR-21 | Codes shall follow the syntax `{CATEGORY}` or `{CATEGORY_N…N}`: an opening brace, an upper-case ASCII category name, an optional underscore and decimal number, a closing brace. The number has 2 digits for `SITE` and `INVESTIGATOR`, and 4 digits for every other numbered category. The categories are listed in Appendix A. The syntax shall be checked on the test bench: a set of fictitious STUDY-99 texts with codes is passed through at least two language models, and the share of codes returned unchanged is recorded in the test report. | v1.0 | EF-21 | T, A |
| FR-22 | Secretum shall save the mapping table of each run as a file `runs/<run ID>/mapping.json`, separate from the transformed file. The run ID has the form `YYYY-MM-DD_Rnnnn` and appears in the transformed file's name, in the report and in the log. | v1.0 | EF-22 | T |
| FR-23 | The `restore` command shall replace each known code of a run by its original value in a text returned from outside, and shall report: (a) unknown codes; (b) altered codes (missing brace, changed number, changed case, inserted spaces, translated category); (c) codes present in the neutralised file but absent from the returned text. Altered codes shall be reported, never corrected or restored by guess. Restore is refused for a run whose review decisions were not applied or that was purged; a run whose check failed and was not overridden can be restored, since its mapping table exists; the restore report is written before the command ends, and if it cannot be written the restored file is removed; the codes of the neutralised file are the codes of the run's mapping table. A code of (c) that stood only in the document properties of the neutralised Word or Excel file shall be given as information, not as an anomaly, because some applications (Pages) remove the properties; a code absent from any other part stays an anomaly, as does every absent code of a run that did not record where its codes stood (decision of 28/12/2026). A restore with anomalies shall be announced as a restored file with codes to look at, not as a failed check, with exit status 1, and from a Quick Action the Finder shows the restored file. | v1.0 | EF-23 | T |
| FR-24 | The `purge` command shall permanently delete a run's mapping table, date keys and review file, and record the purge in the log (human-only operation, SR-07). It shall also delete the override justification (`override.txt`, FR-46), any copy of the review file saved in the run folder (a spreadsheet: `.xlsx`, `.xlsm`, `.xls`, `.numbers`, `.ods`, `.csv`, `.tsv`, SR-05), the copy of the source and any transformed file left in the run folder (FR-40, FR-47), and keep the files that hold no original value (`run.json`, `report.md`, `state.json`), so that the run stays on record and its number is never given again. A purged run can no longer be restored, reviewed or overridden, and cannot be purged twice. | v1.0 | EF-24 | T |
| FR-25 | Before replacement, Secretum shall search the source file for strings that follow the code syntax of FR-21. If it finds any, the run shall stop with an explanation, because restore would become ambiguous. | v1.0 | New | T |
| FR-26 | `restore` shall accept the formats of section 3.5 that are available in the release, and write the restored file outside the outputs folder (SR-13). A Word or Excel file is restored in every part that FR-50 and FR-53 process, on the text as it is stored (a code spread over several runs of a paragraph is restored once, with the formatting of its first run); the rest of the package is kept as returned. A returned Word or Excel file that cannot be read as a package is refused and nothing is written. Known limits, recorded in the restore guide: an Excel date cell replaced by a code (FR-53) comes back as text `dd/mm/yyyy`, not as a date serial number; a defined name keeps its unbraced code (FR-53), and a value restored into a hyperlink target is written as stored, not percent-encoded. | v1.0 | New | T |
| FR-27 | `restore` shall produce a restore report giving the run ID, the number of codes restored per category, and the list of anomalies of FR-23 identified by code only, without any original value, and the codes given as information (FR-23). The report is written to the run folder as `restore-<UTC date and time>.md`. | v1.0 | New | T |

### 3.4 Dates

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-30 | Shift all the dates of one participant by a random number of days specific to that participant, drawn from a configurable range (for example 30 to 365 days, either direction), preserving the intervals between visits. | v1.1 | EF-30 | T |
| FR-31 | Link each date of free text to the right participant; when that is not possible, report it for decision. | v1.1 | EF-31 | T |
| FR-32 | Process partial dates according to a documented rule, and replace ages above 89 by an age class. | v1.1 | EF-32 | T |
| FR-33 | Store the shift key of each participant outside the file, with the same protection as the mapping table (`date-keys.json`). | v1.1 | EF-33 | T |
| FR-34 | Leave unchanged, on explicit decision, the dates that do not concern participants (protocol dates, document versions). | v1.1 | EF-34 | T |
| FR-35 | Allow date shifting to be disabled per study or per run; the dates are then replaced by codes, as in v1.0. *Intended for jurisdictions where date shifting may be restricted (protection measure P8).* | v1.1 | EF-35 | T |
| FR-36 | In v1.0, each detected date shall be replaced by a code `{DATE_nnnn}`, or kept unchanged when the user rejects its replacement in the review file. Dates shall not be shifted. | v1.0 | §3.4 of source | T |

### 3.5 File formats

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-50 | Word (.docx): Secretum shall process the main body, tables, headers and footers, footnotes and endnotes, text boxes, comments, tracked insertions and deletions, hyperlink display text and targets, field instructions and results, image alternative text, and the core, extended and custom document properties. The formatting of the document shall be preserved. | v1.0 | §3.5 of source | T |
| FR-51 | Word: Secretum shall rebuild the text of each paragraph with a table of run positions, detect on the rebuilt text, and spread each replacement over the runs concerned, keeping the formatting of the first run. It shall neither replace run by run nor rewrite whole paragraphs. | v1.0 | §6.3 of source | T |
| FR-52 | Word: when a part contains content that Secretum cannot process (embedded objects, embedded fonts with text, SmartArt, charts, ink), the run shall stop with an explanation of which part is concerned, unless the user removes that content first. | v1.0 | New, SR-11 | T |
| FR-53 | Excel (.xlsx): Secretum shall process cell values (including text inside formulas), sheet names, column headers, cell comments and notes, headers and footers, defined names, hidden sheets, rows and columns, and document properties. Cell formats and formulas shall be preserved. | v1.0 | §3.5 of source | T |
| FR-54 | CSV: Secretum shall detect and preserve the encoding (UTF-8 with or without BOM, Windows-1252), the delimiter (comma, semicolon, tab) and the quoting. It shall refuse a file whose encoding it cannot determine. | v1.0 | §3.5 of source | T |
| FR-55 | Text and Markdown (.txt, .md): Secretum shall process the whole text and preserve encoding and line endings. | v1.0 | §3.5 of source | T |
| FR-56 | Per-column rules for tables (identifier, date, free text, keep). | v1.1 | §3.5 and §11 of source | T |
| FR-57 | PDF with text, by conversion to Word or text before processing; PDF processed in place in v1.3. | v1.2 | §3.5 of source | T |
| FR-58 | PowerPoint (.pptx): slides, notes, properties. | v1.3 | §3.5 of source | T |
| FR-59 | Scanned PDF and images, by on-device optical character recognition; illegible pages reported. | v1.4 | §3.5 of source | T |
| FR-60 | SAS and XPT exports, read after conversion to CSV. | v1.5 | §3.5 of source | T |
| FR-61 | Secretum shall refuse, with an explanation, any file whose format is not supported in the installed release, including a file whose extension does not match its content. An unsupported extension is refused before any question or authentication, with the formats accepted; for a Pages or Numbers document, the message says how to export it to Word or Excel. The log records the fixed reason "unsupported file format" and the run ID, if any, never the file name. | v1.0 | New | T |
| FR-62 | The transformed file shall have the same format as the source. Its name shall be the source name after replacement by the same rules as the content, followed by the run ID (for example `{STUDY}-protocol.2027-01-12_R0001.docx`). | v1.0 | New | T |

### 3.6 Review, check, report and log

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-40 | Before replacement, Secretum shall present the proposed replacements by category and detection method, with the context of the first occurrence of each value, and let the user accept, reject or add. In v1.0 this is a review file `runs/<run ID>/review.xlsx`, opened in Numbers or Excel and then read back by Secretum when the user applies the decisions (human-only operation, SR-07). Denylist matches are listed for information and cannot be rejected. A row found by a method that suffices to replace the value (known format, name column, list of FR-82) may be left without a decision, and is then accepted. A row found only by the language model (persons and places) or by the rules of FR-83, or a town whose name has another usual meaning (FR-82), shall need a decision: its decision cell is coloured, the first step says how many there are, and the decisions of the file are refused, without any value in the message, while one of these cells is empty (decision of Fabien Leclercq, 30/12/2026). A town or hospital of the lists of FR-82 inside a rejected value stays in clear text with it, since the review file showed only the longer value. A name or place that the model finds inside a rejected value had no row either: it is replaced where it stands, without a decision, which is the safe side. A review file that cannot be read, or that has an invalid decision, shall stop the run. The file has one row per proposed code, sorted by category and, inside a category, in order of first occurrence (category, detection methods, code, value, number of occurrences, context of the first occurrence, decision `accept`, `reject` or empty) and an `Add` sheet for terms to add with their category. A changed row (any column but the decision and the context), a missing, extra or duplicated row, an unknown category, an added term holding a code character, or a term added twice (whatever its case or category) is invalid. Values are written as text, never as formulas. A character that cannot be seen (Unicode categories C and Z, except the space U+0020: soft hyphen, zero-width and bidirectional marks, no-break spaces, control characters) is written as `<U+XXXX>` in the value and the context, and a row is compared in that form, in Unicode NFC, because Numbers drops or cuts such characters when it saves (finding on the reference Mac, 18/12/2026). When the decisions are applied: a rejected value is not replaced anywhere in the file; an added term is replaced wherever it appears, like a denylist term, and the allowlist does not apply to it; accepted values keep the code shown in the review file, and added terms take the next free numbers of their category. An accepted value is replaced at every occurrence in the file that the allowlist does not cover, not only where it was detected; a value with fewer than 4 letters or digits is replaced only where it was detected, and so are a town whose name has another usual meaning ("Tours", not "tours") and an organisation of a single word (FR-83); their number is given in the run report (decision of Fabien Leclercq, 17/12/2026, anomaly #37). The number of occurrences shown in the review file is the number that an accept replaces; when it is higher than the number detected, the context says so ("[1 of 3 detected]"). The decisions shall be refused if the lists changed since the review file was written, if the copy of the source kept in the run folder was changed, or if they were already applied. Only `review.xlsx` itself is read: the decisions shall be refused if another spreadsheet in the run folder is newer than `review.xlsx` (the decisions may be in a copy), and an older one is reported as a warning (findings on the reference Mac, 18/12/2026). On the Review sheet only the decision cells can be changed (sheet protection without password, against accidental changes), and a sheet "How to review" says how to decide. A second step interrupted before the result of the check is recorded can be run again; after a passed check whose export failed, running it again exports the checked file. | v1.0 (file, then window of `Secretum.app`) | EF-40 | T |
| FR-41 | After replacement, Secretum shall run a check made of: (a) a new detection on the transformed file; (b) a search for every denylist term, implemented independently of the replacement code and of the normalisation and matching code of detection (module `secretum.check.denylist`, which receives the denylist terms as plain strings), in the text and in the raw XML of every part of the file, including the file name. Any denylist term found, or any new detection not rejected in the review file, shall fail the check; a detection of a value rejected in the review file does not fail the check, and the terms added in the review file are searched for like denylist terms in (b). A detection that touches a code shall fail the check unless, once the codes are taken out, only courtesy titles, spaces or punctuation remain; a detection made of courtesy titles alone (the titles of FR-70), followed by a code after spaces, no-break spaces or a full stop but not a line break ("Pr {INVESTIGATOR_03}"), shall not fail the check either (decision of 16/12/2026). The run ID that Secretum adds at the end of the stem of a transformed file name (FR-62: a date and a run number) is left out of the new detection (a) on the file name, because the model can read its date as a place (anomaly #57); the rest of the name is detected, and the denylist search (b) still covers the whole name. In the check of the second step of `neutralise` (after the human review), a new detection in a part (paragraph, cell, field, name) that holds a code shall not fail the check unless it holds a value accepted in the review file as a whole word; it is listed in the report, by part and category, never by its text, as a detection "next to codes, not accepted in the review", for a look before sending. Replacing values by codes changes the text that the model reads, and the reviewer has already seen the source (decision of 17/12/2026, anomaly #45; weaker independence of (a) accepted, risk R-06). Denylist terms and added terms still fail the check. The check of the second step also searches the readable text (not the technical XML) for the values of the mapping table of the run, by the rule of FR-45. A failed check shall block the export to the outputs folder. Limit: in v1.0 the new detection (a) uses the same lists, participant pattern and NER model as the replacement; only the denylist search (b) is independent code. | v1.0 | EF-41 | T |
| FR-42 | Secretum shall produce a run report `runs/<run ID>/report.md` giving: the run ID; the source file's SHA-256 hash; the versions of Secretum, its components, the spaCy models and the lists; the main language of the document (FR-04) and whether French towns and hospitals were looked for (FR-82); the number of replacements per category and per detection method; the number of review decisions (accepted, rejected, added); the check result and whether it allows the export; any override (FR-46). The report shall be written before the export, so that no exported file lacks its report. The report shall contain no original value. | v1.0 | EF-42 | T |
| FR-43 | Secretum shall keep a timestamped log, in `logs/`, of every run, check, list validation, override, restore and purge, with the run ID, the operation, the result, a fixed description of the result and the macOS user name taken from the system account (not from the environment); for an override, the description is followed by the SHA-256 of the justification file (FR-46), never by its text. The log shall contain no original value, no file name and no study name. The log file shall be a regular file of the user with mode 0600; a link is refused. If the log cannot be written, the command shall fail: a failed command keeps its exit status, a command that succeeded ends with status 6. Refusals that occur before the data root is checked cannot be logged there and are reported on the terminal only. | v1.0 | EF-43 | T |
| FR-44 | Secretum shall offer in v1.0 four ways to start, all executed on the Mac, outside any container: (a) the command line; (b) a Finder Quick Action (right click on a file); (c) three AnythingLLM agent skills, `secretum-propose`, `secretum-neutralise` and `secretum-check`, which call the command line; (d) `Secretum.app`, for the studies (FR-85, FR-86). The agent skills shall not give access to any human-only operation (SR-07). | v1.0; MCP server v1.3 | EF-44 | T, D |
| FR-45 | The `check` command shall check any supported file, outside a run (use case U4), and report: denylist terms found; detections by category; codes following FR-21 that remain in the file; document properties with personal data (author, last modified by, company); comments, tracked changes, hidden text, hidden sheets, rows or columns. `check --study <STUDY>` names the study whose lists are used. It shall exit with a non-zero status if a denylist term or a detection is found; the other items, and numbers that may be RPPS numbers (FR-68), are reported for review and do not fail the check. `check --run <run ID>` checks the file of a run again: the exported file in the outputs folder, or the transformed file left in the run folder after a failed check. The study's denylist terms, searched for as in FR-41 (b), and the values of the run's mapping table left in the file fail the check. The values of the mapping table are searched for, whatever their case and accents, in the readable text of every part and in the file name, not in the technical XML, and by the rule of the replacement (FR-40): an occurrence that lies wholly inside an allowlisted term does not count (one that only overlaps it does, FR-05), and a value replaced only where it was detected (fewer than 4 letters or digits, or found by the model only once the decisions were applied, so never accepted in the review) is counted for review without failing the check; `state.json` lists the codes of such values, never the values. The terms added in the review that got a code (also listed in `state.json`) are searched for like denylist terms, as before the export. The check before the export (FR-41) searches for them in the same way, so that both checks give the same verdict on the same file with the same lists (decision of 28/12/2026); new detections are reported for information only, because the values of the run were reviewed (FR-40): a passing result says that it covers the denylist and the run's values only, and lists the detections to look at (category, method and part, never the value), also in the `--json` summary. It is refused for a run whose decisions were not applied or that was purged, changes nothing and needs no human confirmation (decision of Fabien Leclercq, 16/12/2026, option "Listes + table du run"). | v1.0 | U4 | T |
| FR-46 | A failed check may be overridden only by a human-only operation (SR-07) that requires a written justification. The justification shall be typed at the interactive terminal when Secretum asks for it, never given on the command line (an option that would carry it is refused, so that it never reaches the shell history or the process list), and shown with the summary before the macOS authentication (SR-06). It shall have 10 to 500 characters, checked before the authentication; it is free text and may hold values, so it shall be kept only in the run folder, in `override.txt` (mode 0600, with the author and the time), and deleted by `purge` (FR-24). The report and the log shall record the override, its author, its time and the SHA-256 of `override.txt`, never the text of the justification (SR-04). The override shall be refused if the run report is missing or damaged, before anything is written or exported. A run shall be overridden once at most. The file exported shall be the file that was checked: its SHA-256, recorded with the result of the check in the run's structured state (`state.json`), shall be verified before the export. The override shall be recorded in the state and the report only once the export has succeeded; if the export fails, `override.txt` is removed, so that the override can be tried again. | v1.0 | §11 of source | T |
| FR-47 | The transformed file shall be written to the outputs folder only after a passed check or an override. Until then it shall stay in the run folder, and it shall be deleted from there after the export, with the copy of the source kept in the run folder for the review (FR-40). | v1.0 | EF-41, SR-03 | T |
| FR-48 | Every command shall return a documented exit status and, on request (`--json`), a machine-readable summary for the agent skills. Neither shall contain an original value. A human-only operation that is not confirmed (SR-06, SR-07) shall end with its own status (7). | v1.0 | New | T |
| FR-49 | A run shall be replayable: with the same source file, list versions, review decisions, configuration and tool version, Secretum shall produce the same codes and the same transformed text. The second step of a run (FR-40) shall be refused if the list versions, the participant pattern or the setting of FR-82, the version of a model or the tool version recorded at the first step have changed. | v1.0 | §2 of source | T |

### 3.7 Information to the user

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-63 | Secretum shall show a notice of use (protection measure P3) at every launch, in the README and in the user guide: the tool helps detection; it guarantees neither completeness nor anonymisation; it does not replace human review; the user remains responsible for processing and sending. The notice exists in English and French. | v1.0 | P3 | T, I |
| FR-64 | The versioned user guide shall contain: an installation guide; a guide for the Finder Quick Action; a guide for use by an agent; the list management procedure; the known limitations of the tool. | v1.0 | §4.3 of source | I |
| FR-65 | `secretum --help` and `secretum <command> --help` shall describe every command and option. | v1.0 | New | T |
| FR-66 | The validation package shall state that it qualifies Secretum on the fictitious test set in the reference environment, and that each user must qualify the tool in their own environment (protection measure P4). | v1.0 | P4 | I |

### 3.8 Additional identifiers and overlaps

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| FR-67 | The study configuration shall define the pattern of participant numbers (for example `202-NN-NNN`). Secretum shall detect every string that matches this pattern and replace it by a `{PATIENT_nnnn}` code. A study without a defined pattern shall be reported in the run report. | v1.0 | Test set STUDY-99, decision of 16/12/2026 | T |
| FR-68 | Secretum shall detect, as `ID` values: SIREN and SIRET numbers (Luhn key checked), IBAN numbers (ISO 13616 key checked, with or without spaces) and RPPS numbers (11 digits) only when the word "RPPS" is near them on the same line (decision of 16/12/2026). An 11-digit number starting with 10 with a valid Luhn key but without the word "RPPS" nearby may be an RPPS number: it is reported to the user for a check by hand (check result, run report, review file) and is not replaced. | v1.0 | Test set STUDY-99, decision of 16/12/2026 | T |
| FR-69 | Secretum shall detect participant initials (two or three capital letters, with optional dots or hyphen) when they are in a table column whose header contains "initiales" or "initials", or next to a detected participant number. They are replaced by `{INITIALS_nnnn}` codes. | v1.0 | Test set STUDY-99, decision of 16/12/2026 | T |
| FR-70 | When two detections overlap (for example an e-mail address that contains a denylist term), Secretum shall replace the longest span by a single code; at equal length, the denylist detection wins. Exception: when a named-entity span differs from a denylist term only by courtesy titles (Dr, Pr, M., Mme…, also with an article: M. le Dr), the denylist detection wins, so that the term keeps its denylist code (decision of 16/12/2026, DEV-2026-002). The check (FR-41) shall then find no denylist term in the result. | v1.0 | Test set STUDY-99, decision of 16/12/2026 | T |
| FR-71 | Secretum shall detect as a person name (`PERSON`) the whole value of a table cell (CSV, Excel, Word table) whose column header is made only of surname or first-name words, their qualifiers and connectors (for example `NOM`, `Prénom`, `Nom et prénom`, `NOM_PRENOM`, `Nom de naissance`, `Patient name`), when the value holds letters and no digit and is at most 80 characters long. A header with any other word (`Nom du centre`, `Site name`) is not a name column. In a two-column Word table without a marked header row, the first cell of a row is also read as the label of the second (`Nom du patient | BRÉVANNES`). Markers of a missing value (`N/A`, `Inconnu`, `Oui`, `Non renseigné`, `Sans objet`) are not names. The allowlist applies to these cells, and a cell that is a denylist term, alone or after a courtesy title, keeps its denylist code (FR-70). | v1.0 | First STUDY-99 measurement, decision of 16/12/2026 (DEV-2026-001) | T |
| FR-72 | Secretum shall ship a glossary of clinical research terms and their abbreviations, in English and French, used as a common allowlist so that these terms are not taken for initials or names. Each study may extend it with its own allowlist. In v1.0, a built-in list of clinical acronyms plays this role for initials only (FR-69). The source of the glossary shall allow its reuse under EUPL-1.2 (licence, or a list compiled for the project; the EU database right applies to a substantial extraction). | v1.3 | Decision of Fabien Leclercq, 16/12/2026 (not required for v1.0) | T |
| FR-73 | Secretum shall recognise bibliographic references (a list of authors written as surname and initials, followed by a title and a source, for example in a reference list) and shall not replace the names of their authors, which are public. A name of the study denylist (for example an investigator who is also an author) shall still be replaced (FR-05). Until then (v1.0), authors to keep are added to the study allowlist. The rule shall be tested on fictitious references of the test set, including one whose author list holds an investigator of the study. Decision of Fabien Leclercq, 16/12/2026: "option 2 pour la V1.1" (automatic recognition in v1.1, study allowlist until then). | v1.1 | Decision of 16/12/2026 | T |
| FR-74 | A person or place proposed by the language model alone shall be set aside when it is: (a) wholly a word of a short closed list kept in the code and in the user guide (headings and form labels such as "Centres", "Signatures", "Téléphone", "Background", "Sponsor"), the label of a part of the document ("Annex B", "Table 3"), a job title ("Urologist", "Lead statistician"; closed list), a visit number (`S12`, `V3`, `J28`; not `S001`, the shape of a subject number), a phase of the study ("Phase III", or the numeral after the word "phase"), the title of a heading that a label or a number opens ("Annex B. Example") when each of its words is on the list or is also written in lower case in the document (the label is taken off any other name, "Annex B. Jane Roe"), or courtesy titles alone, without a last "Le" or "La", which may be a surname; or (b) in the name that Word itself gives to a built-in style (closed list of these names, `secretum/io/word_styles.py`; a name outside it is read, even if the file does not mark the style as custom) or to the character style linked to it. The word shall still be proposed after a courtesy title ("M. Champ"), because it may then be a surname. Denylists, patterns, name columns (FR-71), terms added in the review and names given by a user to a style are not concerned. The check (FR-41 a, FR-45) applies the same rule. | v1.0 | Decision of 28/12/2026 (anomalies #46 and #59) | T |
| FR-75 | Proposal to add to the study allowlist a value rejected in the review of a run, after validation by a human (counterpart of FR-14, SR-07). Brought forward from v1.2 with FR-14 (decision of Fabien Leclercq, 30/12/2026). | v1.0 | Decision of 18/12/2026 | T |
| FR-76 | When a person reads the output in a terminal, Secretum and its installer shall lay out their messages: the notice of use, confirmations, warnings, checks, results and errors each under a title between lines of dashes, wrapped at the width of the terminal without cutting a path or a command. The result of a command shall always be shown, also when it succeeds. When the output is not a terminal, the text shall stay plain, so that scripts, agent skills and Quick Actions read it unchanged; `--json` is not changed. The messages of the installer shall be in French on a system in French, otherwise in English, by the rule of the notice of use (FR-63; decision of 28/12/2026); the messages of the commands are in English. | v1.0 | Trial on the reference Mac, 28/12/2026 | T |
| FR-77 | A place proposed by the language model alone shall be set aside when it is wholly the name of a country, in French or in English, with or without an article: a closed list kept in the code (`secretum/detect/countries.py`), with common variants ("États-Unis", "USA", "Royaume-Uni", "UK"). It shall still be proposed when it may be the name of a person: after a courtesy title ("Mme France"), after an initial or a hyphen, just before or just after a word with a capital letter ("France Martin", "MARTIN France"; articles and prepositions excepted, as in "EN FRANCE"), after a word in capitals and a comma ("MARTIN, France") that is not a country, after the label of a name ("Prénom : France"), beside or within a person found by the model, or when the model proposes it as a person. Chad, Dominique, Georgia, Jordan and Maurice, which are above all first names, and Saint Lucia are not on the list. Cities, regions and addresses are not concerned, nor are denylists, patterns, name columns (FR-71) and terms added in the review. The check (FR-41 a, FR-45) applies the same rule. | v1.0 | Decision of Fabien Leclercq, 28/12/2026 (trial on the reference Mac) | T |
| FR-78 | `neutralise` shall accept a source document in any folder, except the outputs folder. When the document is in a folder synchronised by iCloud Drive, the first step shall show a warning (terminal, `--json` message, Quick Action notification) that does not name the document and does not stop the run. | v1.0 | Decision of Fabien Leclercq, 28/12/2026 | T |
| FR-79 | `new-study` shall create a study: Secretum asks for the name of its folder, the format of its participant numbers (FR-67) and the first terms of its denylist (sponsor, product, study, sites, investigators, with their variants), typed at the terminal or in a dialog, never on the command line. An answer that cannot be used is asked again with the reason, without quoting it; so is an answer that means "none" ("N/A", "aucun"), which shall never become a format or a term: the answer is left empty instead. It shall then create the study folder with mode 0700, holding a denylist valid with the common one (FR-16), an empty allowlist, `study.toml` and the history of the lists (FR-11), whole or not at all. A spelling given for two terms is refused, never merged; a term that the common denylist already holds is not written again, and the summary says how many. A folder that already exists shall never be changed. It is a human-only operation (SR-06, SR-07): the summary gives the name, the format and the number of terms, not the terms. From the Quick Action Neutralise, it is the last item of the list of studies; it opens the window of FR-85 where `Secretum.app` is installed; otherwise the questions are asked in dialogs, and Secretum goes on with the document, unless no term was given. | v1.0 | Decision of 28/12/2026 | T |
| FR-80 | Secretum shall say why a study cannot be used: the list of studies of the Quick Actions gives the number of folders not listed (no `denylist.txt`, or a name that is not allowed); a refused name or a refused `study.toml` is explained with the expected form; and the first step of `neutralise` shall show a warning when the study has no participant pattern, because participant numbers are then not detected (FR-67). | v1.0 | Trial on the reference Mac, 28/12/2026 | T |
| FR-81 | From a Quick Action, Secretum shall show no message when the person cancels (choice of the study, question, confirmation, macOS authentication): nothing more is done, and the log records it. A command that does not succeed shall show one alert only: what happened as its title, then the reason in short sentences, without the notice of use (FR-63) or requirement numbers. The error window of macOS shall appear only if Secretum could not start or show its result, with one sentence. A dialog that macOS cannot show is not a cancel: it is reported. | v1.0 | Trial on the reference Mac, 30/12/2026 | T, D |
| FR-82 | For a study with sites in France, Secretum shall detect the French towns that have a hospital, as `LOCATION`, and the French hospitals, as `SITE`, from a closed list supplied with it (`secretum/detect/data/french_places.tsv`, written from the open data of the national register of health establishments, FINESS, and completed in the code with the main sites of the university hospitals), without any download at run time. A town is detected when its words start with a capital letter ("Rennes", "RENNES", "La Rochelle", "du Mans"), with or without accents and hyphens, and not after a courtesy title ("Dr Laval"). A hospital is detected when a word such as "CHU", "Hôpital" or "Clinique" stands before a town or a name of the list, or an English "Hospital" after a town. A town whose name has another usual meaning in French or in English ("Tours", "Nice", "Vienne", "Sens"), or is also a first name or a common surname ("Albert", "Beaumont") (closed list in `secretum/detect/french_places.py`) needs a decision (FR-40); "Eu" is left out, and so are "Change", "Sees" and "Vitre" without the accent that the names of the towns bear, unless they are in capitals. The setting `sites_in_france` of `study.toml` turns this detection off (`false`); it is on when the study says nothing, and the run report says whether it was used. The allowlist applies (FR-05), and the check (FR-41 a, FR-45) follows the same rule. | v1.0 | Decisions of Fabien Leclercq, 30/12/2026 | T |
| FR-83 | Secretum shall propose the organisations, sites and persons that the document itself names, from closed sets of rules in French and in English, without any model: (a) as `SITE`, an establishment named by a usual word ("Centre hospitalier", "Clinique", "Institut", "Infirmary", "Hospital"…) with the capitalised words of its name, also when it is not in the list of FR-82; (b) the value that stands beside a label, below a column header, after a label and a colon on a line, or after a phrase such as "sponsored by": `SPONSOR` (sponsor, promoteur), `CRO` (CRO, contract research organisation), `VENDOR` (central laboratory, supplier, prestataire…), `SITE` (site, investigational site, centre investigateur…) and `PERSON` (investigator, coordinator, coordonnateur, medical expert, project manager…), then, for an organisation, its name without its legal form and its distinctive word ("Castelrive" for "Castelrive Clinical Research"). Only a label made of listed words counts ("Sponsor protocol identifier" does not), and a value is left out when it is a marker of a missing value, a job title, a sentence, or made only of words that the document also writes in lower case. A term found beside a label is looked for in the whole file and its name; a single word is found, and replaced, only where it has a capital letter. All these proposals need a decision (FR-40), except an establishment whose name holds a hospital found by FR-82; none is ever added to a list without the decision of a person. The allowlist applies (FR-05), and the check (FR-41 a, FR-45) follows the same rules. | v1.0 | Decisions of Fabien Leclercq, 30/12/2026 (trial of the ORTOLAN protocol) | T |
| FR-84 | Secretum shall propose the first terms of a study denylist from one or several documents (protocol, synopsis, list of sites), without any generative model: the organisations, sites and persons of FR-83, FR-82 and FR-04, and, by closed rules, the registration numbers, the codes of the product and of the study, and the names in capitals or between brackets that a word beside them names as a product or a study. The proposals are given by family (`SPONSOR`, `CRO`, `VENDOR`, `PRODUCT`, `STUDY`, `SITE`, `INVESTIGATOR`, `PERSON`, `LOCATION`, `TERM`), one line for each organisation, site, product or person with the other ways in which the documents write it, the number of places and the context of the first one. A line that rests on the language model alone or on a weak sign is proposed unticked. A surname alone is never proposed as a spelling of a person. The format of the participant numbers (FR-67) is proposed when the documents hold numbers of one format. For a study that exists, its terms are not proposed again, and a new spelling is proposed with its term. Nothing is written: a proposal enters a list only by FR-85 or FR-86. | v1.0 | Decisions of Fabien Leclercq, 30/12/2026 | T |
| FR-85 | `Secretum.app` shall let a person create a study in a window: name of the folder, documents to read (several, or none), sites in France or not (FR-82), then the terms of FR-84 by family, which the person ticks, corrects, groups under one code, separates, moves to another family or completes, and the format of the participant numbers. Only the name of the folder is required, because the other information may not be known yet. The study is then written by the rules of FR-79, after macOS authentication (SR-06). Every reason to refuse that can be known before is given before the authentication. "New study…" in the Quick Action Neutralise opens this window with the document; where `Secretum.app` is not installed, the questions of FR-79 are asked instead. The window holds no rule of detection, replacement or lists: it calls `secretum window`, which reads one JSON request on its standard input and writes one JSON answer. The window is in French on a Mac in French, otherwise in English. | v1.0 | Decisions of Fabien Leclercq, 30/12/2026 | T, D |
| FR-86 | `Secretum.app` shall list the studies, with their number of terms and, as a reminder that blocks nothing, their families still empty; a study that cannot be read is shown as such and does not hide the others. A person shall be able to complete a study at any time, from new documents or by typing: new terms, new spellings of a term of the study, format of the participant numbers, sites in France. The lines and codes already in the denylist shall never be changed or removed by this function, so that a document neutralised before is still restored and read with the same codes; new terms take free codes. The change is refused if the denylist was changed since the window read it, and is written whole or not at all, with the history of FR-11, after macOS authentication (SR-06). | v1.0 | Decisions of Fabien Leclercq, 30/12/2026 | T, D |

## 4. Technical requirements

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| TR-01 | Secretum shall run on macOS 26 and on the previous major version (macOS 15), on Apple silicon, without a dedicated graphics processor. | v1.0 | ET-01 | D |
| TR-02 | Secretum shall install without administrator rights, through a documented script (`scripts/install.sh`) that uses uv to create an isolated Python environment, installs the `secretum` command in `~/.local/bin`, creates the Finder Quick Action, and asks for the working folder that holds the three folders of TR-08 (default `~/IA`), or takes them from the options `--data-root`, `--sources` and `--outputs` without asking. The folders chosen shall pass the checks of SR-03 before they are recorded in the configuration file; an existing configuration is replaced only when the user says so, and is then kept in a copy. The script shall refuse an incomplete copy of Secretum, and stop if the installed code is not the code of that copy; no command is then available, also when an earlier version was installed. For users who are not developers, Secretum shall also be provided as a small macOS application, `Secretum.app`, that installs, updates and uninstalls it without the Terminal and without uv on the Mac: it holds a copy of Secretum and a pinned uv, runs the same script, asks for the working folder in a window, and speaks French on a Mac in French, otherwise English. It also shows the studies (FR-85, FR-86); documents are neutralised, checked and restored with the Quick Actions (FR-44). Its Swift sources shall compile in the continuous integration. It is not signed with a Developer ID during the beta (decision of 28/12/2026), so the user guide shall explain how to allow it in System Settings. No signed application is required in v1.0. | v1.0 | ET-03 | D |
| TR-03 | On the reference workstation, Secretum shall process a 300-page Word document in less than 5 minutes and a table of 100,000 rows and 200 columns in less than 10 minutes, review time excluded. *These values are a floor; the target is to be raised after the first measurement in batch 1.* | v1.0 | ET-04 | T, D |
| TR-04 | Detection, replacement, restore and checks shall be written in cross-platform Python. Code specific to macOS (Keychain, user presence, Quick Actions, later Vision) shall be isolated behind small interfaces in separate modules. | v1.0 | ET-05 | I |
| TR-05 | Secretum shall be published under EUPL-1.2 and shall use only components whose licence is compatible with that publication. No component under AGPL (for example PyMuPDF) shall be used. Each component shall be listed with its version and licence in `docs/validation/components.md`. | v1.0 | ET-06 | I |
| TR-06 | The repository shall contain only code, documentation, the validation package and the fictitious STUDY-99 test set. No list, mapping table, review file, log or real document shall be committed. Before each publication, the repository shall be checked by Secretum itself and by a human review (protection measure P7). | v1.0 | ET-07, P7 | I, T |
| TR-07 | Secretum shall use Python 3.12 or later. The source shall pass `mypy --strict` on `src/` and `ruff check`. Each source file shall start with the SPDX header `EUPL-1.2` and `Copyright (c) Fabien Leclercq`. | v1.0 | CLAUDE.md, P1 | T, I |
| TR-08 | The data root (default `~/IA/Secretum/`), the confidential folder (default `~/IA/Confidentiel/`; key `sources`, option `--sources`) and the outputs folder (default `~/IA/Sorties-IA/`) shall be configurable. The layout of the data root shall be the one in Appendix B. | v1.0 | §11 of source | T |
| TR-09 | The local model used by `propose` shall be configurable. The default is the Ollama model `gemma4:26b-a4b-agent`, subject to evaluation on the STUDY-99 test set before qualification. | v1.0 | §11 of source | T, A |
| TR-10 | The STUDY-99 test set shall contain, in each v1.0 format, the exact list of elements to replace, and the traps listed in section 4.3 of the source: names that are also common words (Blanc, Petit, Marie); doctors' names inside scale or sign names; dates in words; numbers in headers; text in comments and tracked changes; metadata; and Word documents where a name or a study code is split over several runs, with partial formatting, spell-check marks, fields, hyperlinks and tracked changes. It shall be published with the code. | v1.0 | §4.3 of source | I |
| TR-11 | The test set shall be replayed automatically at each change of version of Secretum, of a component, of a model or of a common list, and the dated results shall be kept in `docs/validation/test-reports/`. | v1.0 | §4.3 of source | I, T |
| TR-12 | The optional "clinical free text" module (eds-pseudo with PyTorch) shall be installable separately, without changing the light-mode installation. | v1.1 | EF-04 | D |
| TR-13 | Secretum shall be available as a packaged macOS application (for example built with py2app or Briefcase, or a SwiftUI front end over the same Python core), signed with a Developer ID and notarised by Apple, installable without administrator rights and without uv. The command line and the validated core stay the same; the packaging shall be qualified (IQ) on the reference workstation. Its window is brought forward to v1.0 with `Secretum.app` (TR-02, FR-85, FR-86); what remains for v1.6 is the signature, the notarisation and the qualification of the packaging. Decision of Fabien Leclercq, 16/12/2026: "en V4 et V5", renumbered v1.6 (macOS application) and v1.7 (Windows port) on 28/12/2026. | v1.6 | Decision of 16/12/2026 | D, I |
| TR-14 | Secretum shall be ported to Windows: user presence by Windows Hello (SR-06), disk encryption checked with BitLocker (SR-02), synchronised folders of OneDrive refused like iCloud Drive (SR-03), an Explorer context menu in place of the Finder Quick Action (FR-44 b), a continuous-integration job on Windows, and IQ/OQ on a Windows reference workstation. The platform code stays behind the host interfaces of TR-04. Decision of Fabien Leclercq, 16/12/2026: "en V4 et V5", renumbered on 28/12/2026. | v1.7 | Decision of 16/12/2026 | T, D |
| TR-15 | Before the development of v1.3, the code produced up to v1.2 shall undergo a maintainability audit: structure and module boundaries, complexity, duplication, readability, quality of the tests and of the documentation, dependencies. The findings and the corrections decided shall be recorded in `docs/validation/`, and the corrections made before the v1.3 features. Decision of Fabien Leclercq, 16/12/2026: "prévois pour la V2 un audit de maintenabilité du code produit en V1", renumbered v1.3 on 28/12/2026. | v1.3 | Decision of 16/12/2026 | I |
| TR-17 | The replay of TR-11 shall also measure the detection on a new study, that is on a document read with empty lists: at least one document in French and three in English, two of which were written after the detection rules (the trial synopsis of `tests/fixtures/calanque/`) or apart from them (the complete protocol of `tests/fixtures/marjolaine/`). For each document, it shall also give the terms of the study denylist that FR-84 proposes and those that it misses. The report shall give the rows of the review file, those that need a decision, the false rows, and the share of the expected values found per category. | v1.0 | Trial of 30/12/2026, whose document was outside the measurement of TR-11 | T |

## 5. Security requirements

| ID | Requirement | Release | Source | Verif. |
| --- | --- | --- | --- | --- |
| SR-01 | Mapping tables and date keys have the status of confidential documents, like the lists (SR-02). Secretum shall not encrypt them: they are protected by FileVault and by the permissions of the data root. *Decision of Fabien Leclercq, 16 December 2026; this departs from ES-01 of the French source.* Secretum shall record the SHA-256 hash of each mapping table in the run report and the log, and `restore` shall refuse a mapping table whose hash does not match. | v1.0 | ES-01, decision of 16/12/2026 | T |
| SR-02 | Denylists, allowlists, model proposals, review files, mapping tables and date keys have the status of confidential documents. They shall not be encrypted file by file, so that they remain readable and comparable. Secretum shall create the data root with permissions restricted to the user (mode 0700), shall check at each run that FileVault is enabled, and shall refuse to run if it is not. A study folder of the user created by hand with broader permissions (the Finder gives 0755) shall be restricted to 0700 when a run is created in it; a link, or a folder of another user, is refused. | v1.0 | ES-01 | T |
| SR-03 | Secretum shall keep three separate folders: confidential folder (restored files; source documents may stay elsewhere, FR-78), data root (lists, runs, mapping tables), outputs. It shall refuse a configuration where any of these folders is inside another, or where the data root is inside a folder synchronised by iCloud Drive. Only the outputs folder shall receive files ready to be sent. | v1.0 | ES-02 | T |
| SR-04 | No original value shall be written to the log, a report, an error message, an exception text, the standard output, a temporary file or a test snapshot. Temporary files shall be created in the run folder and deleted at the end of every run, including after an error. The standard output of `secretum window` (FR-85) holds original values, because the window shows them to the person: it goes through a pipe to `Secretum.app`, is refused when it is a terminal, and is never written to a file; its messages hold no value. The only other exceptions are the review file (SR-05) and the override justification file (FR-46), both kept in the run folder; the justification typed by the user is also shown back to them on the terminal, in the summary before the macOS authentication (SR-06). | v1.0 | ES-03, CLAUDE.md | T |
| SR-05 | The review file contains original values. It shall be created only in `runs/<run ID>/`, never in the outputs folder, and deleted with the run's mapping table (FR-24), with any copy of it saved in the run folder. | v1.0 | ES-03 | T |
| SR-06 | Restore, purge, list validation, creation or completion of a study, application of the review decisions and check override shall require user presence: an interactive terminal, the window of `Secretum.app` (FR-85), or a macOS dialog when Secretum runs from a Finder Quick Action (`--dialog`, decision of 17/12/2026), on which Secretum first shows what the operation will do (the operation, the run ID and its effects; for an override, the justification), and macOS authentication (Touch ID or the session password) through the macOS LocalAuthentication framework. Limit: an agent that runs inside a pseudo-terminal could pass the interactive terminal check, and an agent can start a command with `--dialog`, which shows the dialog on the user's screen, or send to `secretum window` the request that the window sends; the request of macOS then names the study and the number of terms; the macOS authentication is the barrier that an agent cannot pass, and any failure of it (framework missing, cancelled, 120 s timeout, error) refuses the operation. | v1.0 | ES-04 | T, D |
| SR-07 | Human-only operations (list validation, creation or completion of a study, application of the review decisions, check override, restore, purge) shall not be available to an agent. The agent skills shall call only `propose`, the detection step of `neutralise`, and `check`, and never `window`, whose answers hold original values. The human-only commands shall refuse to run without an interactive terminal, a Quick Action dialog or a request of the window, and shall always require SR-06. | v1.0 | EF-44, CLAUDE.md | T |
| SR-08 | Secretum shall make no network connection at run time and send no telemetry. The only exceptions are: (a) `propose`, which connects only to Ollama on a loopback address, and refuses any other address; (b) the installer's downloads, at an installation or an update started by the user: Python, the components, the build tool and the spaCy models. The public suffix list used by Presidio's e-mail recogniser shall be supplied as a local copy, with its download disabled. Secretum shall block any non-loopback socket connection opened by itself or its components at run time and treat it as an error. | v1.0 | ET-02, CLAUDE.md | T, D |
| SR-09 | All components and models shall have pinned versions, and their hashes shall be verified at installation (uv lock file, hash of each spaCy model), the tool that builds the `secretum` package included: the build itself shall run without network access. Secretum shall not update itself or its components automatically. | v1.0 | ES-05 | I, T |
| SR-10 | Purging a run shall delete its files. The user guide shall state that copies of the mapping table may remain in backups (Time Machine) after a purge, and recommend encrypted backups. | v1.0 | EF-24 | T, I |
| SR-11 | On any error or ambiguity (unreadable part, unsupported content, failed check, missing or altered mapping table, invalid review file), Secretum shall block the export, keep no transformed file in the outputs folder, and explain the reason without quoting an original value. | v1.0 | CLAUDE.md | T |
| SR-12 | `propose` shall read source documents only from the paths the user gives, and shall store the model's output only in `<STUDY>/proposals/`. | v1.0 | EF-12 | T |
| SR-13 | Restored files shall never be written to the outputs folder. The destination is the `restored/` sub-folder of the confidential folder (TR-08), created at the first restore, not before. | v1.0 | ES-02 | T |
| SR-14 | Optional encryption of mapping tables and date keys by Secretum, with one key per run stored in the macOS Keychain and access confirmed by Touch ID; purge deletes the key. *Withdrawn from v1.0 on 16 December 2026 (Q6); kept as a later feature.* | Later, not planned | Former ES-01 | T |
| SR-15 | Secretum shall also refuse a data root inside a folder synchronised by another cloud service (Dropbox, Google Drive, OneDrive, Box and any provider under `~/Library/CloudStorage/`), as SR-03 does for iCloud Drive. Decision of Fabien Leclercq, 16/12/2026: "3. voir en V3" (other cloud services), renumbered v1.5 on 28/12/2026. | v1.5 | Decision of 16/12/2026 | T |
| SR-16 | The installed `secretum` command, and therefore the Quick Actions that run it, shall load only the code installed by the installer. It runs Python in isolated mode, which ignores `PYTHONPATH` and the other `PYTHON*` variables, the current folder and the packages of the user account; the installer ignores the same variables. | v1.0 | Trial on the reference Mac, 28/12/2026 | T |

## 6. Interfaces

### 6.1 Command line (informative, to be fixed in design)

| Command | Purpose | Agent skill | Human-only |
| --- | --- | --- | --- |
| `secretum propose --study STUDY-99 <files…>` | Ask the local model for denylist and allowlist proposals | `secretum-propose` | No |
| `secretum propose --validate <proposal file>` | Accept or reject each proposed term, then update the lists | — | Yes |
| `secretum neutralise --study STUDY-99 <file>` | Detect, create the run and the review file; stop before replacement | `secretum-neutralise` | No |
| `secretum neutralise --run <run ID>` | Read the review file, replace, check, export | — | Yes |
| `secretum check <file>` or `--run <run ID>` | Check a file (U4) or a run | `secretum-check` | No |
| `secretum check --override <run ID>` | Override a failed check, with justification | — | Yes |
| `secretum restore --run <run ID> <returned file>` | Restore original values | — | Yes |
| `secretum purge --run <run ID>` | Delete a run's mapping, keys and review file | — | Yes |
| `secretum new-study [--study <STUDY>]` | Create a study: folder, lists, settings (FR-79) | — | Yes |
| `secretum window <action>` | Answer the window of `Secretum.app` (FR-84 to FR-86); not for a person at a terminal | — | `create` and `complete`: yes |

### 6.2 Finder Quick Action

The installer creates Quick Actions (Automator services in `~/Library/Services`) that call the command line with `--dialog` on each selected file. In v1.0: "Secretum – Neutralise" (first step; the study is chosen in a list, whose last item creates a study, FR-79, FR-85), "Secretum – Apply review" (second step, on the `review.xlsx` of a run folder only: any other file, such as a copy, an export or the source document, is refused with a message before any confirmation; the run is the one whose folder holds that file), "Secretum – Check" (the study is chosen in a list; on a file of the outputs folder named with the run ID of an existing run, `check --run` of that run, FR-45, FR-62) and "Secretum – Restore" (run ID taken from the returned file's name; a Finder window opens with the restored file selected, whose name holds the run ID once). With `--dialog`, a human-only operation is shown in a macOS dialog (operation, run ID, effects), then confirmed by macOS authentication (SR-06); the justification of an override is typed in a dialog (FR-46). The Quick Action shows the result in a macOS notification, or an alert when the command did not succeed, without any original value (decision of 17/12/2026), and no message after a cancel (FR-81). After the first step, the notification gives the run ID and the number of values to review, and a Finder window opens on the run folder with `review.xlsx` selected; after Apply review, when the file is exported, a Finder window opens on the outputs folder with the exported file selected (findings on the reference Mac, 18/12/2026), or, when the check failed, on the run folder with `report.md` selected. The restored file is shown also when the restore has anomalies. The window opens before an alert, and the message gives the next step in one sentence (request of 28/12/2026).

### 6.3 AnythingLLM agent skills

Three folders under AnythingLLM's `plugins/agent-skills/`, following the model of the existing skills: each `handler.js` calls the `secretum` command through the `fin-de-tache` wrapper, with `--json`, and returns the summary to the agent. Source files live in `integrations/anythingllm/agent-skills/`.

### 6.4 Ollama

HTTP API on `127.0.0.1:11434`. Used only by `propose`.

## 7. Verification

- Each v1.0 requirement shall be verified by the method given in its table, through the test protocols of `docs/validation/test-protocols/`.
- The acceptance criteria are set in `VMP.md`. As decided on 16 December 2026, they are: 100 % for denylist terms, known-format identifiers, exact restore and the alert on deliberately altered codes; for names and dates in free text, before human review, at least 90 % in v1.0 and at least 95 % in v1.1; after human review, 100 %. These thresholds are confirmed or adjusted after the first measurement in batch 1, before approval of the VMP. Names and dates in structured listings (CSV cells) are reported separately from those in documents (Word, Excel, text, Markdown), and the same threshold applies to both (decision of 16 December 2026 after the first measurement, DEV-2026-001; name columns detected by FR-71).
- A test shall never be relaxed to pass. A deviation shall be recorded in `docs/validation/deviations/`.

## 8. Decisions on the open questions (16 December 2026)

The French source left these points open. Fabien Leclercq decided them on 16 December 2026.

| ID | Question | Decision | Requirements |
| --- | --- | --- | --- |
| Q1 | Per-column rules for Excel and CSV: v1.0 (section 3.5 of the source) or v1.1 (roadmap, section 11)? | v1.1, with use case U2. In v1.0, every cell is processed as free text. | FR-53, FR-56 |
| Q2 | A term in both the denylist and the allowlist: which wins? | The denylist, with a warning (fail safe). | FR-05, FR-16 |
| Q3 | May an agent apply the review decisions of a run? | No. Applying the review decisions is a human-only operation requiring user presence. The agent may only run detection and create the review file. | FR-40, SR-06, SR-07 |
| Q4 | Rows without a decision in the review file: accepted or blocking? | Accepted: the default is to replace. Changed on 30/12/2026 for the names and places that only the language model finds, and for the towns whose name has another usual meaning: a decision is needed, because a false name accepted by default was replaced everywhere in the document. | FR-40 |
| Q5 | FileVault disabled: refuse to run or only warn? | Refuse to run. | SR-02 |
| Q6 | Encryption of mapping tables and date keys. | No encryption by Secretum; FileVault and folder permissions. | SR-01, SR-10 |
| Q7 | Number of digits in codes. | 2 for sites and investigators, 4 for the other categories; to be confirmed on the test bench. | FR-21 |
| Q8 | Destination of restored files. | `~/IA/Confidentiel/restored/` by default. | SR-13 |
| Q9 | Document properties such as author and company. | Processed like the text (codes), and reported by U4 checks. | FR-50, FR-45 |
| Q10 | Previous macOS version to support. | macOS 15 Sequoia. | TR-01 |
| Q11 | May the independent denylist search of the check reuse the normalisation and matching of detection? | No. It has its own normalisation and search, so that one defect cannot hide itself (risk R-06). An automated test enforces it. | FR-41 |

## 9. Differences from the French source v0.3

- The EF, ET and ES identifiers become FR, TR and SR, keeping their numbers where possible. Appendix C gives the correspondence.
- EF-21: the code syntax is fixed (FR-21, Q7).
- EF-44: applying the review decisions is added to the human-only operations (Q3).
- New requirements, created to make the source testable or to close gaps: FR-07, FR-08, FR-16, FR-17, FR-25 to FR-27, FR-36, FR-45 to FR-49, FR-52, FR-61 to FR-71, TR-07 to TR-11, SR-07 and SR-10 to SR-13.
- The format table of section 3.5 becomes FR-50 to FR-62. FR-56 (per-column rules) is placed in v1.1 (Q1).
- ES-01: mapping tables and date keys are no longer encrypted by Secretum (decision of 16 December 2026). They have the same status as the lists: FileVault and folder permissions. Rule 4 of `CLAUDE.md` must be aligned.
- ES-03 is split into SR-04 (no original value) and SR-05 (review file).

## Appendix A. Code categories

| Category | Code form | Content | Release |
| --- | --- | --- | --- |
| SPONSOR | `{SPONSOR}` or `{SPONSOR_nnnn}` | Sponsor names | v1.0 |
| PRODUCT | `{PRODUCT}` or `{PRODUCT_nnnn}` | Product names and codes | v1.0 |
| STUDY | `{STUDY}` or `{STUDY_nnnn}` | Study numbers, acronyms | v1.0 |
| SITE | `{SITE_nn}` | Investigational sites | v1.0 |
| INVESTIGATOR | `{INVESTIGATOR_nn}` | Investigators | v1.0 |
| PERSON | `{PERSON_nnnn}` | Other person names | v1.0 |
| PATIENT | `{PATIENT_nnnn}` | Participant identifiers | v1.0 (codes); v1.1 (participant tables) |
| DATE | `{DATE_nnnn}` | Dates | v1.0 |
| EMAIL | `{EMAIL_nnnn}` | E-mail addresses | v1.0 |
| PHONE | `{PHONE_nnnn}` | Telephone numbers | v1.0 |
| NIR | `{NIR_nnnn}` | French social security numbers | v1.0 |
| ADDRESS | `{ADDRESS_nnnn}` | Postal addresses | v1.0 |
| POSTCODE | `{POSTCODE_nnnn}` | Postcodes | v1.0 |
| LOCATION | `{LOCATION_nnnn}` | Cities and other places | v1.0 |
| ID | `{ID_nnnn}` | Other identifiers of known format: SIREN, SIRET, IBAN, RPPS (FR-68), medical record numbers | v1.0 |
| INITIALS | `{INITIALS_nnnn}` | Participant initials (FR-69) | v1.0 |
| CRO | `{CRO}` or `{CRO_nnnn}` | Contract research organisations, from the denylist | v1.0 |
| VENDOR | `{VENDOR}` or `{VENDOR_nnnn}` | Other service providers (laboratory, data capture), from the denylist | v1.0 |
| TERM | `{TERM_nnnn}` | Other confidential sponsor terms from the denylist | v1.0 |

Unnumbered forms (`{SPONSOR}`) are allowed only in a denylist, when the study has a single value for the category.

## Appendix B. Data root layout

```
~/IA/Secretum/
  common/
    denylist.txt
    allowlist.txt
    history/
  .last-run            highest run number given in the whole data root; it never goes
                       down, so a number is never given twice (FR-22)
  STUDY-99/
    denylist.txt
    allowlist.txt
    study.toml         study settings, such as the participant number pattern (FR-67)
    proposals/
    history/
    runs/
      2027-01-12_R0001/
        run.json           run ID, study, SHA-256 of the source and of the mapping
                           table, list versions; no original value (SR-01)
        mapping.json       code -> original value, not encrypted (SR-01)
        date-keys.json     per-participant date shift (v1.1)
        report.md          no original value (FR-42)
        review.xlsx        review file, deleted with the run (SR-05)
        restore-<UTC>.md   restore report, codes only (FR-27)
  logs/
```

## Appendix C. Correspondence with the French source

| Source | SRS | Source | SRS | Source | SRS |
| --- | --- | --- | --- | --- | --- |
| EF-01 | FR-01 | EF-20 | FR-20 | EF-41 | FR-41 |
| EF-02 | FR-02, FR-09 | EF-21 | FR-21 | EF-42 | FR-42 |
| EF-03 | FR-03 | EF-22 | FR-22 | EF-43 | FR-43 |
| EF-04 | FR-04, TR-12 | EF-23 | FR-23 | EF-44 | FR-44, SR-07 |
| EF-05 | FR-05 | EF-24 | FR-24, SR-10 | ET-01 | TR-01 |
| EF-06 | FR-06 | EF-30 to EF-35 | FR-30 to FR-35 | ET-02 | SR-08 |
| EF-10 | FR-10 | EF-40 | FR-40 | ET-03 | TR-02 |
| EF-11 | FR-11 | §3.5 formats | FR-50 to FR-62 | ET-04 | TR-03 |
| EF-12 | FR-12 | P3 | FR-63 | ET-05 | TR-04 |
| EF-13 | FR-13 | P4 | FR-66 | ET-06 | TR-05 |
| EF-14 | FR-14 | P7 | TR-06 | ET-07 | TR-06 |
| EF-15 | FR-15 | ES-01 | SR-01, SR-02 | ES-02 | SR-03 |
| ES-03 | SR-04, SR-05 | ES-04 | SR-06 | ES-05 | SR-09 |

## Document history

| Version | Date | Changes |
| --- | --- | --- |
| 0.1 | 16 December 2026 | First draft, translated and refined from the French requirements specification v0.3 |
| 0.2 | 16 December 2026 | Q6 decided: mapping tables and date keys not encrypted by Secretum (SR-01, SR-02, SR-06, SR-10, FR-22, Appendix B) |
| 0.3 | 16 December 2026 | Q1 to Q10 decided (section 8); review application becomes human-only (FR-40, SR-06, SR-07, section 6.1) |
| 0.4 | 16 December 2026 | SR-14 added: optional encryption of mapping tables as a later, unplanned feature |
| 0.5 | 16 December 2026 | FR-67 to FR-70 added after the STUDY-99 test set: participant numbers, SIREN/SIRET/IBAN/RPPS, initials, overlapping detections; INITIALS category |
| 0.5.1 | 16 December 2026 | Editorial: Appendix B lists `run-numbers/`, `run.json` and `study.toml` |
| 0.5.2 | 16 December 2026 | FR-68 changed (decision of 16/12/2026): an RPPS number is neutralised only with the word "RPPS" nearby; an 11-digit number that may be an RPPS number without it is reported for a check by hand, not replaced |
| 0.5.3 | 16 December 2026 | FR-41: detections next to a code, no review file before batch 2, limit of independence of the new detection; FR-45: `--study`, reported items that do not fail the check |
| 0.5.4 | 16 December 2026 | After the first STUDY-99 measurement: FR-71 added (name columns), FR-70 exception for courtesy titles, section 7 reports listings and documents separately with the same threshold (DEV-2026-001, DEV-2026-002); after independent review, FR-71 headers made of name words and qualifiers, missing-value markers, 80-character cap, allowlist and denylist codes in name columns |
| 0.5.5 | 16 December 2026 | FR-42: report written before the export, states whether the check allows it; FR-43: fixed messages, user from the system account, log file permissions, status when the log fails, refusals before the data root check |
| 0.6 | 16 December 2026 | Q11 decided: the independent denylist search of the check (FR-41 b) shares no code with the normalisation and matching of detection |
| 0.6.1 | 16 December 2026 | FR-40: layout of the review file and what makes it invalid (batch 2, task 2) |
| 0.6.2 | 16 December 2026 | FR-41: a courtesy title alone just before a code does not fail the check (decision of 16/12/2026; 0.6.1 is the review file change, PR #21) |
| 0.6.3 | 16 December 2026 | FR-40, FR-41: applying the review decisions (batch 2, task 3); FR-46: justification rules; FR-47: copy of the source in the run folder; FR-43: justification in the log; FR-46: checked file hash, structured run state, export before the record; FR-48: status 7; FR-49: second step refused if what the proposals depend on changed; SR-06: typed run ID and limit of the terminal check (0.6.2 is the FR-41 title change, PR #22) |
| 0.6.4 | 16 December 2026 | FR-24: what purge deletes and keeps, purged runs refused by the other operations (batch 2, task 4); FR-72 added: glossary of clinical research terms, planned for v2.0 (decision of 16/12/2026) |
| 0.6.5 | 16 December 2026 | Decisions of 16/12/2026: SR-06, no run ID typed, the operation and its effects are shown before macOS authentication; FR-46, FR-43, FR-24: the justification of an override is kept in `override.txt` in the run folder, the report and the log record its SHA-256 only, purge deletes it; FR-46: report checked before the override (external review (Gemini) of PR #23); FR-46: justification typed at the terminal, never on the command line (independent review of PR #25); SR-04: the override justification file is the second exception (external review (Gemini) of PR #25) |
| 0.6.6 | 16 December 2026 | FR-05: a Presidio span that overlaps an allowlisted term is cut, remaining parts replaced if they hold a word of two letters (decision of 16/12/2026, anomaly #20) |
| 0.6.7 | 16 December 2026 | Decisions of 16/12/2026: FR-16, one code on several lines of the denylists refused; FR-73 added, authors of bibliographic references kept (v1.1); TR-13 packaged macOS application (v4.0); TR-14 Windows port (v5.0); SR-15 other cloud services refused (v3.0). Version 0.6.6 is the FR-05 change of PR #28 |
| 0.6.8 | 16 December 2026 | FR-23: restore refused for a run without applied decisions or purged, codes of the neutralised file taken from the mapping table; FR-27: restore report in the run folder (batch 2, task 5, `restore` command). |
| 0.6.9 | 16 December 2026 | FR-45: `check --run` (decision of 16/12/2026: denylist terms and the run's mapping values fail the check, new detections for information); TR-15 added: maintainability audit of the v1 code before v2.0 (decision of 16/12/2026) |
| 0.6.10 | 17 December 2026 | FR-40: an accepted value is replaced at every occurrence not covered by the allowlist, unless it has fewer than 4 letters or digits (decisions of 17/12/2026, anomaly #37) |
| 0.6.11 | 17 December 2026 | FR-26: restore of Word and Excel files, part by part, and its known limits (batch 2, `restore` of Office files). |
| 0.6.12 | 17 December 2026 | FR-41: after the review, detections in a part that holds a code do not fail the check unless they hold an accepted value as a whole word; they are listed in the report by part and category (decision of 17/12/2026, anomaly #45) |
| 0.6.13 | 17 December 2026 | SR-06: human-only operations confirmed in a macOS dialog from a Finder Quick Action (`--dialog`), then macOS authentication; section 6.2: four Quick Actions, including "Secretum – Apply review" (decision of 17/12/2026, batch 3); after the trial on the reference Mac (18/12/2026): FR-40, Apply review reads only `review.xlsx` and refuses a newer copy, review file protected except the decisions, with a "How to review" sheet, characters that cannot be seen written as `<U+XXXX>` so that a review saved in Numbers can be read; FR-24 and SR-05, copies of the review deleted by purge; section 6.2, short notification and Finder window after the first step, Finder window on the exported file after Apply review, Check of an exported file done as `check --run`, restored file named with the run ID once and shown in the Finder |
| 0.6.14 | 18 December 2026 | FR-41: the run ID at the end of a transformed file name is left out of the new detection on the name (anomaly #57) |
| 0.6.15 | 18 December 2026 | FR-35: reason for disabling date shifting reworded; the second fictitious test study (OSA) removed from the test set (decisions of Fabien Leclercq, 18/12/2026) |
| 0.7 | 28 December 2026 | 0.1 beta: releases renumbered in 1.x (section 1.3, decision of 28/12/2026); FR-74 added, common words and Word style names no longer proposed as names or places (anomalies #46 and #59); FR-75 added, allowlist additions proposed from rejected values (v1.2, decision of 18/12/2026); FR-41 and FR-45, the check before the export and `check --run` search for the values of the run by the same rule (anomaly #66); the two FR-41 rows left by a merge joined into one, without change of content; TR-02, the installer asks for the working folder (request of 28/12/2026) |
| 0.8 | 28 December 2026 | FR-76 added, readable messages in a terminal; FR-77 added, country names no longer proposed as places; FR-74, closed list of Word style names; FR-78 added, FR-61, unsupported files refused before authentication, with what to do; SR-03, SR-13 and TR-08, the former sources folder is the confidential folder, for restored files, and a document in iCloud Drive gives a warning; TR-02, the installer compares the installed code with its copy; SR-16 added, the installed command ignores the `PYTHON*` variables; FR-23 and FR-27, codes absent with the document properties given as information, restore with anomalies announced as a restored file (trial on the reference Mac) |
| 0.9 | 29 December 2026 | FR-79 and FR-80 added, creation of a study, reasons why a study cannot be used; SR-02, a study folder created by hand is restricted to 0700; SR-06 and SR-07, creation of a study is a human-only operation; TR-02, `Secretum.app`, installation without the Terminal, unsigned during the beta (decisions of Fabien Leclercq, 28/12/2026); SR-09, hash of the build tool verified and build without network access; SR-08 (b), wording: all the downloads of the installer are named; FR-81 added and section 6.2, messages of the Quick Actions (trial of 30/12/2026); after the trial of an English protocol (decisions of Fabien Leclercq, 30/12/2026): FR-04, English model and choice of the model by the language; FR-40 and Q4, decision needed for the names and places that are not certain; FR-82 added, French towns and hospitals; FR-83 added, terms named by the document itself; FR-40, rows sorted by category; FR-84, FR-85 and FR-86 added, terms proposed from the documents, studies created and completed in the window of `Secretum.app`, with FR-44, FR-79, TR-02, TR-13, SR-04, SR-06 and SR-07; FR-14 and FR-75 brought forward and content of the releases updated (section 1.3); Appendix B, one file for the last run number; FR-74, job titles and titles of headings; TR-17 added, measurement on a new study and of the terms proposed; FR-74, English headings; FR-42 and FR-49; codes `CRO` and `VENDOR` |
