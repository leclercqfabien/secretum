# Secretum: Validation Master Plan (VMP)

| Item | Value |
| --- | --- |
| Document | `docs/validation/VMP.md` |
| Version | 0.12, draft for review |
| Date | 31 December 2026 |
| Author | Fabien Leclercq, with Claude (AI development tool, section 6) |
| Status | Not approved. To be approved together with the SRS |
| System | Secretum v1.0 (planned 26 March 2027), preceded by the 0.1 beta |

## 1. Purpose and scope

This plan states how Secretum is validated: what is in scope, the regulatory basis, the risk-based strategy, the roles, the deliverables and the acceptance criteria. It covers Secretum v1.0 as specified in `SRS.md`. Later releases update this plan.

The validation qualifies Secretum **on the fictitious STUDY-99 test set, in the reference environment** (FR-66). It does not show that the tool finds every confidential element in every real document: detection assists a human review, which remains required (FR-63). Each user organisation completes the qualification in its own environment (section 8.3).

Out of scope: the external AI services that receive the neutralised files; AnythingLLM and Ollama themselves (qualified with the local AI harness, form FQ-HARNAIS-001); the user's decision to send a file.

## 2. System description and GxP assessment

### 2.1 Description

Secretum is a local command-line tool for macOS. It neutralises sponsor-confidential content (level C2), pseudonymises personal data (level C3), checks a file before it leaves the controlled environment, and restores the original values into text returned from outside. Details are in `SRS.md`, sections 1 and 2.

### 2.2 Regulatory basis

| Reference | Use in this plan |
| --- | --- |
| ICH E6(R3), Good Clinical Practice: principles, and Annex 1 on data governance and computerised systems | Validation proportionate to risk and fitness for intended use; security, confidentiality, traceability of operations |
| EMA, Guideline on computerised systems and electronic data in clinical trials (EMA/INS/GCP/112288/2023) | Expectations for validation documentation, change control, audit trail and security |
| ISPE GAMP 5, second edition (2022), and FDA guidance on Computer Software Assurance (CSA, 2025) | Lifecycle, software category, critical thinking, risk-based depth of testing, use of unscripted testing where risk is low |
| EudraLex Volume 4, Annex 11, and 21 CFR Part 11 | Assessed in section 2.4; principles applied where relevant |
| GDPR (Regulation (EU) 2016/679), Articles 4(5), 25 and 32 | Pseudonymisation, data protection by design, security of processing |

### 2.3 GxP impact

Secretum is **not a system of record** for trial data: it does not create, hold, approve or submit trial records. It processes copies of documents. Its outputs are read by a person before any use. It has nevertheless an indirect GxP impact:

- **Confidentiality.** A missed detection sends sponsor-confidential content or personal data to an external service (participant protection, sponsor agreements, GDPR).
- **Data integrity.** A wrong restore can put a wrong site, investigator or participant identifier into a document that later becomes part of the trial master file.

Secretum is therefore **GxP-relevant, with a high impact on confidentiality and a medium impact on data integrity**. It is validated with a risk-based approach, at a depth set by `risk-assessment.md`.

### 2.4 Applicability of 21 CFR Part 11 and Annex 11

Part 11 applies to electronic records required by predicate rules, and to electronic signatures applied to them. Secretum does not maintain such records and applies no electronic signature: Part 11 **does not apply**. Annex 11 applies to computerised systems used as part of GMP activities; it is used here as a **reference for good practice**, not as a binding requirement.

The following principles are applied all the same, because they protect the reliability of the tool's own operations:

| Principle | Application in Secretum |
| --- | --- |
| Validation proportionate to risk | This plan and `risk-assessment.md` |
| Audit trail of operations | Run log (FR-43): runs, checks, list validations, overrides, restores, purges, with user and time, without original values |
| Access control and user presence | Human-only operations with Touch ID or session password (SR-06, SR-07) |
| Data integrity of the mapping tables | SHA-256 recorded and verified before restore (SR-01) |
| Change control and configuration management | Section 9 and `change-control.md` |
| Periodic review | Section 10 |

User presence (SR-06) is a security control. It is **not** an electronic signature within the meaning of Part 11.

### 2.5 Software category

