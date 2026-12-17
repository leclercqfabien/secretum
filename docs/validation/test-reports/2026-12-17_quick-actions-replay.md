# Test report 2026-12-17: STUDY-99 replay for the Finder Quick Actions

*Replay of the STUDY-99 test set (TR-11) required by a major change (change-control.md, section 2). STUDY-99 values only; no value is shown.*

| Item | Value |
| --- | --- |
| Date of execution | 17 December 2026 |
| Executed by | Claude (author session), automated |
| Protocol | Test set replay (TR-11), `tests/support/measure.py` |
| Secretum version and commit | 0.0.1, branch `claude/lot3-quick-actions`, on PR #50 (installer) |
| Reason | SR-06: human-only operations confirmed in a macOS dialog from a Finder Quick Action (`--dialog`); section 6.2: four Quick Actions (decision of 17/12/2026) |
| Environment | Linux container (not the reference workstation), Python 3.13.18 |
| Component versions | uv.lock SHA-256 `0c121a5cb493ebd6789b3c62d108eb506fb28dd8ba12cbad15167d046c637430`; presidio-analyzer, spaCy, fr-core-news-md: 2.2.366, 3.8.21, 3.8.0 |

## Results

The change adds a way to confirm human-only operations and the Quick Actions that use it; detection, replacement, check and restore are unchanged. The replay gives the same figures as the previous replay (`2026-12-16_study99-detection-replay.md`).

| Criterion (VMP section 7.1) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Denylist terms replaced | 100 % | 100.0 % (200 / 200) | Yes |
| Known-format identifiers replaced | 100 % | 100.0 % (141 / 141) | Yes |
| Names and dates in documents, before human review | ≥ 90 % | 99.3 % (148 / 149) | Yes |
| Names and dates in listings (CSV cells), before human review | ≥ 90 % | 100.0 % (338 / 338) | Yes |

The dialogs and Quick Actions are verified with stand-ins for `osascript`, the macOS authentication and the Finder (`tests/unit/test_dialog.py`, `tests/unit/test_quick_actions_bundle.py`, `tests/integration/test_quick_actions.py`, `tests/integration/test_install.py`; SR-06, SR-07, TR-02, FR-23, FR-46) in the full automated suite: 1,019 passed, 1 skipped; coverage gate (risk-assessment section 4.1 modules) 100 % of lines and branches. The real dialogs, Touch ID and the Automator bundles can only be verified on macOS: they are part of the IQ/OQ on the reference workstation.

## Deviations

None.

## Conclusion

No regression. Conclusion to be confirmed by the system owner at the human review of the pull request.
