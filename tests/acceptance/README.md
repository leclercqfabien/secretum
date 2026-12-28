# Independent acceptance tests

These tests are the double programming of VMP section 6.2, control 4 (FQ-HARNAIS-001, layer 2). They were written by a session that read only:

- the SRS (`docs/validation/SRS.md`) and the VMP;
- the user guide (`docs/user-guide/`) and `secretum --help`;
- the STUDY-99 ground truth (`tests/fixtures/study99/expected/`, `tests/fixtures/ortolan/expected/`) and its sources and lists.

They never import Secretum and were written without reading `src/`, `tests/unit/`, `tests/integration/` or `tests/support/`. The session that writes the implementation does not change them (`CLAUDE.md`, rule 5): when one fails, it fixes the code or reports a deviation.

## How they run

Each test runs `python -m secretum` in a separate process, with its own home, sources, data root and outputs folders (`host.py`). The test oracle (`oracle.py`) reads the transformed files itself: the text of every part of a Word or Excel package, every attribute value (link targets, alternative text, names) and the file name, and compares them with the ground truth.

| Platform | Host |
| --- | --- |
| Linux (CI) | Emulated macOS host: `emulation/` is put on `PYTHONPATH` of the command, so the process sees `sys.platform == "darwin"`, an `fdesetup` that reports FileVault on (or off, `ACCEPTANCE_FILEVAULT=off`), the macOS `_scproxy` module and a LocalAuthentication framework that answers for the person at the Mac (`ACCEPTANCE_TOUCH_ID=approve` or `cancel`). Human-only operations run in a pseudo-terminal. Only the operating system is emulated; Secretum's code runs unchanged. |
| macOS | Real host: real FileVault, real folder checks. The tests that need the person's authentication are skipped, because a real Touch ID dialog would open; they are run by hand during OQ. |

`ACCEPTANCE_NET_LOG` makes the emulated host write every connection attempt and name resolution of the command to a file, before it is made (SR-08).

## Running

```
uv run pytest -q tests/acceptance                       # about 15 minutes
ACCEPTANCE_PERF=1 uv run pytest -q tests/acceptance -k large   # TR-03, long
```

## Thresholds (VMP section 7.1)

- Denylist terms, and the known-format identifiers `EMAIL`, `PHONE`, `NIR`, `POSTCODE`, `ID` and `PATIENT`: 100 %.
- Names, places and dates (`PERSON`, `LOCATION`, `DATE`, `ADDRESS`, `INITIALS`): at least 90 % before review, measured separately for documents and for CSV listings; 100 % after review. Participant initials (FR-69) are not in the known-format row of VMP section 7.1: they keep the 90 % threshold (decision of Fabien, 17 December 2026).

A value counts as replaced when it no longer appears, as a whole word, anywhere in the transformed file.

## Decisions in the review file

Two kinds of run are tested, both from the user guide (review file):

- **Default decisions.** The person writes no decision: every row is accepted (FR-40, decision Q4). Most tests of `test_neutralise_study99.py` use this path, which is what happens when the review is skipped; `test_default_decisions_*` check that it keeps names without data (style names) and passes the check.
- **Careful reviewer** (`test_after_human_review_*`, VMP section 7.1, "100 % after review"). The reviewer knows the ground truth and fills the Review and Add sheets as the guide asks: reject "only what you are sure is not confidential and not personal data", add "a value that Secretum missed". A row is **accepted** when its value is a ground truth value, a longer span that holds one ("Dr Thomas Petit" for "Thomas Petit"), or whole words of one with at least one word of three letters or more ("place des Glycines" in an address). Every other row is **rejected**: words that are not data, and fragments such as "M", "Is", "Char" or "1", which no careful reviewer would accept because an accepted value is replaced everywhere in the file. Denylist rows cannot be rejected and are left as they are. A ground truth value that no accepted row covers is **added** in the Add sheet with its category. These rules come from the guide and the ground truth, not from the code.

## Anomalies

A test that fails on the behaviour is never relaxed: an issue is opened and the test is marked `xfail(strict=True)` with its number, so that it fails again (XPASS) once the anomaly is fixed, and the marker is then removed.
