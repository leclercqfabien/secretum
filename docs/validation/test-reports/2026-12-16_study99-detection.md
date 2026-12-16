# Test report 2026-12-16: first STUDY-99 detection measurement

*First measurement of batch 1 (task 10), required before the VMP free-text thresholds are confirmed (VMP section 7.1). The detail below is the output of the measurement tool at the time of the corrections' design; the replay after the corrections is `2026-12-16_study99-detection-replay.md`. All values shown come from the fictitious STUDY-99 test set; no original value of a real study.*

| Item | Value |
| --- | --- |
| Date of execution | 16 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/lot1-t10-measurement` |
| Reason | First measurement, batch 1 |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `570abdbf090eae8a087679496e1ef7e592b51e8bf04cf46b9a8bc2cc10ab84c6`; presidio-analyzer 2.2.366; spaCy 3.8.21; fr-core-news-md 3.8.0 |

## Method

Light mode of v1.0, before any human review: denylist, patterns and Presidio with the French spaCy model. Each v1.0 source file of STUDY-99 is neutralised with the study lists and the participant pattern `202-NN-NNN`, then read back with the format readers (file name included) and compared with `tests/fixtures/study99/expected/`. An expected occurrence is missed when its value is still in the output; matching folds case, accents, spacing and dashes and needs word boundaries. The matching code is written in the test support, independently of `secretum.detect`.

Groups: **denylist** = entities whose method is `denylist`; **identifiers** = participant number, e-mail, telephone, NIR, other identifiers, postcode, initials (FR-01 a, FR-02, FR-67 to FR-69); **names-dates** = person names, dates, places and addresses detected by NER or patterns. The VMP criterion is worded "names and dates in free text". Documents (Word, Excel, text, Markdown) and structured listings (CSV cells) are reported separately. All files together give 86.7 % (422 / 487).

## Results

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in structured listings (CSV cells), before human review | ≥ 90 % | 81.1 % (274 / 338) | **No** (DEV-2026-001) |
| Denylist code kept for every denylist entity (FR-17) | 100 % | 5 entities with another code | **No** (DEV-2026-002) |

Detail as produced by `uv run python -m tests.support.measure`:

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 274 | 64 | 81.1 % | 90 % | **fail** |

##### Per category

| Group | Category | Expected | Missed | Rate |
| --- | --- | --- | --- | --- |
| denylist | INVESTIGATOR | 59 | 0 | 100.0 % |
| denylist | PRODUCT | 21 | 0 | 100.0 % |
| denylist | SITE | 48 | 0 | 100.0 % |
| denylist | SPONSOR | 39 | 0 | 100.0 % |
| denylist | STUDY | 33 | 0 | 100.0 % |
| identifiers | EMAIL | 14 | 0 | 100.0 % |
| identifiers | ID | 4 | 0 | 100.0 % |
| identifiers | INITIALS | 5 | 0 | 100.0 % |
| identifiers | NIR | 1 | 0 | 100.0 % |
| identifiers | PATIENT | 84 | 0 | 100.0 % |
| identifiers | PHONE | 25 | 0 | 100.0 % |
| identifiers | POSTCODE | 8 | 0 | 100.0 % |
| names-dates | ADDRESS | 5 | 0 | 100.0 % |
| names-dates | DATE | 71 | 0 | 100.0 % |
| names-dates | LOCATION | 33 | 1 | 97.0 % |
| names-dates | PERSON | 40 | 0 | 100.0 % |
| names-dates-listings | DATE | 174 | 0 | 100.0 % |
| names-dates-listings | LOCATION | 10 | 0 | 100.0 % |
| names-dates-listings | PERSON | 154 | 64 | 58.4 % |

##### Per file

| File | Expected | Missed | Rate |
| --- | --- | --- | --- |
| VLM-2817-202_monitoring-visit-report_site03.docx | 56 | 0 | 100.0 % |
| ae-narrative.md | 28 | 1 | 96.4 % |
| ae-narrative.txt | 21 | 0 | 100.0 % |
| interim-monitoring-report.docx | 51 | 0 | 100.0 % |
| investigator-agreement.docx | 38 | 0 | 100.0 % |
| patient-information-sheet.docx | 36 | 0 | 100.0 % |
| protocol-synopsis.docx | 66 | 0 | 100.0 % |
| site-list.xlsx | 59 | 0 | 100.0 % |
| subject-listing-cp1252.csv | 220 | 32 | 85.5 % |
| subject-listing-utf8.csv | 220 | 32 | 85.5 % |
| word-fragmentation-traps.docx | 33 | 0 | 100.0 % |

#### Missed occurrences

| File | Category | Value | Left / expected |
| --- | --- | --- | --- |
| ae-narrative.md | LOCATION | Toulouse | 1 / 3 |
| subject-listing-cp1252.csv | PERSON | ACHARD-LENOIR | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | BRÉVANNES | 3 / 3 |
| subject-listing-cp1252.csv | PERSON | CASTAGNÈDE | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | DARTOIS | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | FERRANDOU | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | HÉLARY | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | LAGARDÈRE-PONS | 3 / 3 |
| subject-listing-cp1252.csv | PERSON | Michel | 5 / 5 |
| subject-listing-cp1252.csv | PERSON | POTHIER | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | QUÉMÉNER | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | RAVENEL | 3 / 3 |
| subject-listing-cp1252.csv | PERSON | TESSANDIER | 2 / 2 |
| subject-listing-cp1252.csv | PERSON | VALLÉRIAN | 2 / 2 |
| subject-listing-utf8.csv | PERSON | ACHARD-LENOIR | 2 / 2 |
| subject-listing-utf8.csv | PERSON | BRÉVANNES | 3 / 3 |
| subject-listing-utf8.csv | PERSON | CASTAGNÈDE | 2 / 2 |
| subject-listing-utf8.csv | PERSON | DARTOIS | 2 / 2 |
| subject-listing-utf8.csv | PERSON | FERRANDOU | 2 / 2 |
| subject-listing-utf8.csv | PERSON | HÉLARY | 2 / 2 |
| subject-listing-utf8.csv | PERSON | LAGARDÈRE-PONS | 3 / 3 |
| subject-listing-utf8.csv | PERSON | Michel | 5 / 5 |
| subject-listing-utf8.csv | PERSON | POTHIER | 2 / 2 |
| subject-listing-utf8.csv | PERSON | QUÉMÉNER | 2 / 2 |
| subject-listing-utf8.csv | PERSON | RAVENEL | 3 / 3 |
| subject-listing-utf8.csv | PERSON | TESSANDIER | 2 / 2 |
| subject-listing-utf8.csv | PERSON | VALLÉRIAN | 2 / 2 |

#### Values to keep

Kept: 56 of 57 (98.2 %).

| File | Value | Lost |
| --- | --- | --- |
| word-fragmentation-traps.docx | Sainte-Marie | 1 |

#### Denylist codes

Denylist entities whose expected code (FR-17) is absent from the output: 5.

| File | Value | Expected code |
| --- | --- | --- |
| interim-monitoring-report.docx | Sofiane Belkadi | `{INVESTIGATOR_04}` |
| interim-monitoring-report.docx | Mathieu Grandval | `{INVESTIGATOR_10}` |
| investigator-agreement.docx | Inès Fourcadel | `{INVESTIGATOR_07}` |
| patient-information-sheet.docx | Hugo Lemarchal | `{INVESTIGATOR_02}` |
| protocol-synopsis.docx | Sofiane Belkadi | `{INVESTIGATOR_04}` |

#### False alarms

Detections that match no expected value and no denylist form: 22.

| File | Category | Method | Text | Count |
| --- | --- | --- | --- | --- |
| investigator-agreement.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| investigator-agreement.docx | LOCATION | presidio:LOCATION | Montant | 1 |
| investigator-agreement.docx | LOCATION | presidio:LOCATION | Signatures | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Président | 1 |
| patient-information-sheet.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| patient-information-sheet.docx | LOCATION | presidio:LOCATION | Téléphone | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Monsieur | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Île-de-France XII | 1 |
| protocol-synopsis.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Centres | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Critère | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | France | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | S12 | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | S24 | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Signatures | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Président | 1 |
| site-list.xlsx | LOCATION | presidio:LOCATION | Centres | 1 |
| site-list.xlsx | PERSON | presidio:PERSON | Audit | 1 |
| subject-listing-cp1252.csv | PERSON | presidio:PERSON | SITEID | 1 |
| subject-listing-utf8.csv | PERSON | presidio:PERSON | SITEID | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | Champ | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | chapelle Sainte-Marie | 1 |

#### Environment

- Python: 3.13.18
- secretum: 0.0.1
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- Duration: 8.0 s

## Analysis

1. **Names in capitals in the CSV listings** (64 of the 65 misses). The `NOM` column holds surnames in capitals (`BRÉVANNES`, `RAVENEL`) and the `PRENOM` column first names alone (`Michel`). Each cell is processed as free text (decision Q1) and spaCy, without context, does not see them as names. In the Word and Excel documents the same people are found. An experiment that passes capitalised words to Presidio in title case reaches 94.9 % on all files, but adds 7 false alarms and replaces `NYHA` (a value to keep) three times; it was not adopted.
2. **"Dr" before an investigator's full name** (5 entities). Presidio takes `Dr Sofiane Belkadi` as one person, longer than the denylist term `Sofiane Belkadi`; FR-70 gives the longest span, so the name is replaced by a `{PERSON_…}` code instead of `{INVESTIGATOR_04}`. Nothing confidential remains, but the same investigator has two codes in one file.
3. **Toulouse** in a Markdown table row of `ae-narrative.md` is missed once.
4. **Initials in Word tables** were missed before this task: the Word reader did not give table cells a column header. Fixed in this task (FR-69); all 141 identifiers are now found.
5. **False alarms** (22): section titles and words with a capital (`Président`, `Monsieur`, `Centres`, `Signatures`, `Critère`), visit codes (`S12`, `S24`), the CSV header `SITEID`. The sponsor's street address `18 rue des Ateliers` is detected but is absent from the ground truth; whether it should be expected is a question for the test set owner.
6. **Values to keep**: 56 of 57 kept; `Sainte-Marie` is replaced once, inside `chapelle Sainte-Marie` taken as a place.

## Coverage and mutation testing

Not part of this measurement.

## Deviations

DEV-2026-001, DEV-2026-002.

## Conclusion

| Decision | Name | Date |
| --- | --- | --- |
| Threshold of 90 % kept; correct the detection of names in listings (FR-71 added) | Fabien Leclercq | 16 December 2026 |
| FR-70: with a courtesy title, the denylist (investigator) code wins, because it is reversible | Fabien Leclercq | 16 December 2026 |
