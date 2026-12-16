# Test report 2026-12-16: STUDY-99 detection replay after corrections

*Replay of the STUDY-99 test set (TR-11) after the corrections decided on the first measurement (`2026-12-16_study99-detection.md`). STUDY-99 values only.*

| Item | Value |
| --- | --- |
| Date of execution | 16 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/lot1-t10-measurement` |
| Reason | Corrections FR-70 (courtesy titles) and FR-71 (name columns) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `570abdbf090eae8a087679496e1ef7e592b51e8bf04cf46b9a8bc2cc10ab84c6`; presidio-analyzer 2.2.366; spaCy 3.8.21; fr-core-news-md 3.8.0 |

## Results

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |
| Denylist code kept for every denylist entity (FR-17) | 100 % | 100 % | Yes |

Detail as produced by `uv run python -m tests.support.measure`:

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 338 | 0 | 100.0 % | 90 % | pass |

#### Per category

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
| names-dates-listings | PERSON | 154 | 0 | 100.0 % |

#### Per file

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
| subject-listing-cp1252.csv | 220 | 0 | 100.0 % |
| subject-listing-utf8.csv | 220 | 0 | 100.0 % |
| word-fragmentation-traps.docx | 33 | 0 | 100.0 % |

#### Missed occurrences

| File | Category | Value | Left / expected |
| --- | --- | --- | --- |
| ae-narrative.md | LOCATION | Toulouse | 1 / 3 |

#### Values to keep

Kept: 56 of 57 (98.2 %).

| File | Value | Lost |
| --- | --- | --- |
| word-fragmentation-traps.docx | Sainte-Marie | 1 |

#### Denylist codes

Denylist entities whose expected code (FR-17) is absent from the output: 0.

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
- Duration: 8.1 s

## Remaining observations

- `Toulouse` in a Markdown table row of `ae-narrative.md` is missed once.
- 22 false alarms, unchanged (see the first report); `Sainte-Marie` replaced once inside `chapelle Sainte-Marie`. They are for the review file (batch 2) and the allowlist.

## Deviations

DEV-2026-001 and DEV-2026-002 closed by this replay.

## Conclusion

| Decision | Name | Date |
| --- | --- | --- |
| Accepted: all v1.0 detection criteria met (denylist 100.0 %, identifiers 100.0 %, documents 99.3 %, listings 100.0 %); DEV-2026-001 and DEV-2026-002 closed; 90 % threshold confirmed (VMP section 7.1) | Fabien Leclercq | 16 December 2026 |
