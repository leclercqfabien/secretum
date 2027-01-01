# Validation summary report: Secretum <version>

*Copy this file to `VSR-<version>.md` at the release (`change-control.md`, section 6, step 6). The report holds no original value. Every line in angle brackets is replaced; a criterion that is not met is never removed: it refers to a deviation.*

| Item | Value |
| --- | --- |
| Version, commit tested and built | |
| Commit that receives the tag, differing only by documents | |
| Date | |
| Author | <name>, with Claude (AI development tool, VMP section 6) |
| Status | Draft / Approved |
| References | VMP <version>, SRS <version>, risk assessment <version>, change control <version> |

## 1. Scope and statement

This report covers Secretum <version> on macOS 27 and Apple silicon, as specified in the SRS, with the requirements of release v1.0. The validation qualifies Secretum **on the fictitious test set, in the reference environment**. Each user organisation qualifies the tool in its own environment (FR-66).

Requirements of v1.0 left out, with the decision: <list, or none>.

## 2. What was executed

| Activity | Protocol | Report | Executed by, on | Result |
| --- | --- | --- | --- | --- |
| Automated suite, Linux | VMP 7.2 | <CI run> | | |
| Automated suite, macOS | `change-control.md`, section 6, step 3; `OQ-001.md`, part A | <report of the reference workstation, with the versions of macOS and Python> | | |
| Test set replay | TR-11, TR-17 | | | |
| Installation qualification | `IQ-001.md` <version> | | | |
| Operational qualification | `OQ-001.md` <version> | | | |
| Mutation testing | VMP 7.2 | | | |
| Inspections (method I) | SRS | | | |
| Trial by the beta testers | VMP 8.3 | | | |

## 3. Results against the functional criteria (VMP, section 7.1)

| Criterion | Threshold | Result | Met | Evidence |
| --- | --- | --- | --- | --- |
| Denylist terms replaced, STUDY-99 | 100 % | | | |
| Known-format identifiers replaced, STUDY-99 | 100 % | | | |
| Exact restore, STUDY-99 | 100 % | | | |
| Alert on deliberately altered codes | 100 % | | | |
| Names and dates in documents, before review | ≥ 90 % | | | |
| Names and dates in listings, before review | ≥ 90 % | | | |
| New study with empty lists: names, places and dates, each document | ≥ 90 % | | | |
| New study with empty lists: known formats | 100 % | | | |
| New study with empty lists: false names or places replaced without a decision | None | | | |
| Names and dates in documents, after review | 100 % | | | |
| Original values in logs, reports, messages, temporary files | None | | | |
| Outbound network connection at run time, other than the exceptions of SR-08 | None | | | |

## 4. Results against the engineering criteria (VMP, section 7.2)

| Criterion | Threshold | Result | Met | Evidence |
| --- | --- | --- | --- | --- |
| Automated tests: Linux, Python 3.12 and 3.13; macOS, Python 3.13 | All pass | | | |
| Static checks | Pass | | | |
| Branch coverage, whole package | ≥ 90 % | | | |
| Branch coverage, each high-priority module | 100 %, or each branch justified | | | |
| Mutation score, each high-priority module | ≥ 90 %, survivors analysed | | | |
| Traceability: each requirement verified by T has a test and an acceptance test; none "not tested" | All | | | |
| Independence of the check | Enforced | | | |
| Dependencies: vulnerabilities, licences | None without analysis | | | |
| Open critical or major deviations | None | | | |
| Reviews: independent and human, for each pull request | All | | | |

## 5. Requirements

| Method | Requirements of the release | Verified | Not verified, with the deviation |
| --- | --- | --- | --- |
| T | | | |
| D | | | |
| I | | | |
| A | | | |

## 6. Deviations

| Deviation | Class | Status | Effect on the conclusion |
| --- | --- | --- | --- |
| | | | |

## 7. Residual risks

| Risk | What remains | Accepted by, on |
| --- | --- | --- |
| | | |

## 8. Software developed with an AI tool

| Control (VMP, section 6.2) | Evidence for this release |
| --- | --- |
| Independent acceptance tests | |
| Independent review of each pull request | |
| Human review of each pull request | |
| Human review of the ground truth, at the release commit | |
| Mutation testing | |

## 9. Built files

| File | SHA-256 |
| --- | --- |
| | |

## 10. Conclusion

<Secretum <version> may / may not be used for its intended use, under these conditions: …>

| Role | Name | Date | Decision |
| --- | --- | --- | --- |
| System owner and approver | | | |
| Independent quality reviewer (before a release to clients) | | | |
