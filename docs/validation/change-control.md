# Secretum: Change control, review and release procedure

| Item | Value |
| --- | --- |
| Document | `docs/validation/change-control.md` |
| Version | 0.10, draft for review |
| Date | 31 December 2026 |
| Status | Not approved. Part of the validation package (VMP section 9) |

## 1. Scope

Every change to the repository: code, tests, test data, validation documents, user guide, continuous integration and dependencies.

## 2. Change classes

| Class | Examples | Requalification |
| --- | --- | --- |
| **Major** | New or changed behaviour; change to detection, replacement, restore, check, network block, human-only operations; new component; change of a component's major version; change of the STUDY-99 ground truth | SRS, tests, traceability matrix and user guide updated together; full automated suite; test set replay with dated report (TR-11); risk assessment reviewed |
| **Minor** | Bug fix within an existing requirement; refactoring without change of behaviour; component patch or minor version; continuous integration | Full automated suite; test set replay if a component or a high-priority module changed |
| **Editorial** | Spelling, wording, comments, formatting of documents | Review only |

The author proposes the class in the pull request. The human reviewer confirms it.

## 3. Pull requests

1. One task per pull request, linked to the SRS requirements it covers (`CLAUDE.md`).
2. The pull request follows `.github/pull_request_template.md`: requirements, change class, risks affected (`risk-assessment.md`), requalification, checklist.
3. Continuous integration shall pass before review.
4. **Independent review.** A reviewer without the author's context reviews the pull request: either a separate session (for example with the `code-review` command) that posts its findings as a comment, or an external reviewer (another model, such as Gemini, or a person) whose review the system owner passes on; the author then archives it as a comment titled `External review (<reviewer>)`. The author answers each finding: fixed, or why not.

   **Automatic Gemini comment.** The workflow `.github/workflows/pr-review.yml` asks Gemini for a review of each pull request from the repository (not from forks) and keeps it in one comment, updated at each push. This comment is advisory: it does not count as the independent review, and its findings need no answer unless the author or the system owner takes them up. Gemini receives the diff (cut to a fixed size, which the comment says) and, read from the base branch, `CLAUDE.md`, this procedure and the SRS, plus the risk assessment when the diff changes code or the risk assessment, and the VMP when it changes tests or the validation package. These texts leave the workstation for Google: the repository holds only the fictitious test set (`CLAUDE.md`, rule 1). The workflow shall be used only with an API key on a plan whose content is not used for training; the system owner confirms this before the first use. If the key is missing or the call fails, the workflow says so in the comment and does not fail the CI.
5. **Human review.** Fabien Leclercq reviews the diff, not only the description, with the checklist. Priority goes to: high-priority modules (risk assessment section 4), test changes (a weakened or deleted assertion), the ground truth, `CLAUDE.md`, the CI workflow and dependencies.
6. **Human review record.** The record is the message of the merge commit, which the reviewer writes in the GitHub merge dialog ("Create a merge commit"). It is dated, attributed to the reviewer's account and kept in the git history of `main`. It takes this form:

   ```
   Human review: approved
   Change class: <major | minor | editorial>
   Independent review: <link, filled in by the author>
   Reviewed: <what the reviewer actually read: proposed in the draft, confirmed or corrected by the reviewer>
   Remarks: <none, or remarks>
   ```

   A pull request that is not approved is not merged: the reviewer then writes a pull request comment that starts with `Human review: changes requested` (or `rejected`) and gives the reasons.

   The author prepares a draft of this message at the end of the pull request description (section "Merge commit message"), with the change class it proposes and a complete `Reviewed:` line. The draft carries `Human review: approved`, because a merge commit can only record an approval: a pull request that is not approved is not merged. The decision is the reviewer's act of merging with this message; to refuse, the reviewer does not merge and writes a `Human review: changes requested` comment instead. Each time the author has worked in the findings of a review (independent or external, such as Gemini), it updates this draft (the commits and reviews it covers) and gives it to the system owner, ready to copy. The `Reviewed:` line is filled in beforehand, at the request of the system owner (31 December 2026), with what the reviewer is expected to have read; whoever hands over the message reminds the reviewer to correct it if it does not say what was actually read. While a review has an open blocking finding, the author withdraws the draft from the description (and does not hand it over); it puts it back, updated, once the finding is answered. The reviewer confirms or corrects the `Reviewed:` line, the class and the rest, and pastes the result into the merge dialog. The record exists only once the reviewer has merged with it. The AI development tool never merges, never approves a pull request and never writes a comment that starts with `Human review:`.
