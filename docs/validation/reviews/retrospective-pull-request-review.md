# Review record: pull requests merged without a complete review record

Some pull requests of the private repository were merged without a complete human review record, or without an independent review (DEV-2026-003). On 31 December 2026, the system owner decided to review them again before DEV-2026-003 is closed.

*Only the reviewer fills in the review table below. The AI development tool wrote the list of the pull requests and never edits the review table.*

## Pull requests to review

The links show the complete change of each pull request in the public repository. The code of #1 and #2 has changed since, through reviewed pull requests; the review is about the change as it was merged, and about any defect that would still be in `main`.

| Pull request | Subject | Size | What is missing | Read first |
| --- | --- | --- | --- | --- |
| [#1](https://github.com/leclercqfabien/secretum/compare/b6a1807...dba77aa) (dba77aa) | Foundation: command line, network block, FileVault and folder checks, CI | 40 files, 3,109 lines added | No human review record | `src/secretum/netguard.py`, `environment.py`, `host/macos.py`, `config.py` |
| [#2](https://github.com/leclercqfabien/secretum/compare/dba77aa...2a4f599) (2a4f599) | Lists: format, validation, tolerant matching, versions | 11 files, 1,132 lines added | No human review record | `src/secretum/detect/lists.py`, `matching.py`, `normalise.py`, `liststore.py` |
| [#18](https://github.com/leclercqfabien/secretum/compare/728c7f9...a7d02a3) (a7d02a3) | Risk assessment: `runner.py` is a high-priority module | 2 files, 4 lines added | Human review recorded; the independent review was missing and is now in DEV-2026-003 | `docs/validation/risk-assessment.md`, section 4.1 |
| [#36](https://github.com/leclercqfabien/secretum/compare/b1de2bf...56be2cf) (56be2cf) | Draft merge commit message reads `Human review: approved` | 7 files, 22 lines added | `Reviewed:` line empty | `docs/validation/change-control.md`, section 3, step 6; `CLAUDE.md` |
| [#54](https://github.com/leclercqfabien/secretum/compare/3a1b577...06d04a3) (06d04a3) | Automatic advisory Gemini review of pull requests | 4 files, 189 lines added | `Reviewed:` line empty | `.github/workflows/pr-review.yml` (workflow turned off since 18 December 2026) |
| [#67](https://github.com/leclercqfabien/secretum/compare/fff4527...0fae0fc) (0fae0fc) | Test identifiers found in public registers replaced | 9 files, three of them Word files | `Reviewed:` line empty | `docs/validation/deviations/DEV-2026-007.md`, point 4; `expected/protocol-cip.docx.json` |

## Review

| Pull request | What was read | Findings | Decision (approved, or changes requested) | Reviewer | Date |
| --- | --- | --- | --- | --- | --- |
| #1 | | | | | |
| #2 | | | | | |
| #18 | | | | | |
| #36 | | | | | |
| #54 | | | | | |
| #67 | | | | | |
