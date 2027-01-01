# Review record: STUDY-99 ground truth

The STUDY-99 generator and its ground truth were written with the AI development tool. The ground truth is the test oracle of Secretum: a person shall review it before it is used for qualification, and after every change (VMP section 3.3).

*Only the reviewer fills in this record. The AI development tool never edits the review table below.*

## What to check

For each file of `tests/fixtures/study99/source/` (outside `restore/`), against `tests/fixtures/study99/expected/<file>.json`:

1. Every element that a reader would consider sponsor-confidential (C2) or personal (C3) is listed, with the right category.
2. No listed element is a medical term, a public substance name or a scale name that the allowlist should protect.
3. The traps of TR-10 are present: names that are also common words, doctors' names inside scale or sign names, dates in words, numbers in headers, comments and tracked changes, metadata, Word runs that split a name or a study code.
4. The codes expected for denylist terms match `tests/fixtures/study99/lists/denylist.txt`.
5. Open the Word and Excel files in Word, Excel or Numbers: hidden parts (comments, tracked changes, properties, hidden sheets) hold what the ground truth says.

For the restore case, the folder `tests/fixtures/study99/source/restore/` (`mapping.json`, `neutralised.md`, `returned.md`), against `tests/fixtures/study99/expected/restore-returned.json` (oracle of the exact-restore criterion, risks R-09, R-10):

6. `expected_restored_text` is `returned.md` with each code of `mapping.json` replaced by its value, and nothing else changed.
7. The `restored` counts give, for each code, the number of times it appears intact in `returned.md`.
8. The `anomalies` list every altered code (with its likely code), every unknown code, and every code of `neutralised.md` missing from `returned.md` (FR-23, FR-27), and nothing else.

*Note on paths: since 28 December 2026, the ORTOLAN study is in `tests/fixtures/ortolan/`. The rows below name its former folder, `cip/`; its files were moved without change.*

## Review

| Ground truth version (git commit of `expected/`) | Files reviewed | Findings | Decision | Reviewer | Date |
| --- | --- | --- | --- | --- | --- |
| cf1155a | STUDY-99: all 11 files of `expected/` against `source/`, and `restore-returned.json`; OSA: `osa/expected/protocol-osa.docx.json` | Nothing missing. Two OSA errors found by the author's cross-check and corrected by #33 before this review (text box counted twice, two tracked-change authors) | Approved | Fabien Leclercq | 2026-12-16 |
| 23ba132 | STUDY-99: `expected/protocol-synopsis.docx.json` (new values to keep: `I`, `Critère`, `Critères`, `Centres`, `S12`, `S24`, `Signatures`, `Président`), `expected/ae-narrative.md.json` (`Dr`), `expected/word-fragmentation-traps.docx.json` (note on `Sainte-Marie`, anomaly #38); OSA: `osa/expected/protocol-osa.docx.json` (note on `Marge d'erreur`). Source `protocol-synopsis.docx` opened in Word | No finding. The added values are false positives to keep, not data to replace | Approved | Fabien Leclercq | 2026-12-18 |
| c5c2322 | ORTOLAN: `cip/expected/protocol-cip.docx.json` against `cip/source/protocol-cip.docx` | ok pour la vérité terrain | Approved  | Fabien Leclercq | 2026-12-18 |
| c9b957b | STUDY-99: `expected/investigator-agreement.docx.json` (RPPS), `expected/patient-information-sheet.docx.json` (NIR); ORTOLAN: `cip/expected/protocol-cip.docx.json` (SIREN, SIRET, RPPS) | Four identifiers found in public registers or not checkable, replaced; no other change | Approved | Fabien Leclercq | 2026-12-18 |
| b548b34 | CALANQUE: `calanque/expected/protocol-synopsis-en.docx.json` against `calanque/source/protocol-synopsis-en.docx` | Nothing missing | Approved | Fabien Leclercq | 2026-12-30 |
| 91c80e1 | MARJOLAINE: `marjolaine/expected/protocol-ich-m11.docx.json` against `marjolaine/source/protocol-ich-m11.docx` | Country names added to the values to keep, at my request; nothing else missing | Approved | Fabien Leclercq | 2026-12-30 |
| 9f839d2 | Companion documents, all 29 files of `companion/expected/`: STUDY-99 (6), ORTOLAN (8), CALANQUE (7), MARJOLAINE (8). Read on the review page, which shows the full text of each document with the values to replace highlighted | No finding | Approved | Fabien Leclercq | 2027-01-01 |
