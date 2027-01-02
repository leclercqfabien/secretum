# Secretum: Risk assessment

| Item | Value |
| --- | --- |
| Document | `docs/validation/risk-assessment.md` |
| Version | 0.16, draft for review |
| Date | 31 December 2026 |
| Author | Fabien Leclercq, with Claude (AI development tool) |
| Status | Not approved. To be approved together with the VMP |
| Scope | Secretum v1.0, `SRS.md` v0.5 |

## 1. Method

Each risk is a failure of a function, or of the development process, that can harm participants, the sponsor or the integrity of trial documents. It follows GAMP 5 (second edition), quality risk management:

- **Severity (S)**: H (confidential or personal data sent outside, or a wrong value put into a trial document); M (a function fails visibly, or data protection is weakened without disclosure); L (inconvenience, formatting).
- **Probability (P)** of the failure before controls: H, M, L.
- **Risk class** from S and P: 1 (high) if S = H and P ≥ M, or S = M and P = H; 3 (low) if S = L, or S = M and P = L; 2 otherwise.
- **Detectability (D)** of the failure before harm, with the controls in place: H (blocked or visibly reported), M (found by the user's review), L (silent).
- **Priority** from the class and D: **High** if class 1, or class 2 with D = L; **Low** if class 3 with D = H or M; **Medium** otherwise.

The priority sets the depth of verification (VMP section 3.1). The requirements listed under "Controls" are verified by the tests linked to them in `traceability.csv`.

## 2. Functional risks

| ID | Failure | Effect | S | P | Class | D | Priority | Controls (requirements) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | A denylist term is not replaced (variant, case, accent, line break, punctuation) | Sponsor-confidential content sent outside | H | M | 1 | M | High | FR-03, FR-06, FR-10, FR-17, FR-70; output file name replaced by the same rules as the content, FR-62; independent check FR-41 b |
| R-02 | A personal identifier of known format is not detected (NIR, telephone, e-mail, participant number, SIREN, IBAN, RPPS, initials, dates) | Personal data sent outside | H | M | 1 | M | High | FR-01 a, FR-02, FR-36, FR-67 (study pattern in the study configuration, asked by FR-79; a study without one is shown at the first step, FR-80), FR-68, FR-69; national telephone numbers and postcodes of other countries FR-89; review FR-40; check FR-41 a; *residual risk: a postcode of four or five digits, or a telephone number without a leading zero, that nothing near it points to (no country, prefix, label or street) is not found; the person adds it in the review. In a table, the header of the column points to a postcode or a year of birth, unless a title stands above it; a header over merged cells counts for all its columns (DEV-2026-013). A range of two months without a space ("01/2027-12/2027") stays in clear text, also for a patient (FR-02, decision of 31/12/2026)* |
| R-03 | A name or place in free text is not detected | Personal data sent outside | H | H | 1 | M | High | FR-01 a, FR-04 (model of the language of the document); French towns and hospitals FR-82; streets and towns of other countries FR-89 c, d, with a decision; sites, organisations and persons named by the document FR-83; measurement on a new study TR-17; name columns of tables FR-71; review FR-40, where an accepted value is replaced at every occurrence and the review file gives that number (anomaly #37); *residual risk: a surname that is also a word of the closed list of FR-74, without a courtesy title before it, is not proposed, nor is a surname in the title of a numbered heading when the document also writes it in lower case ("Annex B. Petit"), or a full name whose words are all written in lower case elsewhere in the document ("Annex B. Rose May") (list in the user guide; study denylist for such a name); a first name or surname that is also a country ("France"), alone and without a sign that it is a person, and proposed as a place by the model, is not proposed (FR-77); an accepted value of fewer than 4 letters or digits (a short surname or place) is replaced only where detected; the run report counts these values, threshold decided by the system owner*; *a street of another country without a number, or without a usual word and a postcode, and a town alone that the model does not know, are not found*; acceptance threshold VMP 7.1; notice FR-63 |
| R-04 | A term split over several Word runs, or in a field, hyperlink or tracked change, is not replaced | Confidential content left in the file | H | H | 1 | M | High | FR-50, FR-51; check of the raw XML FR-41 b |
| R-05 | Hidden content is left in the file: comments, tracked deletions, document properties, hidden sheets, rows or columns, alternative text | Confidential or personal data sent outside, unseen by the user | H | M | 1 | L | High | FR-50, FR-52, FR-53, FR-45, FR-41 b |
| R-06 | The check shares a defect with the replacement (common mode) and passes a file that still holds a term | Confidential content sent outside despite a passed check | H | M | 1 | L | High | FR-41 b (independent implementation), enforced by an import rule; acceptance tests VMP 6.2. Residual risk (decision of 17/12/2026, anomaly #45): after the review, a new detection in a part that holds a code does not fail the check unless it holds an accepted value as a whole word, so a value the reviewer missed and the model flags only in the transformed text can pass; it is listed in the report by part and category for a look (replay of 17/12/2026: 22 such detections on STUDY-99 and OSA, none a value of the ground truth), denylist and added terms still block, and the reviewer saw every proposal in the source |
| R-07 | The transformed file reaches the outputs folder before or despite a failed check | File sent without control | H | L | 2 | M | Medium | FR-47, SR-11, FR-46 |
| R-08 | A failed check is overridden, or another human-only operation is performed, by an agent | Uncontrolled export or restore | H | M | 1 | L | High | SR-06, SR-07, FR-44, FR-46. From a Finder Quick Action (`--dialog`, decision of 17/12/2026) the terminal is replaced by a macOS dialog that shows the operation; an agent could start a command with `--dialog`, so the macOS authentication that follows stays the barrier, and a cancelled dialog or authentication refuses the operation |
| R-09 | Restore puts a wrong value into a code (wrong mapping, code collision, code-like string already in the source) | Wrong site, investigator or participant identifier in a trial document | H | M | 1 | L | High | FR-20, FR-21, FR-23, FR-25, FR-27, FR-49, FR-88 (a term proposed after a review never joins two people, sites or companies under one code) |
| R-10 | A code altered or dropped by the external model is silently ignored at restore | Information missing or wrong in the restored document | M | H | 1 | M | High | FR-23, FR-27 (alert on altered or missing codes; a code absent only with the document properties is still listed, as information, decision of 28/12/2026) |
| R-11 | Restore uses a mapping table that was altered or belongs to another run | Wrong values in the restored document | H | L | 2 | M | Medium | SR-01 (SHA-256 verified), FR-22, FR-90 (the run is read in the name of the document; when the person chooses it, the window says that a wrong run gives wrong values, and the unknown and missing codes are listed) |
| R-12 | An original value is written to a log, report, message, exception, temporary file or test snapshot | Confidential data outside the data root | H | M | 1 | L | High | SR-04 (the answers to the window go through a pipe, never to a terminal or a file, FR-85), SR-05, FR-42, FR-43, FR-48; override justification typed at the terminal and kept in the run folder only, never on the command line or in the report and the log (FR-46) |
| R-13 | A network connection is opened at run time (component download, telemetry, update) | Data sent outside without the user's knowledge | H | M | 1 | L | High | SR-08 (run-time block), SR-09; demonstration with the network monitored |
| R-14 | A mapping table, list, review file or override justification is read by an unauthorised person or process | Confidential data disclosed | H | L | 2 | L | High | SR-01, SR-02 (FileVault, mode 0700), SR-03, SR-05; purge FR-24, SR-10 (a failed purge leaves the run's files in place and is reported). *Residual risk accepted: no encryption by Secretum (decision of 16 December 2026, Q6); an agent running in the user's session can read the tables.* |
| R-15 | A restored file is written to the outputs folder | Original values sent outside with the next export | H | L | 2 | M | Medium | SR-13, FR-26 |
| R-16 | An allowlist entry hides a true identifier | Personal or confidential data left in the file | H | L | 2 | M | Medium | FR-05, FR-16 (denylist wins, warning) |
| R-17 | A list is changed without trace, or a term is added without human validation | Detection changes silently; a model decides | M | M | 2 | L | High | FR-11, FR-13, FR-16, FR-79, FR-84 to FR-86, FR-88 (the terms proposed are ticked or typed by a person and confirmed with macOS authentication; codes already given never change; a list changed meanwhile is refused; terms for the allowlist are never ticked beforehand), SR-07 |
| R-18 | Results change silently after a change of component, model, list or tool version | Loss of the validated state | M | M | 2 | L | High | FR-08, FR-49, SR-09, TR-11 |
| R-19 | A data folder is placed inside another, or in a synchronised folder | Confidential data copied to a cloud service | H | L | 2 | M | Medium | SR-03, TR-08 |
| R-20 | The tool runs with FileVault disabled | Data at rest unprotected | H | L | 2 | H | Medium | SR-02 |
| R-21 | The document format or layout is damaged | Inconvenience; rework | L | M | 3 | H | Low | FR-50, FR-54 (encoding, delimiter and quoting preserved), FR-62 (same format) |
| R-22 | An unsupported part or file is processed silently | Content left unprocessed | H | M | 1 | M | High | FR-52, FR-54 (a CSV file whose encoding cannot be determined is refused), FR-61, SR-11 |
| R-23 | The user relies on the tool and skips the review (automation bias) | Missed detections reach the outside | H | M | 1 | M | High | FR-63 (notice), FR-40 (review file; the names and places that are not certain need a decision, so that a review cannot be applied unread, and a false name is no longer replaced everywhere by default), FR-87 (the window shows each value in its text, and cannot apply while a decision is missing; *residual risk: several values can be decided at once*), user guide FR-64 |
| R-24 | A passing `check --run` is read as "safe to send" while new detections, not covered by the run's review, remain in the file | Personal data sent outside | H | L | 2 | M | Medium | FR-45: the message of a pass says it covers the denylist and the run's values only and counts the detections to look at; each detection is listed (category, method, part) on screen and in the `--json` summary; FR-40 review of the run's values; guide `command-line.md` |
| R-25 | The installed command runs other code than the verified one, because a variable of the user account (`PYTHONPATH`) leads to another copy of Secretum, or because `Secretum.app` was replaced and the update was not run | Missed values or skipped checks, with no visible sign | H | L | 2 | M | Medium | SR-16 (Python in isolated mode), TR-02 (installed code compared with the copy at the installation, and with the application each time that it opens), SR-09 |

## 3. Development and lifecycle risks

| ID | Failure | Effect | S | P | Class | D | Priority | Controls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-30 | The AI development tool misreads a requirement, and writes code, tests and ground truth that agree with each other (common mode) | A defect passes every test | H | M | 1 | L | High | VMP 6.2: independent acceptance tests, independent review, mutation testing, human review of the ground truth |
| R-31 | A change is merged without effective human review | Defect or rule breach in the released code | H | M | 1 | L | High | Pull request template, human review record, CI required (VMP 9). *Residual risk: the draft merge commit message already reads `Human review: approved` and can be pasted without reading the diff. Mitigations: the `Reviewed:` line is left empty for the reviewer to state what he actually read; the independent review is posted on the pull request before the human review; the draft is withdrawn while a review has an open blocking finding; DEV-2026-003 follows the records.* |
| R-32 | A behaviour change is made without updating the SRS, tests, traceability matrix and user guide together | Validation package no longer describes the tool | M | M | 2 | M | Medium | `CLAUDE.md`; `test_traceability.py`; pull request checklist |
| R-33 | A test or threshold is relaxed to pass | Defect accepted without decision | H | L | 2 | L | High | SRS section 7; deviation procedure; review of test changes in each pull request |
| R-34 | Real study data is committed to the repository | Confidential data published | H | L | 2 | M | Medium | TR-06; `CLAUDE.md` rule 1; check before publication |
| R-35 | A component with an incompatible licence or a known vulnerability is added | Licence breach or security weakness | M | M | 2 | M | Medium | TR-05, SR-09, `components.md`; automated audit in CI |
| R-36 | The released package differs from the validated source | Unvalidated code in use | H | L | 2 | M | Medium | Signed tags, package SHA-256, release procedure (`change-control.md`); `Secretum.app` runs `install.sh`, which compares the installed code with its copy (TR-02). *Residual risk during the beta: the tag of a beta need not be signed (`change-control.md`, section 6.1); the versions up to 0.1.0b4 are not signed by Apple, and an altered copy of them would look the same. Later versions are signed with a Developer ID and notarised (TR-02, decision of 02/01/2027): macOS refuses an altered copy, and the name of the developer is shown. Whoever holds the private key could sign in his place: it stays in his keychain, its backup is protected by a password, and a compromised certificate is revoked with Apple. Download only from the GitHub page of the project; SHA-256 published with the application.* |
| R-37 | Code specific to macOS is not tested where it runs | Security checks fail on the real workstation | H | M | 1 | M | High | TR-01, TR-04; full suite on the reference workstation on the commit tested for the release (`change-control.md`, section 6, step 3); IQ and OQ on the same workstation; macOS CI job as an addition, when GitHub assigns a runner. *Residual risk during the beta: no IQ or OQ, and the unit and integration tests are run on the reference workstation when GitHub assigns no runner; the file published is tried there by the system owner (`change-control.md`, section 6.1). Residual risk of v1.0: one Mac, and macOS 27 only. On macOS 26, Secretum was only tested during the beta; macOS 15 is not supported (TR-01), but the installer does not refuse it yet* |

## 4. Summary

| Priority | Risks |
| --- | --- |
| High | R-01 to R-06, R-08 to R-10, R-12 to R-14, R-17, R-18, R-22, R-23, R-30, R-31, R-33, R-37 |
| Medium | R-07, R-11, R-15, R-16, R-19, R-20, R-24, R-25, R-32, R-34 to R-36 |
| Low | R-21 |

### 4.1 High-priority modules

This table is the only list of high-priority modules. The VMP (sections 3.1 and 7.2) and `CLAUDE.md` refer to it. A module is high priority when it implements a control of a High risk; it then requires 100 % branch coverage and mutation testing (VMP section 7.2). A module that does not exist yet takes this status when it is written.

| Module (under `src/secretum/`) | High risks | Status on 16/12/2026 |
| --- | --- | --- |
| `netguard.py` | R-13 | Written |
| `detect/` (lists, matching, normalise, patterns, presidio, language, french_places, foreign_formats, foreign_addresses, labels, pipeline, columns) | R-01, R-02, R-03, R-17 | Written |
| `io/` (`ooxml.py`, `docx.py`, `xlsx.py`, `csvfile.py`, `textfile.py`, `formats.py`: readers and writers, format and content checks) | R-04, R-05, R-22 | Written |
| `replace/` | R-09 | Written |
| `neutralise.py` (text units, file names, initials cells, CSV rows) | R-01 (FR-62), R-02 (FR-69), R-05, R-09, R-22 (FR-25, FR-54) | Batch 1, task 6 |
| `restore.py` | R-09, R-10 | Written |
| `check/` (`__init__.py`, `denylist.py`) | R-01 to R-06 | Written |
| `runs.py` (run folders, output file names) | R-01 (FR-62), R-12, R-14 (mode 0700) | Batch 1 |
| `runner.py` (two-step run, check, export to the outputs folder only after a passed check or an override, purge; FR-24, FR-40, FR-46, FR-47) | R-01, R-02, R-03, R-08, R-14, R-22 | Written |
| `config.py`: study configuration (`load_study_config`, participant pattern) | R-02 (FR-67) | Batch 1 |
| `auth.py`, `host/localauth.py`, and the human-only gate of `cli.py` | R-08 | Written (batch 2, task 3) |
| `runlog.py`, `report.py` | R-12 | Written |
| `review.py` (review file, FR-40, SR-05), `review_text.py` (text and marks shown, FR-87) | R-03, R-14, R-23 | Written |
| `liststore.py`, `studies.py` (creation and completion of a study, FR-79, FR-86), `window.py` (FR-85, FR-87, FR-88) | R-12, R-17 | Written |
| `propose/document.py` (first terms of a study, FR-84) | R-01, R-17 | Written |
| `environment.py`, `host/` | R-14, R-37 | Written |

Not high priority, with the reason:

- `notice.py` (R-23): the notice is fixed text, verified by inspection and by its tests; the control of automation bias is mainly procedural (user guide, review file).
- `exitcodes.py`, `__main__.py`: no High risk. The rest of `config.py` (user configuration, R-19, Medium) is covered with the module because the study configuration lives in the same file; if it is split out, only the study part stays high priority.
- R-18, R-30, R-31 and R-33 are controlled by the process (test set replay, independent tests, reviews), not by a module.

## 5. Review

This assessment is reviewed when the SRS changes, after any deviation that reveals an unlisted failure, and at the periodic review (VMP section 10).

## Approval

| Role | Name | Date | Decision |
| --- | --- | --- | --- |
| System owner | Fabien Leclercq | | |

## Document history

| Version | Date | Changes |
| --- | --- | --- |
| 0.1 | 16 December 2026 | First draft |
| 0.2 | 16 December 2026 | External review (Gemini) of PR #6: FR-62 added to R-01, FR-67 study configuration to R-02, FR-24 and SR-10 to R-14, FR-54 to R-21 and R-22; `runs.py`, `config.py` (study configuration) and `check/` in section 4.1 |
| 0.3 | 16 December 2026 | Section 4.1: `runner.py` (R-01, R-02, R-22) added, from batch 1 (`neutralise.py` was added with task 6) |
| 0.4 | 16 December 2026 | External review (Gemini) of PR #23: the two `runner.py` rows of section 4.1 merged into one (R-01, R-02, R-03, R-08, R-14, R-22); R-12: FR-46 (justification typed at the terminal, kept in the run folder); R-14: override justification added |
| 0.5 | 16 December 2026 | R-37: the macOS CI job runs on demand on the release commit and on release tags, no longer on every push to `main` (DEV-2026-004) |
| 0.6 | 16 December 2026 | R-31: residual risk of a pre-written approval in the draft merge commit message, and its mitigations (change-control 0.5) |
| 0.7 | 16 December 2026 | R-24: a passing `check --run` read as "safe to send" while new detections remain (FR-45, decision of 16/12/2026) |
| 0.8 | 17 December 2026 | R-03: an accepted value is replaced at every occurrence, not only where it was detected (FR-40, anomaly #37) |
| 0.9 | 17 December 2026 | R-06: residual risk of detections next to codes not blocking the check after the review (decision of 17/12/2026, anomaly #45) |
| 0.10 | 17 December 2026 | R-08: human-only operations confirmed in a macOS dialog from a Finder Quick Action. After the trial on the reference Mac (18/12/2026): a review saved in a copy was not read and the untouched review file was applied; controlled by FR-40 (only `review.xlsx` read, a newer copy stops the run) and SR-05 (copies deleted by purge); R-08 and its ratings unchanged |
| 0.11 | 18 December 2026 | Reviewed for FR-41 (anomaly #57): the part left out of the detection on a file name matches only a date and a run number at the end of the stem, so it cannot hold an original value; the denylist search (R-06) still covers the whole name. No new risk, no rating changed |
| 0.12 | 28 December 2026 | R-03: residual risk of the common words set aside (FR-74). R-06: reviewed for FR-41 and FR-45, the values of the run are searched for in the readable text, read by the format readers and separately from them for Word; the raw XML search stays for denylist terms. `check --run` no longer searches the technical XML for the values of the run. No rating changed |
| 0.13 | 28 December 2026 | R-25 added after the trial on the reference Mac: `PYTHONPATH` made the installed command load an older copy of Secretum; controlled by SR-16. R-03: closed list of Word style names (FR-74) and residual risk of country names (FR-77), no rating changed |
| 0.14 | 29 December 2026 | R-02 and R-17 completed and `studies.py` added to section 4.1 (FR-79, FR-80); R-36: residual risk of `Secretum.app` not signed by Apple during the beta (TR-02, decision of 28/12/2026). R-13 and R-18 reviewed for SR-09: the build tool, downloaded until now without a hash check, is locked. R-03 and R-23 completed after the trial of an English protocol (30/12/2026): FR-04, FR-40, FR-82, FR-83 and TR-17. Residual risks of R-03: a document in a third language, an English postal address, and a French town without a hospital or absent from the list depend on the model and on the review; a study wrongly set as having no site in France loses the list, which the run report shows. Studies in the window of `Secretum.app` (FR-84 to FR-86): R-12, new channel of original values between the command and the window; R-17; `window.py` and `propose/document.py` added to section 4.1. Residual risk of R-01: a term that the documents name without a label, a known form or a sign is not proposed, and the person must add it. A program that runs in the user's session can ask `secretum window` for the terms of a study, as it can already read `denylist.txt` and the documents (SR-01, SR-02); it cannot write in the lists without the authentication. Review in the window (FR-87, FR-88): R-12, the text of the document goes through the same pipe; R-17; R-23. Such a program can also write decisions in `review.xlsx`, as it already can in the file: they are applied only after the authentication, whose request gives their numbers. No rating changed. R-36 and R-37: release of a beta (31/12/2026) |
| 0.15 | 31 December 2026 | R-02: national telephone numbers and postcodes of other countries now detected (FR-89), residual risk rewritten; the risk accepted during the beta (DEV-2026-008) stays that of the 0.1 beta. No rating changed. The controls FR-13 and SR-12 concern `propose`, postponed to v1.1. Section 4.1: `detect/foreign_formats.py` added; R-02 and R-03: streets and towns of other countries (FR-89 c, d), dates joined to another date or number (DEV-2026-010); R-25: application replaced without the update (DEV-2026-011) |
| 0.16 | 1 January 2027 | R-37: the macOS run of the full suite is made on the reference workstation, the CI job is an addition (decision of Fabien Leclercq, 31 December 2026, DEV-2026-004). Residual risk: one Mac and one version of macOS, macOS 27 (TR-01, decision of Fabien Leclercq, 1 January 2027). No rating changed; R-02: postcodes and years alone in a column, and what is still missed (DEV-2026-012, DEV-2026-013); R-36: `Secretum.app` signed and notarised, residual risk of the private key (TR-02, decision of 02/01/2027) |