Secretum is bespoke software: **GAMP 5 category 5**. Its components (Python, Presidio, spaCy, python-docx, openpyxl) are category 1 (infrastructure) or category 3 (non-configured libraries). They are verified through the tests of the functions that use them, and their versions are pinned (SR-09, `components.md`).

## 3. Validation strategy

### 3.1 Risk-based approach

The depth of verification follows the priority of each risk in `risk-assessment.md`:

| Risk priority | Verification required |
| --- | --- |
| **High** | Automated tests on STUDY-99 traps (scripted, T); independent acceptance tests written from the SRS (section 6.3); 100 % branch coverage of the modules concerned; mutation testing of those modules (section 7.2); demonstration on the reference workstation where the SRS asks for D |
| **Medium** | Automated tests (T); coverage within the global threshold; demonstration where the SRS asks for D |
| **Low** | Automated tests where practical; otherwise inspection (I) or unscripted exploratory testing, recorded briefly (CSA) |

### 3.2 Test levels

| Level | Content | Where |
| --- | --- | --- |
| Unit and integration tests | Written with the code, run in continuous integration at every change | `tests/unit/`, `tests/integration/` |
| Acceptance tests | Written independently from the SRS and the STUDY-99 ground truth, without reading the implementation (section 6.3) | `tests/acceptance/` |
| Test set replay | Full STUDY-99 replay at every change of version of Secretum, a component, a model or a common list; dated results kept (TR-11) | `docs/validation/test-reports/` |
| Installation qualification (IQ) | Installation on the reference workstation, scripted checks (section 8.1) | `test-protocols/IQ-001.md` |
| Operational qualification (OQ) | Full automated suite and test set replay on the reference workstation, plus demonstrations (section 8.2) | `test-protocols/OQ-001.md` |
| Performance qualification (PQ) | Use in the user's real environment, on authorised documents (section 8.3) | User's own records, outside the repository |

### 3.3 Test data

Only the fictitious test set is used in the repository (TR-06, TR-10), with one folder per study: STUDY-99, ORTOLAN, CALANQUE and MARJOLAINE. Its ground truth (`tests/fixtures/*/expected/` and `tests/fixtures/*/companion/expected/`) is the reference for detection and replacement. Because the generator and the ground truth were written with the AI development tool, the ground truth shall be **reviewed and approved by a person** before OQ, using `reviews/study99-ground-truth-review.md`. Every later change to the ground truth requires the same review, and a run of the independent acceptance tests (`tests/acceptance/`), which use it as their oracle.

## 4. Roles and responsibilities

| Role | Holder | Responsibilities |
| --- | --- | --- |
| System owner, process owner | Fabien Leclercq | Intended use, requirements, risk acceptance, release decision |
| Developer | Claude (AI development tool), under the direction of Fabien Leclercq | Code, tests, documentation drafts, following `CLAUDE.md` |
| Independent reviewer (automated) | A separate Claude session, without the author session's context | Independent code review of each pull request; independent acceptance tests (section 6) |
| Human reviewer and approver | Fabien Leclercq | Review of each pull request (section 9), review of the ground truth, approval of the validation documents |
| Quality assurance | To be appointed before release to clients (section 6.4) | Review of the validation summary report |

## 5. Deliverables

| Deliverable | File | Status on 01/01/2027 |
| --- | --- | --- |
| User requirements | Requirements specification v0.4 (French), outside the repository | Draft |
| Software requirements specification | `SRS.md` | Draft v0.11 |
| Validation master plan | `VMP.md` (this document) | Draft v0.12 |
| Risk assessment | `risk-assessment.md` | Draft v0.16 |
| Traceability matrix | `traceability.csv`, checked by `tests/unit/test_traceability.py` | In use |
| Component list | `components.md` | In use |
| Change control and release procedure | `change-control.md` | Draft v0.10 |
| Test protocols | `test-protocols/` | `IQ-001.md` and `OQ-001.md`, drafts v0.1 |
| Test reports and test set replays | `test-reports/` | Development and beta reports; `2026-12-31_v1.0-readiness.md` lists what remains before v1.0 |
| Deviations | `deviations/` | DEV-2026-004, 012 and 013 open; 001 to 003 and 005 to 011 closed |
| Review records | `reviews/` (ground truth); merge commit messages on `main` (pull requests) | Ground truth: approvals recorded since 16/12/2026, each change reviewed again; pull requests: every merge, with the gaps of DEV-2026-003 and 009 |
| Validation summary report | `test-reports/VSR-<version>.md` | At release; model in `VSR-TEMPLATE.md` |
| User guide | `docs/user-guide/` | In progress |

