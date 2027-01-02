<!-- Secretum pull request. Follow docs/validation/change-control.md. Never quote an original value: STUDY-99 data only. -->

## Summary

<What changes and why. One task per pull request.>

## Requirements (SRS)

| Requirement | What is delivered | Tests |
| --- | --- | --- |
| | | |

## Change control

- **Change class:** <major / minor / editorial> (change-control.md, section 2)
- **Risks affected:** <R-xx from risk-assessment.md, or none>
- **Requalification needed:** <test set replay, IQ/OQ, none>
- **Deviations or anomalies:** <DEV-YYYY-NNN, issue #, or none>

## Author checklist

- [ ] SRS, tests, `traceability.csv` and user guide updated together (or no behaviour change)
- [ ] No test, assertion or threshold relaxed; no test deleted without a reason given here
- [ ] No original value in code, tests, messages, logs or snapshots; STUDY-99 data only
- [ ] New dependency listed in `components.md` with version and licence (or none)
- [ ] Line added under "Unreleased" in `CHANGELOG.md` (not needed only for an editorial change outside the validation package, change-control.md section 2)
- [ ] Ground truth (`tests/fixtures/*/expected/`, `tests/fixtures/*/companion/expected/`) unchanged, or its review is requested
- [ ] `tests/acceptance/` unchanged by the session that wrote the implementation
- [ ] Lint, format, `mypy --strict` and the full test suite pass

## Points for review

<Decisions not covered by the SRS, trade-offs, areas the reviewer should read first.>

## Reviews

- **Independent review:** <link to the comment of the separate review session, or to the archived `External review (<reviewer>)` comment>
- **Human review:** recorded by Fabien Leclercq in the merge commit message (change-control.md, section 3, step 6). Only Fabien Leclercq merges, with "Create a merge commit".

## Merge commit message

<!-- Draft for the human reviewer. The author fills in every line, "Reviewed:" included (change-control.md, section 3, step 6); withdraw the draft while a review has an open blocking finding. The reviewer checks it, corrects "Reviewed:" if it does not say what was actually read, and pastes it into the merge dialog; to refuse, do not merge and comment "Human review: changes requested" instead. -->

```
Human review: approved
Change class: <major | minor | editorial>
Independent review: <link>
Reviewed: <what the reviewer is expected to have read, for example: complete diff + independent session review>
Remarks: none
```