7. **Merge.** Only Fabien Leclercq merges, after a passing CI, with a merge commit whose message is the human review record that says "approved". Squash and rebase merges are not used, because they would not keep the record as a merge commit; they should also be turned off in the repository settings (General, Pull Requests), which only the system owner can do. Stacked pull requests are merged in order.

## 4. Anomalies and deviations

- An anomaly found during development is recorded as a GitHub issue with the label `anomaly`, and fixed through a pull request that refers to it.
- A result that does not meet a protocol, an acceptance criterion or this procedure is a **deviation**, recorded in `deviations/DEV-<year>-<nnn>.md` with the template `deviations/TEMPLATE.md`.
- Classification: **critical** (a confidentiality or data-integrity failure reached, or could reach, the outside); **major** (an acceptance criterion or a procedure step is not met); **minor** (no effect on the validated functions).
- A deviation is closed when its correction is merged and verified, or when its residual risk is accepted by the system owner in writing. Critical and major deviations shall be closed before a release. One exception: a beta may be released with an open major deviation, under the conditions of section 6.1, step 5.

## 5. Versions

Secretum follows semantic versioning, `MAJOR.MINOR.PATCH`:

- **MAJOR**: a change that breaks compatibility of the command line, the lists or the mapping tables;
- **MINOR**: a new function, in line with the roadmap of the SRS (v1.1 to v1.7, SRS section 1.3; the planned releases stay in 1.x, decision of 28 December 2026);
- **PATCH**: a correction without a new function.

Version numbers are written `MAJOR.MINOR.PATCH`, with a `bN` suffix for a beta (`0.1.0b1`, called "0.1 beta") or an `rcN` suffix for a release candidate (`1.0.0rc1`), the PEP 440 spellings that Python packaging requires. A beta is given to testers before v1.0; it is not a validated version. Only a version with a signed tag and an approved validation summary report is a validated version. The version is set in one place, `pyproject.toml`; `secretum.__version__` reads it from the installed package metadata. `CHANGELOG.md` lists the changes of each version: every pull request that changes behaviour, a component or the validation package adds a line under "Unreleased"; only an editorial change outside the validation package (section 2) needs none. At a release, the lines under "Unreleased" move to a new dated section for the version, and an empty "Unreleased" heading stays at the top. `tests/unit/test_version.py` checks the version number and the changelog.

The signed tag is created by Fabien Leclercq with his own key; the AI development tool does not hold a signing key and never creates a release tag.

## 6. Release

1. Freeze: no other change is merged on the release branch.
2. Update `CHANGELOG.md` (move the "Unreleased" lines to a dated section for the version, keep an empty "Unreleased" heading), update the version in `pyproject.toml`, and run `uv sync` so that the installed package metadata, which `secretum.__version__` reads, carries the new version (`tests/unit/test_version.py` checks both).
3. Run the full automated suite on Linux and macOS, and the test set replay; store the dated report in `test-reports/`. The commit tested here is the one that is built (step 4) and qualified (step 5). The reports, the closures of deviations and the approvals are added after it: the commit that receives the tag (step 8) may differ from it only by documents, and the validation summary report gives both commits. Any other change starts again at this step. The macOS run is made on the reference workstation with the version of Python that `Secretum.app` installs (`test-protocols/OQ-001.md`, part A); every test passes, except the failures expected for functions of a later release, which the report names, and the report gives the commit, the versions of macOS and Python, the result, and each test skipped with its reason. The tests skipped because they need a person are done by hand (OQ-001, parts B to H). The `macos` job of the CI workflow is started too, on demand (`workflow_dispatch`): if GitHub assigns a runner, it shall pass, and the report gives its run number; if none is assigned, the report says so and the release is not stopped (DEV-2026-004).
4. Build the package (`uv build`) and, on a Mac, the disk image of `Secretum.app` from the commit tested at step 3 (`integrations/macos/app/build.sh`), signed with the Developer ID of the system owner and notarised by Apple (TR-02), and record the SHA-256 of each file in the test report.
5. Execute IQ and OQ on the reference workstation (major and minor releases), with the files built at step 4.
6. Write the validation summary report `test-reports/VSR-<version>.md`: results against VMP section 7, deviations, conclusion.
7. Approval of the report by the system owner (and the independent quality reviewer before a release to clients).
8. Create a signed, annotated tag `v<version>` on the approved commit, after `git diff` has shown that it differs from the tested commit only by documents. Publish the release with the package, `Secretum.app` and their hashes.