Design is recorded in the code, its docstrings and the pull requests. A separate design specification is not required for a tool of this size; the SRS, the code review and the tests cover the design (GAMP 5 scaling).

## 6. Software developed with an AI tool

### 6.1 Principle

Most of the code, tests and documents of Secretum are written by an AI development tool (Claude, Anthropic), under the direction of one person who is also the only human reviewer. The tool is a **development tool**, like a compiler or a code generator: it has no approval authority. The main risk is a **common-mode error**: the same tool writes the code, its tests and the test oracle, so that a misunderstanding of a requirement passes all the tests (risk R-30).

### 6.2 Controls

1. **Rules of conduct.** `CLAUDE.md` binds every AI session: no real data, the model never decides, no network, no original value outside the data root, traceability, no relaxed test.
2. **Recorded authorship.** Every commit written by the tool carries a `Co-Authored-By` line naming the model, and a link to the session. Every pull request and comment it posts ends with a "Generated by Claude Code" footer.
3. **No approval by the tool.** The tool never merges a pull request, never approves one, never writes the human review record, never edits the ground truth review record and never changes the status of a validation document to "Approved".
4. **Independent acceptance tests.** For each v1.0 requirement verified by T, acceptance tests are written in `tests/acceptance/` by a separate session that reads only the SRS, the STUDY-99 ground truth and the public command-line interface, never the implementation. The session that writes the implementation does not change these tests. This is the double programming of FQ-HARNAIS-001, layer 2.
5. **Independent code review.** Each pull request receives a review that does not share the author session's context, before the human review. Two channels are accepted: a separate Claude session (for example the `code-review` command) that posts its findings as a pull request comment, or an external reviewer (another model, such as Gemini, or a person) whose review the system owner passes on and which is archived as a pull request comment titled `External review (<reviewer>)`. The author answers each finding in either case.
6. **Strength of the tests.** Mutation testing of the high-priority modules shows that the tests detect injected faults (section 7.2). Property-based tests check invariants (for example: restore of a neutralised text gives back the original text).
7. **Human review.** Fabien Leclercq reviews each pull request with the checklist of the pull request template, and records the review (section 9.2).
8. **Human review of the oracle.** The STUDY-99 ground truth is reviewed and approved by a person (section 3.3).

### 6.3 Attributability on GitHub

The AI tool acts on GitHub through Fabien Leclercq's own account. GitHub therefore shows the same account for actions of the tool and actions of the person, and the author of a pull request cannot approve it. Attribution relies on: the footer on everything the tool posts; the rule that the tool never merges or approves; and the human review record, the merge commit message, whose decision only the person writes (section 9.2). This limitation is accepted for v1.0. A separate GitHub identity for the tool would remove it.

### 6.4 Segregation of duties

