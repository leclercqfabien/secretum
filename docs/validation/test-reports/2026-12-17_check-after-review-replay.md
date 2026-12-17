# Test report 2026-12-17: STUDY-99 replay for the check after review (anomaly #45)

*Replay of the STUDY-99 test set (TR-11) required by a major change (change-control.md, section 2). STUDY-99 values only; no value is shown.*

| Item | Value |
| --- | --- |
| Date of execution | 17 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py`; independent acceptance tests of PR #43 run locally, not committed |
| Secretum version and commit | 0.0.1, branch `claude/check-ignores-reviewed-context`, from `main` after PR #32 |
| Reason | FR-41: after the review, detections in a part that holds a code do not fail the check unless they are accepted values (decision of 17/12/2026, option B of anomaly #45) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer, spaCy, fr-core-news-md: 2.2.366, 3.8.21, 3.8.0 |

## Results

The change affects only the check of the second step of `neutralise`; detection and replacement are unchanged. The detection replay gives the same figures as the previous replay (`2026-12-16_study99-detection-replay.md`).

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |

### Check after a complete review

The independent acceptance tests of PR #43 (`-k after_human_review`) were run on this branch: 10 passed, 2 expected failures. The OSA case (`protocol-osa.docx`), which anomaly #45 made fail, also needs the fix of anomaly #37 (PR #44): on a local merge of this branch with PR #44, it passes (`--runxfail`), so the check passes and the file is exported after a complete review. Its strict expected-failure marker in PR #43 is to be removed once both are merged.

The rule itself is verified by `tests/unit/test_check.py::test_after_review_detections_next_to_codes_do_not_block` and `::test_denylist_terms_still_block_after_review` (FR-41, FR-45) in the full automated suite: 987 passed, 1 skipped; coverage gate (risk-assessment section 4.1 modules) 100 % of lines and branches.

## Deviations

None. The weaker independence of the new detection (a) after the review is recorded as residual risk R-06 (risk assessment 0.9).

## Conclusion

No regression. Conclusion to be confirmed by the system owner at the human review of the pull request.
