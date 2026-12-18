# Test report 2026-12-18: STUDY-99 replay after the ground truth change of the protocol synopsis and the Markdown narrative

*Replay of the STUDY-99 test set (TR-11) after a change of the ground truth (change-control.md section 2, major). STUDY-99 values only (fictitious).*

| Item | Value |
| --- | --- |
| Date of execution | 18 December 2026 |
| Executed by | Claude (acceptance test session), automated |
| Protocol | Test set replay (TR-11), `uv run python -m tests.support.measure`; independent acceptance suite `uv run pytest -m acceptance tests/acceptance` (VMP section 3.3) |
| Secretum version and commit | 0.0.1, `main` at 11b3e18 with branch `claude/synopsis-false-positives` (c023c6b) |
| Reason | Ground truth change: false positives seen by the system owner on the reference Mac in `protocol-synopsis.docx` and `ae-narrative.md` (18 December 2026) added to their `must_keep` values (anomalies #59 and #46) |
| Environment | Linux container (not the reference workstation), Python 3.13.18; acceptance suite on the emulated macOS host |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer 2.2.366; spaCy 3.8.21; fr-core-news-md 3.8.0 |

## Results

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |
| Independent acceptance suite | all pass or pinned | 237 passed, 2 skipped, 14 xfailed (strict, each with its anomaly), after merging main and #48 on 18/12/2026 (was 234 / 2 / 17 before main brought the fixes of #37, #39, #45) | Yes |

The detection results are the same as in `2026-12-16_study99-detection-replay.md`: the change adds values to keep and moves no expected detection. Values to keep, before human review: 59 of 66 kept (the measurement keeps the title `Dr` of `ae-narrative.md`; the acceptance test on the review file shows it proposed, #59). The 7 values lost before review are the new false positives of the synopsis (`I`, `Critère`, `S12`, `S24`, `Signatures`, `Président`; anomaly #59) and the trap `Sainte-Marie` of `word-fragmentation-traps.docx`. By the decision of the system owner on #38 (17 December 2026), values to keep apply after human review: the acceptance test of the full review keeps them all.

## Detail as produced by the measurement

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 338 | 0 | 100.0 % | 90 % | pass |

### Per category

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

### Per file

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

### Missed occurrences

| File | Category | Value | Left / expected |
| --- | --- | --- | --- |
| ae-narrative.md | LOCATION | Toulouse | 1 / 3 |

### Values to keep

Kept: 59 of 66 (89.4 %).

| File | Value | Lost |
| --- | --- | --- |
| protocol-synopsis.docx | I | 1 |
| protocol-synopsis.docx | Critère | 1 |
| protocol-synopsis.docx | S12 | 1 |
| protocol-synopsis.docx | S24 | 1 |
| protocol-synopsis.docx | Signatures | 1 |
| protocol-synopsis.docx | Président | 1 |
| word-fragmentation-traps.docx | Sainte-Marie | 1 |

### Denylist codes

Denylist entities whose expected code (FR-17) is absent from the output: 0.

### False alarms

Detections that match no expected value and no denylist form: 63.

| File | Category | Method | Text | Count |
| --- | --- | --- | --- | --- |
| VLM-2817-202_monitoring-visit-report_site03.docx | LOCATION | presidio:LOCATION | List | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | Char | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| VLM-2817-202_monitoring-visit-report_site03.docx | PERSON | presidio:PERSON | Strong | 1 |
| interim-monitoring-report.docx | LOCATION | presidio:LOCATION | List | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | Char | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| interim-monitoring-report.docx | PERSON | presidio:PERSON | Strong | 1 |
| investigator-agreement.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| investigator-agreement.docx | LOCATION | presidio:LOCATION | List | 1 |
| investigator-agreement.docx | LOCATION | presidio:LOCATION | Montant | 1 |
| investigator-agreement.docx | LOCATION | presidio:LOCATION | Signatures | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Char | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Président | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| investigator-agreement.docx | PERSON | presidio:PERSON | Strong | 1 |
| patient-information-sheet.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| patient-information-sheet.docx | LOCATION | presidio:LOCATION | List | 1 |
| patient-information-sheet.docx | LOCATION | presidio:LOCATION | Téléphone | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Monsieur | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Strong | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Île-de-France XII | 1 |
| protocol-synopsis.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Centres | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Critère | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | France | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | List | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | S12 | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | S24 | 1 |
| protocol-synopsis.docx | LOCATION | presidio:LOCATION | Signatures | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Char | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Président | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| protocol-synopsis.docx | PERSON | presidio:PERSON | Strong | 1 |
| site-list.xlsx | LOCATION | presidio:LOCATION | Centres | 1 |
| site-list.xlsx | PERSON | presidio:PERSON | Audit | 1 |
| subject-listing-cp1252.csv | PERSON | presidio:PERSON | SITEID | 1 |
| subject-listing-utf8.csv | PERSON | presidio:PERSON | SITEID | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | Champ | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | List | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | chapelle Sainte-Marie | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | Char | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | Footer Char | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | Intense Quote Char | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | No Spacing | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | Quote Char | 1 |
| word-fragmentation-traps.docx | PERSON | presidio:PERSON | Strong | 1 |

### Environment

- Python: 3.13.18
- secretum: 0.0.1
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- Duration: 12.0 s

## Coverage and mutation testing

Not run: no change to `src/`.

## Deviations

DEV-2026-006 (anomaly #59).

## Conclusion

| Decision | Name | Date |
| --- | --- | --- |
| | | |