One person holds the roles of owner, reviewer and approver. Controls 4 to 8 compensate in part. Before Secretum is delivered to clients, the validation summary report shall be reviewed by a person independent of the development (sponsor quality assurance, a client's quality assurance, or a consultant).

## 7. Acceptance criteria

### 7.1 Functional criteria (SRS section 7)

| Criterion | Threshold |
| --- | --- |
| Denylist terms replaced, STUDY-99 | 100 % |
| Known-format identifiers (FR-01 a, FR-02, FR-67, FR-68) replaced, STUDY-99 | 100 % |
| Exact restore, STUDY-99 | 100 % |
| Alert on deliberately altered codes | 100 % |
| Names and dates in free text of documents (Word, Excel, text, Markdown), before human review | ≥ 90 % in v1.0, ≥ 95 % in v1.1 |
| Names (persons, investigators, places) and dates in the documents of a new study, read with empty lists, in French and in English (TR-17), before human review | ≥ 90 % for each document; known formats of FR-01 and FR-89 100 % (the national telephone numbers and the postcodes of other countries were outside the criterion during the 0.1 beta, decision of Fabien Leclercq of 30/12/2026, DEV-2026-008); no name or place outside the expected values proposed without a decision |
| Names and dates in free text of documents, after human review | 100 % |
| Names and dates in cells of structured listings (CSV), before human review, reported separately from documents | ≥ 90 % in v1.0, ≥ 95 % in v1.1 |
| Original values in logs, reports, messages, temporary files | None |
| Outbound network connection at run time, other than SR-08 exceptions | None |

The 90 % threshold for v1.0 was confirmed by Fabien Leclercq on 16 December 2026, after the first measurement on STUDY-99 (`test-reports/2026-12-16_study99-detection.md`; deviation DEV-2026-001, closed). Names and dates in cells of structured listings, which carry no context, are reported separately from those in documents, and the same threshold applies to both: Fabien Leclercq chose to correct the detection rather than narrow the criterion (name columns, SRS FR-71; replay `test-reports/2026-12-16_study99-detection-replay.md`). The 95 % threshold for v1.1 is confirmed or adjusted after the first v1.1 measurement.

### 7.2 Engineering criteria

*Proposed values, to be confirmed after the first measurement.*

| Criterion | Threshold |
| --- | --- |
| Automated tests | All pass. On Linux: Python 3.12 and 3.13 (CI, every pull request and every push to `main`). On macOS: only the version of Python that `Secretum.app` installs (3.13), on the reference workstation, on the tested commit (OQ, and `change-control.md` section 6, step 3); the CI job on macOS is an addition when GitHub assigns a runner. Failures expected for functions of a later release are named in the report |
| Static checks | `ruff check`, `ruff format --check` and `mypy --strict` pass |
| Branch coverage, whole package | ≥ 90 % |
| Branch coverage, high-priority modules (`risk-assessment.md`, section 4.1) | 100 %, or each uncovered branch justified in the test report |
| Mutation score, high-priority modules (`risk-assessment.md`, section 4.1) | ≥ 90 % of mutants killed; each surviving mutant analysed in the test report |
| Traceability | Every v1.0 requirement verified by T has at least one test, and at least one acceptance test; no v1.0 requirement "not tested" at release |
| Independence of the check | Enforced automatically: the check module does not import the replacement module (FR-41 b) |
| Dependencies | No known vulnerability without an analysis; every component listed in `components.md` with a compatible licence |
| Deviations | No open critical or major deviation at release |
| Reviews | Every merged pull request has an independent review (separate-session comment or archived `External review` comment, control 5) and a human review record |

### 7.3 Release decision

Secretum v1.0 may be released when all criteria of 7.1 and 7.2 are met or each exception is covered by an approved deviation, IQ and OQ are executed and passed, and the validation summary report is approved.

## 8. Qualification

### 8.1 Installation qualification (IQ)

On the reference workstation (TR-01), following `test-protocols/IQ-001.md`: macOS 27 and Apple silicon; FileVault enabled; installation without administrator rights (TR-02); hashes of the lock file and of the spaCy model verified (SR-09); `secretum --version`; data root mode 0700 (SR-02); Quick Actions present; automatic updates off. v1.0 is qualified on macOS 27 only; the trials of the beta on macOS 26 are not a qualification (TR-01). Repeated after each major macOS update and each Secretum release.

### 8.2 Operational qualification (OQ)

On the reference workstation, following `test-protocols/OQ-001.md`: the full automated suite (unit, integration, acceptance); the STUDY-99 replay with the acceptance criteria of section 7.1; the demonstrations required by the SRS (D): Touch ID on human-only operations (SR-06), including, by hand with the real macOS authentication, the acceptance cases that the automated run skips on macOS because they need the person (marked `needs_emulated_person` in `tests/acceptance/`: both steps of `neutralise` on every STUDY-99 file, review decisions, cancelled authentication, override, purge, restore, network witness, performance), Quick Actions (FR-44), absence of outbound connections with the network monitored (SR-08), performance (TR-03).

### 8.3 Performance qualification (PQ) and user organisations

The PQ is performed by each user organisation in its own environment, on documents it is authorised to use, under its own procedures. Its records stay outside the repository (TR-06). Secretum supplies: the IQ and OQ protocols, the automated OQ suite, the STUDY-99 test set, the validation summary report and the user guide, so that a user organisation can repeat IQ and OQ and focus its PQ on its own documents.

Before v1.0, the 0.1 beta is tried by beta testers in their own environment, as a first PQ (decision of Fabien Leclercq, 18 December 2026). The beta is not a validated version; the findings of the testers, without any value from their documents, are handled as anomalies before v1.0.

## 9. Change control and configuration management

Summarised here; detailed in `change-control.md`.

- Every change goes through a pull request that follows the template in `.github/pull_request_template.md`: requirements affected, risk impact, requalification needed.
- **9.2 Human review record.** Fabien Leclercq records his review in the merge commit message: it starts with `Human review: approved`, gives the change class and states what was reviewed (`change-control.md`, section 3, step 6). The message is prepared for him in full, the `Reviewed:` line included (decision of Fabien Leclercq, 31/12/2026); he confirms or corrects this line before he merges, so that it says what was really read. The decision is his act of merging with this message, and only he merges.
- Behaviour changes update together the SRS, the tests, the traceability matrix and the user guide (`CLAUDE.md`).
- Versions are numbered as described in `change-control.md`; every release is a signed, annotated git tag, with its test report and the SHA-256 of the built package. A beta, which is not a validated version, follows the lighter release of `change-control.md`, section 6.1.
- Components and models are pinned (SR-09); a change of version triggers the test set replay (TR-11).

## 10. Deviations and periodic review

- A deviation is any result that does not meet a protocol, an acceptance criterion or a procedure. It is recorded in `deviations/` using the template, classified (critical, major, minor), analysed and closed. A test or threshold is never relaxed to pass (SRS section 7).
- Anomalies found outside a formal test execution are tracked as GitHub issues with the label `anomaly`, and become deviations if found during qualification.
- The validated state is reviewed every year, and after any major change of macOS, Python or a component: open deviations, anomalies, changes since the last release, adequacy of the test set.

## 11. Approval

| Role | Name | Date | Decision |
| --- | --- | --- | --- |
| System owner and approver | Fabien Leclercq | | |
| Independent quality reviewer (before client release) | | | |

## Document history

| Version | Date | Changes |
| --- | --- | --- |
| 0.1 | 16 December 2026 | First draft |
| 0.2 | 16 December 2026 | Section 7.1: free-text threshold confirmed after the first measurement, scope limited to documents; structured listings measured separately |
| 0.3 | 16 December 2026 | External review (Gemini): section 5 versions corrected; section 6.2, control 5, and section 7.2 accept an archived external review as the independent review |
| 0.4 | 16 December 2026 | Section 7.1 aligned with SRS 0.5.4 section 7: the 90 % threshold also applies to structured listings, reported separately (DEV-2026-001 closed by correction, FR-71) |
| 0.5 | 16 December 2026 | Sections 6.3 and 9.2: the human review record is the merge commit message (DEV-2026-003); section 5 statuses brought up to date; section 7: where the macOS test run comes from (DEV-2026-004) |
| 0.6 | 16 December 2026 | Section 9.2: the draft merge commit message already reads `Human review: approved` (change-control 0.5); section 6.1: the common-mode risk is R-30 (was wrongly R-18) |
| 0.7 | 17 December 2026 | Section 3.3: a change of the ground truth is followed by a run of the acceptance tests; section 8.2: the acceptance cases that need the person's macOS authentication are run by hand in OQ (independent review of PR #43) |
| 0.8 | 17 December 2026 | Section 5: change control is at draft 0.6 (automatic, advisory Gemini review); version 0.7 is taken by the acceptance tests pull request |
| 0.9 | 28 December 2026 | Section 3.3: one folder per study in the test set; section 8.3: 0.1 beta tried by beta testers before v1.0 |
| 0.10 | 30 December 2026 | Section 7.1: criterion on a new study, in French and in English, added after the trial of an English protocol (SRS TR-17); proposed by the author, to be confirmed by the review of the pull request; the same day, known formats limited to those of FR-01 (DEV-2026-008); section 9: release of a beta (31 December 2026) |
| 0.11 | 31 December 2026 | Section 7.1: the formats of FR-89 enter the criterion on a new study; section 9.2: the whole merge commit message is prepared, the `Reviewed:` line included (DEV-2026-009) |
| 0.12 | 1 January 2027 | Section 7.2: the macOS run of the full suite is made on the reference workstation (decision of Fabien Leclercq, 31 December 2026, DEV-2026-004); section 5 statuses brought up to date; section 8.1: qualification on macOS 27 (TR-01, decision of Fabien Leclercq, 1 January 2027); section 3.3: the ground truth of the companion documents is under the same human review (2 January 2027, DEV-2026-012) |
