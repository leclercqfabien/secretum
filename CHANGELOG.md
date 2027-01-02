# Changelog

All notable changes to Secretum are listed here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow semantic versioning as described in `docs/validation/change-control.md`, section 5.

Each pull request that changes behaviour, a component or the validation package adds a line under **Unreleased**, with the requirements it covers. At a release, the lines under Unreleased move to a new section for the version, dated (ISO 8601), and an empty Unreleased heading stays at the top.

Only a version with a signed tag and an approved validation summary report is a validated version.

## [Unreleased]

### Added

- User guide pages "Review the lists when a source document changes" (FR-15) and "Known limitations" (FR-64).

### Changed

- Versions of macOS: v1.0 is to be qualified on macOS 27; macOS 26 was tested during the beta; macOS 15 is not supported (TR-01, SRS 0.11, decision of Fabien Leclercq, 01/01/2027). The installer and the application refuse to run before macOS 26.

### Fixed

- In tables (CSV, Excel, Word), a postcode alone in a column "Code postal" or "Postcode", and a year alone in a column such as "Year of birth", stayed in clear text. The header of the column is now read, as for names and initials (FR-01, FR-02, FR-89).
- A year of birth alone in a sentence ("née en 1950", "born in Lyon in 1950") stayed in clear text. Any other year alone still does, by decision (FR-02, DEV-2026-012).
- In Word and Excel tables, initials, names, postcodes and years below a header merged over several columns stayed in clear text, in one column or in all, and the check did not see it. So did the first column of a Word list of two columns without a marked header row, except when it holds names beside another header (FR-69, FR-71, DEV-2026-013).
- **Done** shows the file produced in the Finder again, after a review or a restore in the window (FR-87, FR-90; request of Fabien Leclercq after the trial of 0.1.0b4).
- `Secretum.app` moved or replaced while it was open asks to be opened again, instead of blaming the Internet connection. Opened outside the Applications folder, it first asks to be dragged there, and the guide says the same (TR-02; trial of 0.1.0b4).

### Validation

- Drafts of the installation and operation protocols, `IQ-001.md` and `OQ-001.md`, and model of the validation summary report.
- The full suite on macOS is run on the reference Mac on the commit that is then built and qualified; the CI job on macOS becomes an addition (change control 0.10, VMP 0.12, risk assessment 0.16, R-37, DEV-2026-004). The files are built before IQ and OQ, and the commit tagged differs from the commit tested only by documents.
- Inspections of FR-15, FR-64, FR-66 and TR-04, and list of what remains before v1.0: `2026-12-31_v1.0-readiness.md`.
- DEV-2026-003, 005, 006, 007, 009, 010 and 011 closed by Fabien Leclercq. DEV-2026-004 stays open until the run on the release candidate.
- Test set: 29 companion documents for the four fictitious studies (synopsis, list of investigators, monitoring visit report, newsletter, progress report, participant information with its data protection section, support of a site initiation visit, and others), with their ground truth, reviewed by Fabien Leclercq on 1 January 2027 (TR-10). A later change to it needs the same review.
- DEV-2026-012 opened: postcodes and years of birth alone in a column are left in clear text (FR-01, FR-02).

## [0.1.0b4] - 2026-12-31

Second version for beta testers, corrected after the trial of 0.1.0b3. Not a validated version: use fictitious documents only.

### Added

- National telephone numbers and postcodes of other countries (United Kingdom, Germany, Belgium, Denmark, Netherlands…) are detected. A number that may also be a year, a quantity or a code needs a decision (FR-89, FR-40, R-02).
- Streets and towns of other countries are proposed, always with a decision ("17 Fennel Street, Leeds"; FR-89, FR-40, R-03).
- In the review in the window, the values are grouped by family, to spot false positives (FR-87).
- The home screen of `Secretum.app` links to the presentation of the author and of IRCAP, opened in the browser on a click only (FR-92, SR-08).
- `docs/validation/window-interface.md`: the exchanges between `Secretum.app` and `secretum window` (SRS 6.5).
- Planned for v1.1: a sample of a table, for an online AI to write a program that runs locally (FR-91); the types of files accepted, shown in the window (FR-93); the deletion of a study in the window (FR-94); dates neutralised according to the kind of document (FR-95), and as an option all the dates of a document shifted (FR-96).

### Changed

