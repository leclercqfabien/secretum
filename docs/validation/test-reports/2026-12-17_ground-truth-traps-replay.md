# Test report 2026-12-17: STUDY-99 replay after the ground truth note on traps (anomaly #38)

*Replay of the STUDY-99 test set (TR-11) required by a change of the ground truth (change-control.md, section 2). STUDY-99 values only.*

| Item | Value |
| --- | --- |
| Date of execution | 17 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/ground-truth-must-keep-after-review` |
| Reason | Ground truth notes: traps in no allowlist are kept after human review (decision of 17/12/2026, anomaly #38) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer 2.2.366, spaCy 3.8.21, fr-core-news-md 3.8.0 |

## Results

Only notes of the ground truth and its README changed; no value, count, category or `must_keep` entry. The figures are those of the previous replay.

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 338 | 0 | 100.0 % | 90 % | pass |

Ground truth tests (`tests/unit/test_study99_ground_truth.py`) and the full automated suite pass.

## Conclusion

No change of the figures. The changed ground truth needs a new human review (`docs/validation/reviews/study99-ground-truth-review.md`, CLAUDE.md rule 6). Conclusion to be confirmed by the system owner.