### 6.1 Beta releases

A beta (`bN`) is not a validated version (section 5). It is published for trials with fictitious documents, and its release is lighter:

1. Steps 1 and 2 apply.
2. The full automated suite passes on Linux on the release commit. The `macos` job is run on demand; if GitHub assigns no runner (DEV-2026-004), the unit and integration tests are run on the reference workstation instead. These macOS tests may be run on a commit before the release commit, if only documents, or tests that were run again, differ between the two. The report gives the commits and the result. A test set replay is reported when the detection, the replacement, the restore or the check changed since the last beta.
3. The disk image of `Secretum.app` is built from the release commit, signed and notarised as in step 4. The system owner gives access to his certificate for each build, in the window of macOS. The SHA-256 of the image is given in the release notes.
4. In place of IQ and OQ, the system owner tries the file downloaded from the release page on the reference workstation before the testers are told of it: opening without a visit to System Settings, installation, a document neutralised, checked and restored, uninstallation. If the trial fails, the release is withdrawn.
5. No validation summary report is written. No critical deviation may be open. An open major deviation is named in the release notes, and the decision to publish is the system owner's.
6. The system owner creates the tag `v<version>` with the release page of GitHub, on the release commit, and marks the release as a pre-release. This tag need not be signed. The notes say that the version is not validated and is for fictitious documents only.

## 7. Configuration items

| Item | Identification |
| --- | --- |
| Source code, tests, test set, documents | Git commit, tag for each release |
| Python components | `uv.lock` (versions and hashes), `components.md` (licences) |
| spaCy models (French, English) | Version and SHA-256 in the installer and in each run report (FR-42) |
| Continuous integration | `.github/workflows/`, actions pinned by commit SHA |
| Automatic review | `.github/workflows/pr-review.yml`, model named by the repository variable `GEMINI_MODEL` (default in the workflow) |
| Reference workstation | Model, macOS version, recorded at each IQ |

## Document history

| Version | Date | Changes |
| --- | --- | --- |
| 0.1 | 16 December 2026 | First draft |
| 0.2 | 16 December 2026 | Section 3, step 4: an archived external review is accepted as the independent review |
| 0.3 | 16 December 2026 | Sections 5 and 6: changelog, one version number in `pyproject.toml`, release tags by the system owner only |
| 0.4 | 16 December 2026 | Section 3, steps 6 and 7: the human review record is the merge commit message, drafted by the author with the decision left open (DEV-2026-003); section 6, step 3: the macOS run is an on-demand CI run on the release commit (DEV-2026-004); section 3, step 6: the author updates the draft after each review and hands it to the system owner, ready to copy |
| 0.5 | 16 December 2026 | Section 3, step 6: the draft merge commit message carries `Human review: approved` (decision of the system owner, 16 December 2026, after two merges kept the placeholder); the `Reviewed:` line is left for the reviewer; the draft is withdrawn while a blocking finding is open |
| 0.6 | 17 December 2026 | Section 3, step 4: automatic Gemini comment, advisory, not the independent review; data sent to Google; section 7: the automatic review as a configuration item |
| 0.7 | 28 December 2026 | Section 5: beta versions (`bN`), roadmap kept in 1.x |
| 0.8 | 29 December 2026 | Section 6: `Secretum.app` built, hashed and published with the release (TR-02); section 4 and section 6.1: release of a beta (31 December 2026) |
| 0.9 | 31 December 2026 | Section 3, step 6: the `Reviewed:` line of the draft is filled in beforehand, and confirmed or corrected by the reviewer (decision of the system owner, 31 December 2026, DEV-2026-009) |
| 0.10 | 1 January 2027 | Section 6, step 3: the macOS run of the full suite is made on the reference workstation, the CI job is an addition (decision of the system owner, 31 December 2026, DEV-2026-004); steps 3 to 8: the files are built before IQ and OQ, and the commit tagged differs from the commit tested only by documents; section 6, step 4, and section 6.1: disk image signed and notarised (decision of the system owner, 2 January 2027) |
