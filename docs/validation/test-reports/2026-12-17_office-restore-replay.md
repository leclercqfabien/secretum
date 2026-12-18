# Test report 2026-12-17: STUDY-99 replay for the restore of Word and Excel files

*Replay of the STUDY-99 test set (TR-11) required by a major change (change-control.md, section 2). STUDY-99 values only; no value is shown.*

| Item | Value |
| --- | --- |
| Date of execution | 17 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py`; round trip of the Office files, `tests/support/office_roundtrip.py` |
| Secretum version and commit | 0.0.1, branch `claude/lot2-restore-office`, from `main` after PR #32 |
| Reason | FR-26: `restore` accepts Word and Excel files |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer, spaCy, fr-core-news-md: 2.2.366, 3.8.21, 3.8.0 |

## Results

The change adds restore of Word and Excel files; it changes neither detection nor replacement. The detection replay gives the same figures as the previous replay (`2026-12-16_study99-detection-replay.md`).

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |

### Round trip of the Office files

Each Word and Excel source of STUDY-99 is neutralised (every proposal kept), then restored with the run's mapping table. "Equal" counts the parts (paragraphs, cells, names, properties) read back identical to the source.

| File | Codes in table | Codes restored | Anomalies | Codes left | Parts | Equal |
| --- | --- | --- | --- | --- | --- | --- |
| `VLM-2817-202_monitoring-visit-report_site03.docx` | 51 | 63 | 0 | 0 | 240 | 239 |
| `interim-monitoring-report.docx` | 45 | 66 | 0 | 0 | 219 | 219 |
| `investigator-agreement.docx` | 38 | 48 | 0 | 0 | 205 | 203 |
| `patient-information-sheet.docx` | 38 | 47 | 0 | 0 | 198 | 198 |
| `protocol-synopsis.docx` | 61 | 83 | 0 | 0 | 325 | 322 |
| `site-list.xlsx` | 53 | 60 | 0 | 0 | 89 | 87 |
| `word-fragmentation-traps.docx` | 26 | 44 | 0 | 0 | 200 | 198 |

Every code is restored and no anomaly is reported. The 10 parts that differ from the source were reviewed one by one:

- 8 hold a variant spelling of a denylist term (abbreviation, legal form, upper case, soft hyphen, accent dropped), restored as the term written in the denylist, as FR-23 requires; one of them is the trap paragraph of `word-fragmentation-traps.docx`, which also restores a non-breaking space and a line break as plain spaces, being the text of the term;
- 1 holds a courtesy title taken into a denylist code (FR-41), restored as the full name of the denylist;
- 1 is an Excel defined name, which keeps its unbraced code (known limit, FR-26).

The restore itself is verified by `tests/unit/test_restore_office.py` and `tests/integration/test_restore_command.py` (FR-23, FR-26, FR-27, SR-13) in the full automated suite: 994 passed, 1 skipped; coverage gate (risk-assessment section 4.1 modules, including `restore.py`) 100 % of lines and branches.

## Deviations

None.

## Conclusion

No regression. Conclusion to be confirmed by the system owner at the human review of the pull request.
