# Test report 2026-12-16: STUDY-99 replay for `check --run`

*Replay of the STUDY-99 test set (TR-11) required by a major change (change-control.md, section 2). STUDY-99 values only.*

| Item | Value |
| --- | --- |
| Date of execution | 16 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/lot2-check-run` (PR #34), merged with `main` after PR #32 |
| Reason | FR-45: new `check --run` command (decision of 16/12/2026) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer, spaCy, fr-core-news-md: 2.2.366, 3.8.21, 3.8.0 |

## Results

The change adds a command that reads a run's file again; it changes neither detection nor replacement. The replay gives the same figures as the previous replay (`2026-12-16_study99-detection-replay.md`).

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |

Detail as produced by `uv run python -m tests.support.measure`:

warning: The `UV_NATIVE_TLS` environment variable is deprecated and will be removed in a future release. Use `UV_SYSTEM_CERTS` instead.
| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |

The `check --run` command itself is verified by `tests/integration/test_check_run.py` (FR-45, FR-24, FR-40, SR-04, SR-07) in the full automated suite: 989 passed, 1 skipped; coverage gate (risk-assessment section 4.1 modules) 100 % of lines and branches.

## Conclusion

No regression. Conclusion to be confirmed by the system owner at the human review of PR #34.
