# Secretum

Secretum is a local tool for macOS. It **neutralises** sponsor-confidential content and **pseudonymises** personal data in clinical study documents (Word, Excel, CSV and plain text), so that the resulting copy can be processed outside the controlled environment and then **restored** with the original values.

> **Status: 0.1 beta, not a validated version.** Studies are created, and documents neutralised, reviewed, restored and checked, in the window of `Secretum.app`; the command line and the Quick Actions of the Finder do the same; `propose` is not available yet. The requirements are in [`docs/validation/SRS.md`](docs/validation/SRS.md) and the user guide in [`docs/user-guide/`](docs/user-guide/). Version 1.0 is planned for March 2027.

## Principles

- **Local only.** No outbound network access at run time, no telemetry, no automatic updates.
- **The model never decides.** Models may suggest terms; replacement, restore and checks are deterministic code, and every denylist term is validated by a person.
- **Original values stay in the data folder.** Original values never appear in logs, reports or error messages. Mapping tables and denylists are confidential documents, kept outside the repository and protected by FileVault and folder permissions.
- **Pseudonymisation, not anonymisation.** Secretum is reversible by design and does not claim to anonymise data.

## Notice of use

**English.** Secretum helps detect confidential content and personal data. It guarantees neither completeness nor anonymisation, and it does not replace human review. The user remains responsible for the processing and for every document sent.

**Français.** Secretum aide à détecter les contenus confidentiels et les données personnelles. Il ne garantit ni l'exhaustivité ni l'anonymisation, et il ne remplace pas la relecture humaine. L'utilisateur reste responsable du traitement et de chaque document envoyé.

## No real data

This repository contains **only fictitious data**: the test set in [`tests/fixtures/`](tests/fixtures/), with one folder per fictitious study. Never commit a real study document, list, mapping table or log. Please report any file that looks real.

## Validation

Secretum is developed with a versioned software validation package in [`docs/validation/`](docs/validation/): requirements (SRS), traceability matrix, and, later, the validation master plan, risk assessment and test reports.

## Licence

Copyright (c) Fabien Leclercq.

Licensed under the [European Union Public Licence v. 1.2](LICENSE) (EUPL-1.2).
