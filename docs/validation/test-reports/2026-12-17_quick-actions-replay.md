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

## Update after the trial on the reference Mac (18 December 2026)

Fabien Leclercq tried the installer and the four Quick Actions on the reference Mac. Install, uninstall and reinstall, Neutralise with the study chooser, Apply review with the dialog and Touch ID, and Check worked. The findings were fixed in this pull request:

| Finding | Fix | Tests |
| --- | --- | --- |
| Apply review on an exported copy (`review2.xlsx`) applied the untouched `review.xlsx` without a word | The Quick Action passes the selected file (`--review-file`); any file other than the run's own `review.xlsx` is refused before any confirmation | `test_apply_review_refuses_any_other_file` (4 cases), `test_apply_review_from_the_finder_on_the_review_file`, `test_apply_review_passes_the_selected_file` |
| A newer spreadsheet next to `review.xlsx` was ignored | Applying the review stops; an older copy gives a warning in the report | `test_a_newer_copy_of_the_review_stops_the_run`, `test_an_older_copy_of_the_review_is_reported`, `test_a_copy_without_the_review_file_stops_the_run` |
| Copies of the review (0644) stayed after purge | Purge deletes spreadsheets saved in the run folder, Numbers documents included | `test_purge_deletes_copies_of_the_review` |
| Apply review on the source document gave "invalid run identifier" | A clear message: Apply review works only on `review.xlsx` of a run folder | `test_apply_review_refuses_any_other_file[source]` |
| After Neutralise, the notification was cut and pointed to a terminal | Short notification (run ID, number of values to review); a Finder window opens with `review.xlsx` selected | `test_neutralise_from_the_finder_asks_for_the_study`, `test_reveal_shows_the_file_in_the_finder` |
| Rows were cleared to reject values | "How to review" sheet, note on the Decision header, sheet protected except the decision cells | `test_only_decisions_can_be_written_and_the_file_says_how` |
| Apply review refused a review saved in Numbers (run R0005, `word-fragmentation-traps.docx`): "row 15 of the Review sheet was changed". Numbers had cut the Value cell at a soft hyphen (U+00AD) | A character that cannot be seen is written as `<U+XXXX>` in the Value and Context columns, and the row is compared in that form (Unicode NFC) | `test_invisible_characters_survive_a_save_in_numbers` (5 cases), `test_a_changed_value_is_still_refused_in_its_visible_form` |
| After Apply review, the exported file had to be looked for (asked by Fabien Leclercq) | A Finder window opens on the outputs folder with the exported file selected | `test_apply_review_from_the_finder_on_the_review_file` |
| Check on an exported file (`word-fragmentation-traps.2026-12-18_R0005.docx`) ran a cold check, which failed on the values rejected in the review | On a file of the outputs folder named with the run ID of an existing run, the Quick Action runs `check --run` of that run; any other file is still checked cold | `test_check_of_an_exported_file_checks_its_run` |
| The restored file held the run ID twice (`ae-narrative.2026-12-18_R0007.restored-2026-12-18_R0007.md`) and had to be looked for | The run ID that the export added is not repeated (`ae-narrative.restored-2026-12-18_R0007.md`); a Finder window opens with the restored file selected | `test_the_run_id_is_not_repeated_in_the_restored_name` (3 cases), `test_restore_from_the_finder_shows_a_dialog_then_authenticates` |
| The installer kept the old code on update | In the installer pull request (#50): `--reinstall-package secretum` | `test_a_second_run_updates_in_place` |

Detection and replacement are unchanged: the STUDY-99 measurement of this report still applies. Restore from the Finder was tried on the Mac too (run R0007).
