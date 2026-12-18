# Test report 2026-12-18: run ID in exported file names and the check (anomaly #57)

*A report never contains an original value. This one gives counts only.*

| Item | Value |
| --- | --- |
| Date of execution | 18 December 2026 |
| Executed by | Claude (AI development tool), for review by Fabien Leclercq |
| Protocol | Test set replay (TR-11), for a major change of the check (FR-41) |
| Secretum version and commit | 0.0.1, `main` at 11b3e18 with the change of this pull request |
| Reason | Change of the check: anomaly #57 |
| Environment | Linux development container, Python 3.13.18 (not the reference workstation) |
| Component versions | spaCy 3.8.21, `fr-core-news-md` 3.8.0, Presidio analyzer 2.2.366 (`uv.lock`) |

## What was found

`neutralise` exports a file named after the source, with the run ID before the extension (FR-62), for example `ae-narrative.2026-12-18_R0001.txt`. A later `check --study` of that file failed on some days: the new detection (FR-41 a) read the file name with its run ID, and the French NER model took the date for a place. The acceptance job on `main` failed for this reason on 18 December 2026.

## Change

The new detection on a file name leaves out a run ID at the end of the stem: a full stop, a date `YYYY-MM-DD`, `_R` and four digits, exactly as FR-62 writes it. The rest of the name is still detected, and the independent denylist search (FR-41 b) still covers the whole name. The part left out holds only digits and the letter R, so it cannot hold an original value.

## Replay

Helper: `uv run python -m tests.support.name_run_id_replay`. For each STUDY-99 source, the exported name (stem neutralised like the content, FR-62) gets a run ID for each day from 1 December 2026 to 1 December 2027, and the check's detection on the name is run as before and after the change.

| Measure | Before | After |
| --- | --- | --- |
| Exported names | 11 | 11 |
| Days | 366 | 366 |
| Names checked | 4,026 | 4,026 |
| Names with a detection, without a run ID | 0 | 0 |
| Names with a detection, with a run ID | 1,390 | 0 |
| Days on which at least one exported name fails | 366 | 0 |

Before the change, every day of the year made at least one exported STUDY-99 name fail its own check; after it, none does.

Unit tests (`tests/unit/test_check.py::test_run_id_of_a_transformed_name_is_not_data`, FR-41, FR-62) check, with a detector that reads every date as a place:

- that a run ID at the end of a name is left out;
- that a date written by a person in the name, a date without a run number, a run ID that is not at the end, and the rest of a name before a run ID are still detected.

The detection measurement of STUDY-99 (`tests.support.measure`) reads file contents, not exported names, so this change does not affect it.

## Deviations

None. Anomaly #57 is fixed by this change. The acceptance tests that #58 marks as expected failures for #57 are to be updated by the acceptance session (`CLAUDE.md`, rule 5).

## Conclusion

| Decision | Name | Date |
| --- | --- | --- |
| | | |