- Tables are neutralised and checked about twice as fast, with the same results; the target is now 5,000 rows of 200 columns in less than 10 minutes (TR-03); 68 seconds on the reference Mac.
- Terms proposed by a local model (`propose`, Ollama) and the AnythingLLM agent skills are postponed to v1.1 (FR-12, FR-13, FR-44, FR-64, TR-09, SR-12).

### Fixed

- When `Secretum.app` is replaced by a newer one, the window opens on the update and gives no access to the studies before it is done. In 0.1.0b3, the new window worked with the old detection, without a word (TR-02, R-25, DEV-2026-011).
- Complete dates joined to another date or to a number, "12/01/2027-15/01/2027", "12/01-15/01/2027", "202-01-001-12/01/2027", were left in clear text, also in 0.1.0b3 (FR-02, DEV-2026-010). A range of two months, "01/2027-12/2027", stays in clear text.
- A listed hospital stays whole when the language model joins its town to the words that follow, "CHU de Rennes Montclair" (FR-83, anomaly #11).
- The Finder window that shows the file produced is brought to the front, also after Touch ID (FR-87, FR-90; trial of 0.1.0b3).
- In the review in the window, the key N neutralises again a value that was kept in clear text; only the button did (FR-87; trial of 0.1.0b4). A key held down decides once.
- A review that would be refused because the lists, the settings or Secretum changed is marked as out of date on the home screen, with "Neutralise again" instead of "Resume"; the review screen says that no file is made before it is applied (FR-87, FR-49; trial of 0.1.0b3).
- User guide: macOS asks once for an administrator of the Mac to open the unsigned beta (TR-02).

### Validation

- Release of a beta by the lighter procedure (change control, section 6.1): release report `2026-12-31_beta-0.1.0b4.md`.
- SRS 0.10, risk assessment 0.15, VMP 0.11, change control 0.9. The merge commit message is prepared in full, the `Reviewed:` line included, to be confirmed or corrected before the merge (DEV-2026-009). Report of the trials of the restore and check screens.
- Independent acceptance tests for v1.0: detection rules (FR-74, FR-77, FR-82, FR-83), study settings and folders (FR-78, FR-80), layout at a terminal (FR-76), creation of a study at the terminal (FR-79), source headers (TR-07), and every action of `secretum window` from its specification (FR-14, FR-75, FR-84 to FR-88, FR-90), postcodes and telephone numbers of other countries (FR-89), anomaly #11. The emulated LocalAuthentication answers a cancel with LAErrorUserCancel, as macOS does.

## [0.1.0b3] - 2026-12-31

First version given to beta testers, with `Secretum.app`. Not a validated version: use fictitious documents only.

### Validation

- Release of a beta: a lighter procedure, chosen by Fabien Leclercq on 31/12/2026 (change control 0.8, section 6.1; VMP 0.10).
- Release report `2026-12-31_beta-0.1.0b3.md`; the unit and integration tests were run on the reference Mac.

### Added

- `new-study`, also offered as "New study…" at the end of the list of studies of Neutralise: a person creates a study by answering questions, confirmed with Touch ID (FR-79, SR-06, SR-07, SRS 0.9, risk assessment 0.14).
- User guide page "Create a study".
- **Studies in the window of `Secretum.app`.** "My studies" lists the studies and their families still empty. A new study starts from one or several documents, or from its name only: Secretum proposes the terms of the denylist by family, with their other spellings and their context, and the person ticks, corrects, groups or completes them, then confirms with Touch ID. A study can be completed at any time; its codes never change. "New study…" in the Finder opens this window (FR-84, FR-85, FR-86, TR-02, SR-04, SR-06, SR-07). The CI opens the window in each state of a Mac.
- **Documents neutralised in the window of `Secretum.app`.** Drop a document or use Neutralise in the Finder, choose its study, then review: the text with the values marked beside the list of decisions, "Neutralise" and "Keep in clear" for one or several values, a missing term added by selecting it in the text, a view of the neutralised text. A review can be left and resumed; the decisions stay in `review.xlsx`. They are applied with Touch ID, then the file is checked and exported as before (FR-87, FR-40, SR-06, SR-07, R-12, R-23).
- **Documents restored and checked in the window of `Secretum.app`.** The home screen takes a document to restore, with Touch ID, or to check; the Quick Actions of the Finder stay (FR-90, FR-23, FR-45, SR-06).
- After a document is exported from the window, the Finder opens with the file selected (FR-87).
- The family of a value found by Secretum can be changed during the review; its code and its proposal for the denylist follow (FR-87, FR-88).
- After a document, Secretum proposes to add the values decided in the review to the denylist and to the allowlist of the study, and recalls the families still empty; `not_applicable` in `study.toml` says that a study has none. A short form that two people, sites or companies could bear ("Dr Petitjean") has its own line, not ticked, so that they never share a code (FR-14, FR-75, FR-88, R-09).
- User guide page "Neutralise a document".
- `Secretum.app`: installs, updates and uninstalls Secretum without the Terminal and without uv on the Mac. Not signed by Apple during the beta: the installation guide explains how to allow it (TR-02, SRS 0.9, R-36, risk assessment 0.14, change control 0.8).
- An English document is read with an English model (`en_core_web_md`, installed by the installer next to the French one). The main language of the document chooses the model, and the report gives it (FR-04, FR-42, SRS 0.9).
- French towns that have a hospital and names of French hospitals are looked for with a closed list taken from the national register (FINESS), kept in Secretum. It is an option of each study, `sites_in_france` in `study.toml`, on unless the study says no (FR-82).
- Establishments that are on no list ("Institut pelvien de …"), and the sponsor, CRO, laboratories, sites and persons that stand beside a label of the document, in French and in English, are proposed in the review, each with a decision to make (FR-83). The words beside a listed hospital are proposed apart, and a person named after a site never enters its code.
- Codes `CRO` and `VENDOR` for the service providers of the study (FR-21, SRS Appendix A).
- Validation: CALANQUE, the fictitious synopsis of a trial in English, and the measurement of the detection on a new study with empty lists (TR-17, VMP 0.10).
- Test set: MARJOLAINE, a complete fictitious protocol in English laid out under the headings of ICH M11, with its lists and ground truth (TR-10), written apart from the rules and measured once they were frozen (TR-17, DEV-2026-008).
- Validation: DEV-2026-008 closed, its residual risk being accepted during the beta by Fabien Leclercq (31/12/2026); the detection of the telephone numbers and postcodes of other countries is planned for v1.0 (FR-89, R-02).

### Changed

- Where `Secretum.app` is installed, Neutralise in the Finder opens the document in its window instead of dialogs (FR-79, FR-81, FR-87).
- **Review: a name or place found by the language model alone, or an ambiguous French town, needs a decision.** Its Decision cell is yellow; nothing is exported while one is empty. Before, a line without a decision was accepted. The other proposals are still accepted without a decision (FR-40, SRS Q4 revised, R-23, risk assessment 0.14).
- The review file is sorted by category (FR-40).
- `Secretum.app` shows the step of the installation and the size downloaded: the bar moved back and forth and looked stuck. The bar now fills during a first installation. It shows its version and commit, and asks to be moved into the Applications folder; the guide and the failure message mention firewalls (TR-02, trial of 30/12/2026).
- Allowlists no longer have the status of confidential documents (SR-02); their protection is unchanged.
- The Declaration of Helsinki and the word "SIRET" stay in clear text in every study; SIRET numbers are still replaced (FR-05).
- Country names stay in clear text also at the end of a longer place: only "Lyon" is replaced in "Lyon, France" (FR-77).
- The last run number is kept in one hidden file, `.last-run`, instead of the folder `run-numbers/`, which is taken over at the first run, then removed (FR-22).
- Content of the releases: the review and the studies in the window of `Secretum.app`, and the additions to the lists proposed from the review (FR-14, FR-75), are brought forward to the beta (SRS section 1.3).
- Job titles ("Urologist") and the titles of annexes and numbered headings ("Annex B. Example") are no longer proposed as names; "Change" is no longer taken for the town of Changé (FR-74, FR-82).
- English headings and part labels ("Annex B") are no longer proposed as names or places (FR-74).
- Reasons why a study cannot be used are given: folders left out of the list, refused name, refused `study.toml`; Neutralise warns when participant numbers are not detected (FR-80, FR-67).
- A study folder created in the Finder is restricted to mode 0700 instead of being refused (SR-02).

### Fixed

- Installer: the tool that builds the `secretum` package (hatchling) was downloaded without a version or a hash check. It is now locked in `uv.lock`, and the build runs without network access (SR-09).
- Installer: a configuration file that cannot be used no longer prevents the choice of new folders given all together, and is no longer kept in silence when no question can be asked (TR-02).
- Quick Actions: a cancel shows no message, and a failure shows one short alert; macOS no longer adds a window with the notice of use and the whole error output (FR-81). Install again to update the Quick Actions.

## [0.1.0b2] - 2026-12-28

Corrections after the installation trial on the reference Mac. Not a validated version.

### Added

- In a terminal, messages are laid out in blocks (notice of use, confirmation, check, result, error), wrapped at its width, and the result of a command is shown also when it succeeds; plain text everywhere else (FR-76, SRS 0.8).
- Installer: messages in French on a French system (FR-76), steps numbered, a closing block "Installation complete", notice of use shown once, incomplete copy of Secretum refused, and installed code compared with the copy; a refused installation or update leaves no command (TR-02).

### Fixed

- The installed command and the installer ignore `PYTHONPATH` and the other `PYTHON*` variables: they could load another copy of Secretum than the installed one (SR-16, R-25, risk assessment 0.13).

### Changed

- Unsupported files are refused before any question or Touch ID, under the title "unsupported file format"; the message says how to export a Pages or Numbers document, and the log gives the reason and the run (FR-61, FR-43).
- A restore that finds missing, altered or unknown codes is announced as a restored file with codes to look at, no longer as a failed check, and the Finder shows the file; the exit status is still 1 (FR-23).
- A code absent from the returned file that stood only in the document properties is given as information, not as an anomaly, since Pages removes them; `state.json` records these codes. Runs of earlier versions keep the anomaly (FR-23, FR-27, decision of 28/12/2026).
- Quick Actions: the Finder shows the file just written in every case (the report when the check failed), before any alert, and the message gives the next step (SRS section 6.2).
- Replay report `2026-12-28_beta-0.1.0b2-replay.md`.
- Country names, in French and in English, are no longer proposed as places, unless they may be the name of a person, for example beside a word with a capital letter or after "Prénom :" (FR-77, decision of 28/12/2026).
- `Confidentiel` is presented as the folder of restored files, created at the first restore; source documents may be in any folder, with a warning when iCloud Drive synchronises it (FR-78, SR-13, TR-08). The key `sources` and the option `--sources` keep their names.
- Names of Word styles are recognised by a closed list, no longer only by the mark in the file (FR-74).
- User guide: `check --run` and allowlisted occurrences (FR-45).

## [0.1.0b1] - 2026-12-28

First beta, called "0.1 beta". Not a validated version.

### Added

- Installer: asks for the working folder (default `~/IA`), or takes `--data-root`, `--sources` and `--outputs` without asking; same checks as the commands, existing configuration kept unless the user says otherwise (TR-02, TR-08, SR-03).

### Changed

- Test set: one folder per fictitious study; ORTOLAN moves from `tests/fixtures/study99/cip/` to `tests/fixtures/ortolan/`, its document, lists and ground truth unchanged (TR-10).
- Versions: the current version is 0.1 beta; the releases to come stay in 1.x (former v2.0, v2.1, v3.0, v4.0 and v5.0 become v1.3, v1.4, v1.5, v1.6 and v1.7; SRS 0.7, section 1.3; change control 0.7; VMP 0.9). The entries below keep the former numbers.
- `check --run` and the check before the export search for the values of the run by the same rule, in the readable text, and for the terms added in the review like denylist terms, so that they agree on these values; new detections can still fail the check before the export, and are for information in `check --run`; values replaced only where they were detected are counted without failing (FR-41, FR-45, anomaly #66). Risk assessment 0.12.
- Common words ("Centres", "Signatures"), visit numbers, courtesy titles alone and the names of Word's own styles are no longer proposed as names or places (FR-74, anomalies #46 and #59, DEV-2026-006). Replay report `2026-12-28_beta-0.1-replay.md`.

### Changed

- Test set: the ORTOLAN sponsor SIREN and the two test RPPS numbers, found in the public registers, are replaced by numbers absent from them, and the test NIR uses a commune code that does not exist; ground truth updated (TR-10, FR-68, DEV-2026-007).
- After the review, a new detection next to codes no longer stops the export; it is counted in the report (FR-41, anomaly #45, decision of 17/12/2026).

### Added

- Foundation: `secretum` command line, notice of use (FR-63), run-time network block (SR-08), FileVault and folder checks (SR-02, SR-03), configuration (TR-08), continuous integration (TR-07).
- Denylists and allowlists: format, validation, tolerant matching, versions and history (FR-03, FR-05, FR-06, FR-10, FR-11, FR-16, FR-17).
- Validation package: SRS, traceability matrix, component list, Validation Master Plan, risk assessment (high-priority modules include `runner.py`), change control and release procedure, templates for deviations, test protocols, test reports and reviews.
- Codes, mapping tables and runs: code syntax and allocation, run IDs and folders, transformed file names, refusal of sources that hold code-like strings (FR-20 to FR-22, FR-25, FR-49, FR-62, SR-01).
- Restore: codes back to their values, report of unknown, altered and missing codes, restored file outside the outputs folder (FR-23, FR-26, FR-27, SR-13).
- Restore of Word and Excel files, part by part, with the formatting kept; packages that cannot be read refused (FR-26).
- Detection, offline: denylist, patterns, Presidio with the French spaCy model, structured identifiers, initials and name columns, overlapping detections (FR-01 to FR-04, FR-07, FR-08, FR-67 to FR-71).
- Formats: text, Markdown, CSV, Word and Excel, read and written with their layout (FR-50 to FR-55, FR-61).
- Independent check, `neutralise` and `check` commands, run report and log (FR-41 to FR-43, FR-45, FR-47).
- Test set: a second fictitious study written for the test set, a medical device clinical investigation plan under the section headings of ISO 14155 Annex A (`tests/fixtures/study99/cip/`), with its deterministic generator, lists, ground truth and consistency tests (TR-10, FR-02, FR-50, FR-51, FR-67 to FR-70).
- Quality harness: property-based tests (Hypothesis) and mutation testing (mutmut) on the high-priority modules, continuous integration with type checking, a coverage gate, dependency audit (pip-audit), and guards on module boundaries and dependency licences (TR-05, TR-07, SR-09).
- SRS 0.6: the independent denylist search of the check shares no code with detection (FR-41 b, Q11).
- Review file `review.xlsx`: layout, strict reading of decisions and added terms, written only in the run folder (FR-40, SR-05).
- Check: a courtesy title alone just before a code ("Pr {INVESTIGATOR_03}") no longer fails the check (FR-41).
- Two-step `neutralise` with the review file, human-only gate (interactive terminal, typed run ID, Touch ID or session password), check override with a recorded justification, exit status 7 (FR-40, FR-41, FR-46 to FR-48, SR-06, SR-07).
- `purge --run`: deletes the files of a run that hold original values, human-only (FR-24, SR-10).
- Human-only gate: no run ID typed any more, the operation and its effects are shown before Touch ID; the justification of an override is kept in `override.txt` in the run folder (deleted by purge), it is typed at the terminal, never on the command line (`--justification` is refused); the report and the log record its SHA-256 only; the override is refused if the run report is missing or damaged (FR-24, FR-43, FR-46, SR-04, SR-06).
- Human review record: the merge commit message, in a fixed form drafted by the author with the decision left open (change-control.md 0.4, section 3; VMP 0.5, section 9.2; DEV-2026-003).
- Continuous integration: the macOS job runs on release tags and on demand only, until a macOS runner is available to the repository (DEV-2026-004); VMP section 5 lists DEV-2026-004 as open.
- Continuous integration: `runner.py` joins the modules held at 100 % branch coverage; error paths of the run steps tested; an outputs path that is not a folder is reported as not writable (SR-11, VMP 7.2).
- Lists: a denylist code used on several lines is refused at validation. **Incompatible change:** denylists that accepted a code on several lines (variants written as separate lines, or the same line in the common and the study list) are now refused; write the variants on the line of the term; SRS 0.6.7 records the decisions of 16/12/2026 on bibliographic references (v1.1), other cloud services (v3.0), a packaged macOS application (v4.0) and a Windows port (v5.0) (FR-16, FR-73, TR-13, TR-14, SR-15).
- Human review record: the draft merge commit message reads `Human review: approved`; a refusal is a comment, not a merge (change-control.md 0.5, VMP 0.6).
- Version control: this changelog, a single version number set in `pyproject.toml` and checked by `tests/unit/test_version.py`, release rules (change-control.md, sections 5 and 6).
- `restore --run RUN_ID FILE`: human-only command that restores a returned text, Markdown or CSV file to the `restored` folder of the sources folder, with a restore report in the run folder (FR-23, FR-26, FR-27, SR-13).
- Installer `scripts/install.sh`: environment built from `uv.lock` with hashes verified, command in `~/.local/bin`, hidden `.pth` files made visible, secretum package rebuilt at each update, uninstall that keeps the data folder (TR-02, SR-09).
- Finder Quick Actions (Neutralise, Apply review, Check, Restore) written by the installer, and `--dialog`: human-only operations confirmed in a macOS dialog, then Touch ID (SR-06, section 6.2, decision of 17/12/2026). After the trial on the reference Mac (18/12/2026): Apply review reads only `review.xlsx` (`--review-file`) and refuses a newer copy, review file protected except the decisions with a "How to review" sheet, characters that cannot be seen written as `<U+XXXX>` so that a review saved in Numbers can be read, copies of the review deleted by purge, short notification and Finder window on `review.xlsx` after Neutralise, and on the exported file after Apply review; Check on an exported file checks its run (`check --run`); a restored file holds the run ID once in its name and is shown in the Finder (FR-24, FR-40, SR-05).
- `check --run RUN_ID`: the file of a run checked again; denylist terms and the run's mapping values fail the check, new detections are for information (FR-45). SRS TR-15: maintainability audit of the v1 code before v2.0. Risk R-24 and STUDY-99 replay report `2026-12-16_check-run-replay.md`.
- Independent acceptance tests (`tests/acceptance/`, VMP section 6.2, control 4): written from the SRS, the user guide and the STUDY-99 ground truth, through the command line only, on an emulated macOS host off macOS, in their own CI job; anomalies #37, #40, #41, #46 and Word/Excel restore (#39) pinned by strict xfail; traps of the ground truth checked after review (decision on #38); VMP 0.7: acceptance cases that need Touch ID listed for the OQ, acceptance run after each ground truth change.

### Changed

- Automatic, advisory Gemini review of each pull request, kept in one comment, with the SRS, `CLAUDE.md` and change control as context (change control 0.6, section 3; VMP 0.8, section 5).
- Acceptance tests: anomaly #57 (the date of the run ID in an exported file name is taken for a place on some days, so the check of that file fails) pinned by a strict xfail on a fixed date; the date-dependent case no longer turns the acceptance job red (deviation DEV-2026-005); both markers removed with the fix of #57 (#60).

### Removed

- Test set: the second fictitious study (OSA protocol) and its tests and detection report, before the repository is published; FR-35 reworded; two test telephone numbers moved to the fictitious range (DEV-2026-007).
- Acceptance tests: anomaly #57 (the date of the run ID in an exported file name is taken for a place on some days, so the check of that file fails) pinned by a strict xfail on a fixed date; the date-dependent case no longer turns the acceptance job red (deviation DEV-2026-005).
- STUDY-99 ground truth: false positives seen on the reference Mac in `protocol-synopsis.docx` (week numbers, phase numeral, common nouns, a title) and `ae-narrative.md` (the title `Dr` alone) added to its `must_keep` values; acceptance tests pin them (anomaly #59) and the Word style names proposed for review (anomaly #46). Ground truth review requested; replay report `2026-12-18_synopsis-ground-truth-replay.md`; deviation DEV-2026-006.

### Fixed

- Check: the run ID at the end of an exported file name is no longer read by the new detection, which took its date for a place on some days and failed the check of a file Secretum had exported (FR-41, anomaly #57). Risk assessment 0.11; replay report `2026-12-18_name-run-id-replay.md`.
- Automatic Gemini review: retries end before the job timeout, so a failure is reported in the comment; a manual run with an unknown pull request number stops with a clear error.
- Review decisions: a value accepted in the review file is replaced at every occurrence outside the allowlist, not only where it was detected, and the review file gives that number of occurrences; values of fewer than 4 letters or digits only where detected, counted in the run report (FR-40, anomaly #37). Risk assessment 0.8 (R-03); replay report `2026-12-17_accepted-everywhere-replay.md`.
- STUDY-99 ground truth: a trap that is in no allowlist (`Sainte-Marie`, `Marge d'erreur`) is kept after human review, the model may propose it (notes and README; anomaly #38, decision of 17/12/2026). Replay report `2026-12-17_ground-truth-traps-replay.md`. Needs a new ground truth review.
- A term in both a denylist and an allowlist is now reported as a warning, by list and line without the term, on the terminal (`neutralise`, `check --study`, `check --run`) and in the run report (FR-05, FR-16, anomaly #42).
- Allowlist: a name found by Presidio that overlaps an allowlisted term is cut, so that the allowlisted term stays in clear text and the rest of the name is still replaced (FR-05, anomaly #20).
- Normalisation of list terms is idempotent: a character that folds to a space (U+00B8) joins the run of spaces, compatibility forms are folded before the case, and apostrophes and hyphens produced by the decomposition (U+0149, U+207B, U+2033) are mapped too (FR-06, anomaly #8).

## [0.0.1] - 2026-12-16

### Added

- Initial repository: licence (EUPL-1.2), README, project layout, draft SRS and the fictitious STUDY-99 test set. Not released.
