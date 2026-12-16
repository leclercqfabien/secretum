# Review record: STUDY-99 ground truth

The STUDY-99 generator and its ground truth were written with the AI development tool. The ground truth is the test oracle of Secretum: a person shall review it before it is used for qualification, and after every change (VMP section 3.3).

*Only the reviewer fills in this record. The AI development tool never edits the review table below.*

## What to check

For each file of `tests/fixtures/study99/source/`, against `tests/fixtures/study99/expected/<file>.json`:

1. Every element that a reader would consider sponsor-confidential (C2) or personal (C3) is listed, with the right category.
2. No listed element is a medical term, a public substance name or a scale name that the allowlist should protect.
3. The traps of TR-10 are present: names that are also common words, doctors' names inside scale or sign names, dates in words, numbers in headers, comments and tracked changes, metadata, Word runs that split a name or a study code.
4. The codes expected for denylist terms match `tests/fixtures/study99/lists/denylist.txt`.
5. Open the Word and Excel files in Word, Excel or Numbers: hidden parts (comments, tracked changes, properties, hidden sheets) hold what the ground truth says.

## Review

| Ground truth version (git commit of `expected/`) | Files reviewed | Findings | Decision | Reviewer | Date |
| --- | --- | --- | --- | --- | --- |
| | | | | | |
