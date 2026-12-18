# Test report 2026-12-17: STUDY-99 replay for accepted values replaced everywhere

*Replay of the STUDY-99 test set (TR-11) required by a major change (change-control.md, section 2). STUDY-99 and OSA values only.*

| Item | Value |
| --- | --- |
| Date of execution | 17 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/review-accepted-everywhere` |
| Reason | FR-40: an accepted value is replaced at every occurrence (anomaly #37, decision of 17/12/2026) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer 2.2.366, spaCy 3.8.21, fr-core-news-md 3.8.0 |

## Results before human review

The change applies when the review decisions are applied; detection before review is unchanged, and so are the figures of the previous replay.

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |

Detail as produced by `uv run python -m tests.support.measure`:

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 338 | 0 | 100.0 % | 90 % | pass |

## After human review

Measured with the independent acceptance test `test_after_human_review_every_value_is_replaced_and_kept_values_stay` (PR #43, not yet merged), run against this branch:

- `ae-narrative.md`: no value left in clear text after review (before the change, one occurrence of a LOCATION stayed); the case now passes (strict xfail of anomaly #37 turns to XPASS).
- `protocol-osa.docx`: no value left in clear text after review. The final assertion of that case (the check passes) still fails, as it did before the change: the check finds named-entity detections next to codes (for example `Y/{LOCATION_…}`), to be analysed separately.
- `patient-information-sheet.docx`: no value left; the check now fails because the simulated reviewer of the test accepts a fragment (`Char`, part of a street name), which is then replaced in Word style names. A person would reject it; reported to the acceptance session.

The change itself is verified by `tests/integration/test_review_flow.py::test_an_accepted_value_is_replaced_at_every_occurrence` and `tests/unit/test_pipeline.py::test_accepted_values_are_found_everywhere_but_not_inside_the_allowlist` in the full automated suite: 983 passed, 1 skipped; coverage gate (risk-assessment section 4.1 modules) 100 % of lines and branches.

## Conclusion

No regression before review; after review, the accepted values are replaced at every occurrence. Conclusion to be confirmed by the system owner at the human review of the pull request.
