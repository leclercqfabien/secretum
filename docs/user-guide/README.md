# Secretum user guide

This guide is versioned with the code. It describes the version of Secretum in the same commit.

> **Status: 0.1 beta, not a validated version.** `new-study`, `neutralise`, `check`, `restore` and `purge` are available; `propose` is planned for v1.1 and exits with status 5.

## Notice of use

Secretum shows this notice at every launch, on the standard error, in French when the locale is French and in English otherwise (SRS FR-63).

**English.** Secretum helps detect confidential content and personal data. It guarantees neither completeness nor anonymisation, and it does not replace human review. The user remains responsible for the processing and for every document sent.

**Français.** Secretum aide à détecter les contenus confidentiels et les données personnelles. Il ne garantit ni l'exhaustivité ni l'anonymisation, et il ne remplace pas la relecture humaine. L'utilisateur reste responsable du traitement et de chaque document envoyé.

## Contents

| Guide | Content | Status |
| --- | --- | --- |
| [Command line](command-line.md) | Commands, options, exit statuses, JSON summary | Available |
| [Folders and security checks](configuration.md) | The three folders, configuration, FileVault, permissions, iCloud Drive, network block | Available |
| [Installation](installation.md) | `Secretum.app`, or `scripts/install.sh` in the Terminal, without administrator rights (TR-02; during the beta, macOS asks once for an administrator to allow the application), update and uninstall | Available |
| [Create a study](new-study.md) | Folder, first denylist, participant numbers; a study missing from the list | Available |
| [Neutralise a document](neutralise.md) | In the window of `Secretum.app`: review, Touch ID, result, terms to add to the study | Available |
| [Finder Quick Actions](quick-actions.md) | Right click on a file in the Finder, dialogs and Touch ID | Available |
| Use by an agent | AnythingLLM agent skills | Postponed to v1.1, with the skills |
| [Denylists and allowlists](lists.md) | Format, matching, validation, versions and history | Available |
| [Supported files](formats.md) | Formats, encodings, CSV handling, file names | Available |
| [Detection](detection.md) | What is detected and how, participant pattern, overlaps, limitations | Available |
| [Codes, mapping tables and runs](codes-and-runs.md) | Code syntax and numbering, run IDs, mapping tables | Available |
| [Restore](restore.md) | What is restored, anomalies, report, formats | Available |
| [Run report and log](report-and-log.md) | Run report contents, operations log format | Available |
| [Review file](review-file.md) | Layout of `review.xlsx`, decisions, terms to add, what stops a run | Available |
| [Review the lists](list-review.md) | Reviewing the study denylist when a source document changes (FR-15) | Available |
| [Known limitations](limitations.md) | What Secretum does not detect or guarantee | Available |
