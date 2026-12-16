# Changelog

All notable changes to Secretum are listed here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow semantic versioning as described in `docs/validation/change-control.md`, section 5.

Each pull request that changes behaviour, a component or the validation package adds a line under **Unreleased**, with the requirements it covers. At a release, the lines under Unreleased move to a new section for the version, dated (ISO 8601), and an empty Unreleased heading stays at the top.

Only a version with a signed tag and an approved validation summary report is a validated version.

## [Unreleased]

### Added

- Foundation: `secretum` command line, notice of use (FR-63), run-time network block (SR-08), FileVault and folder checks (SR-02, SR-03), configuration (TR-08), continuous integration (TR-07).
- Denylists and allowlists: format, validation, tolerant matching, versions and history (FR-03, FR-05, FR-06, FR-10, FR-11, FR-16, FR-17).
- Validation package: SRS, traceability matrix, component list, Validation Master Plan, risk assessment, change control and release procedure, templates for deviations, test protocols, test reports and reviews.
- Version control: this changelog, a single version number set in `pyproject.toml` and checked by `tests/unit/test_version.py`, release rules (change-control.md, sections 5 and 6).

## [0.0.1] - 2026-12-16

### Added

- Initial repository: licence (EUPL-1.2), README, project layout, draft SRS and the fictitious STUDY-99 test set. Not released.
