# Test report 2026-12-30: labels of the documents and first terms of a study (FR-83, FR-84, TR-17)

*A report never contains an original value. The values below come from the fictitious studies of the test set (STUDY-99, ORTOLAN, CALANQUE, MARJOLAINE).*

| Item | Value |
| --- | --- |
| Date of execution | 30 December 2026 |
| Executed by | Claude (AI development tool), for review by Fabien Leclercq |
| Protocol | Test set replay (TR-11), measurement on a new study (TR-17) and of the terms proposed at the creation of a study (FR-84) |
| Secretum version and commit | Detection rules of the first commits of this pull request, frozen before MARJOLAINE was opened |
| Reason | Major change of the detection: rules of FR-83, FR-74 completed, FR-84 added |
| Environment | Linux development container (not the reference workstation) |

## Results

| Criterion (VMP section 7) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| STUDY-99, terms of the denylist | 100 % | 100 % (200 of 200) | yes |
| STUDY-99, identifiers | 100 % | 100 % (141 of 141) | yes |
| STUDY-99, names, places and dates in text | 90 % | 99.3 % (148 of 149) | yes |
| STUDY-99, names, places and dates in listings | 90 % | 100 % (338 of 338) | yes |
| New study with empty lists, names, places and dates, each document | 90 % | reached in each document; 97.0 % (131 of 135) for MARJOLAINE | yes |
| New study with empty lists, known formats | 100 % | 100 % for ORTOLAN, CALANQUE and STUDY-99; **MARJOLAINE: 38 of 44**, three national telephone numbers and three postcodes of other countries missed | **no** as measured; yes (38 of 38) with the criterion limited afterwards to the formats of FR-01 by Fabien Leclercq, [DEV-2026-008](../deviations/DEV-2026-008.md) |
| New study with empty lists, false names or places replaced without a decision | 0 | 0 | yes |

## MARJOLAINE: how it was measured

MARJOLAINE is a complete protocol under the headings of the ICH M11 template. A separate session wrote it without reading the detection code, its word lists or its results. The rules were frozen before this session opened the document. The figures below are those of the first measurement, and no rule was changed after it. One general rule was then added at the request of Fabien Leclercq, who asked to keep country names in the whole of Secretum (FR-77, "Lyon" replaced in "Lyon, France"): measured again, every figure below is the same. The independent review of the pull request then led to one more change, not drawn from this document: the words beside a listed hospital need a decision of their own. The figures of MARJOLAINE are again the same; ORTOLAN with empty lists has one more row to decide (51 instead of 50). It is therefore the fairest figure of the test set; the figures of ORTOLAN and CALANQUE are optimistic, because the rules of FR-83 and FR-84 were tuned on them.

What it shows:

- With the lists of the study, every name of the sponsor, the products, the study, the sites and the service providers is replaced.
- **Terms proposed at the creation of the study: 34 of 37.** Missed: the contract research organisation, one vendor and one person (Osbert May: a surname that is also a common word). The person who creates the study must add them.
- Of the 10 false rows with the lists, most are scientific terms (Achilles, Tophi, Neutrophil, Haemoglobin). Each needs a decision; none is replaced alone.
- Addresses, national telephone numbers and postcodes of other countries are not found: the rules know the French formats, and telephone numbers with an international prefix (FR-01).

Improvements drawn from this document belong to a later change. MARJOLAINE will then no longer measure the rules fairly, and another document will be needed.

## First trial of the window on the reference Mac

Trial by Fabien Leclercq on 30 December 2026, commit 7bda1d4, before the merge: **failed**. `Secretum.app` closed as soon as it opened. The version of Secretum installed was older than the window, so the application went from the studies to the installation screen; that screen waited for the FileVault check on the main thread, which ran the event loop in the middle of the update of the view, and macOS stopped the application (three identical crash reports, `Installer.init` to `waitUntilExit`). Nothing was installed or written.

Corrected: no program is waited for on the main thread, and the wait no longer runs the event loop. The CI only compiled the window until then; `integrations/macos/app/check-window.sh` now opens it with Secretum absent, older, refusing and answering, and fails if it closes. Run on the reference Mac, in empty home folders:

| State | 7bda1d4 (build 434) | fc6fad5 (build 435) |
| --- | --- | --- |
| Secretum absent | ok | ok |
| Older version | **closed with status 134** | ok |
| Request refused | ok | ok |
| List of studies | ok | ok |

"ok" says that the application still runs after 8 seconds, not what the window shows.

Second trial by Fabien Leclercq on the reference Mac, 30 December 2026, build 435 (fc6fad5): the installation and the creation of a study **passed**. Completing a study and "New study…" from the Finder were not reported on when this report was written; Fabien Leclercq then reported that both **passed** on the same build (addition of 30 December 2026, 21:02 UTC).

Trial of the review window (pull request #8, FR-87, FR-88) by Fabien Leclercq on the reference Mac, 31 December 2026, build 441 (ef434e8), with the fictitious ORTOLAN protocol: reported as **passed** as a whole, without a result step by step. Steps asked for: installation over the earlier version, decisions with undo, a term added from the text, "Finish later" then "Resume", application with Touch ID, completion of the lists, and Neutralise from the Finder. Requests made during the trial: change the family of a value already found, open the Finder on the exported file, keep the word "SIRET" in clear text.

## First terms of a study (FR-84)

| Document | Lines | Ticked | Terms of the list in the document | Missed | In another family | Not ticked |
| --- | --- | --- | --- | --- | --- | --- |
| calanque/protocol-synopsis-en.docx | 43 | 35 | 21 | none | Tessellis | Tessellis |
| ortolan/protocol-cip.docx | 60 | 54 | 28 | none | Castelrive Clinical Research | LORIOT |
| study99/protocol-synopsis.docx | 37 | 32 | 22 | none | none | none |
| marjolaine/protocol-ich-m11.docx | 87 | 62 | 37 | Quillmere Clinical Research, Hartsmoor Logistics, Osbert May | Ostervliet Bioanalysis, Corentin Malaterne, Hermeline Rivière, Matthias Sonnleitner-Voss | none |

"In another family": the term is proposed, but the study list gives it another category; the person moves it. The ORTOLAN list was written before the code `CRO` existed. "Not ticked": the line is shown, and the person must tick it.

## Detection measurement on a new study

| Document | Language | Rows | To decide | False rows | Automatic false rows |
| --- | --- | --- | --- | --- | --- |
| calanque/protocol-synopsis-en.docx, empty lists | en | 61 | 33 | 2 | 0 |
| calanque/protocol-synopsis-en.docx, lists of the study | en | 61 | 13 | 1 | 0 |
| ortolan/protocol-cip.docx, empty lists | en | 136 | 51 | 3 | 0 |
| ortolan/protocol-cip.docx, lists of the study | en | 137 | 25 | 1 | 0 |
| study99/protocol-synopsis.docx, empty lists | fr | 49 | 30 | 6 | 1 |
| study99/protocol-synopsis.docx, lists of the study | fr | 45 | 4 | 1 | 1 |
| marjolaine/protocol-ich-m11.docx, empty lists | en | 156 | 78 | 11 | 0 |
| marjolaine/protocol-ich-m11.docx, lists of the study | en | 158 | 44 | 10 | 0 |

### calanque/protocol-synopsis-en.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 2 | 1 | 50.0 % |
| CRO | 5 | 5 | 100.0 % |
| DATE | 9 | 9 | 100.0 % |
| EMAIL | 4 | 4 | 100.0 % |
| INVESTIGATOR | 9 | 8 | 88.9 % |
| LOCATION | 13 | 13 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 17 | 16 | 94.1 % |
| PHONE | 4 | 4 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 7 | 0 | 0.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 6 | 6 | 100.0 % |
| STUDY | 7 | 0 | 0.0 % |
| VENDOR | 5 | 4 | 80.0 % |

Missed: 17 Fennel Street (ADDRESS, 1 / 1), Dr Benkerrou (INVESTIGATOR, 1 / 1), Ingeborg Stavnes (PERSON, 1 / 1), ORV-5120 (PRODUCT, 3 / 3), nerulafant (PRODUCT, 4 / 4), 2027-509876-14-00 (STUDY, 1 / 1), CALANQUE (STUDY, 1 / 1), GOELAND (STUDY, 1 / 1), ORV-5120-202 (STUDY, 1 / 1), ORV-5120-304 (STUDY, 3 / 3), Tessellis (VENDOR, 1 / 2).

False rows: Route (LOCATION), Bonferroni (PERSON).

### calanque/protocol-synopsis-en.docx, lists of the study

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 2 | 1 | 50.0 % |
| CRO | 5 | 5 | 100.0 % |
| DATE | 9 | 9 | 100.0 % |
| EMAIL | 4 | 4 | 100.0 % |
| INVESTIGATOR | 9 | 9 | 100.0 % |
| LOCATION | 13 | 13 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 17 | 16 | 94.1 % |
| PHONE | 4 | 4 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 7 | 7 | 100.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 6 | 6 | 100.0 % |
| STUDY | 7 | 7 | 100.0 % |
| VENDOR | 5 | 5 | 100.0 % |

Missed: 17 Fennel Street (ADDRESS, 1 / 1), Ingeborg Stavnes (PERSON, 1 / 1).

False rows: Route (LOCATION).

### ortolan/protocol-cip.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 11 | 11 | 100.0 % |
| DATE | 28 | 28 | 100.0 % |
| EMAIL | 15 | 15 | 100.0 % |
| ID | 3 | 3 | 100.0 % |
| INITIALS | 4 | 4 | 100.0 % |
| INVESTIGATOR | 30 | 29 | 96.7 % |
| LOCATION | 21 | 21 | 100.0 % |
| PATIENT | 5 | 5 | 100.0 % |
| PERSON | 43 | 43 | 100.0 % |
| PHONE | 17 | 17 | 100.0 % |
| POSTCODE | 11 | 11 | 100.0 % |
| PRODUCT | 33 | 0 | 0.0 % |
| SITE | 21 | 21 | 100.0 % |
| SPONSOR | 16 | 16 | 100.0 % |
| STUDY | 22 | 4 | 18.2 % |
| TERM | 19 | 16 | 84.2 % |

Missed: Pr Quintaval (INVESTIGATOR, 1 / 1), MICTEO (PRODUCT, 8 / 8), PLV-TS4 (PRODUCT, 7 / 7), SURALINK (PRODUCT, 3 / 3), TIBRAVIA (PRODUCT, 15 / 15), 2027-A00418-52 (STUDY, 2 / 2), ORTOLAN (STUDY, 7 / 7), PLV-TS3-101 (STUDY, 3 / 3), PLV-TS4-301 (STUDY, 6 / 6), LORIOT (TERM, 3 / 4).

False rows: Foley (PERSON), MedDRA (PERSON), Finer (PERSON).

### ortolan/protocol-cip.docx, lists of the study

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 11 | 11 | 100.0 % |
| DATE | 28 | 28 | 100.0 % |
| EMAIL | 15 | 15 | 100.0 % |
| ID | 3 | 3 | 100.0 % |
| INITIALS | 4 | 4 | 100.0 % |
| INVESTIGATOR | 30 | 30 | 100.0 % |
| LOCATION | 21 | 21 | 100.0 % |
| PATIENT | 5 | 5 | 100.0 % |
| PERSON | 43 | 43 | 100.0 % |
| PHONE | 17 | 17 | 100.0 % |
| POSTCODE | 11 | 11 | 100.0 % |
| PRODUCT | 33 | 33 | 100.0 % |
| SITE | 21 | 21 | 100.0 % |
| SPONSOR | 16 | 16 | 100.0 % |
| STUDY | 22 | 22 | 100.0 % |
| TERM | 19 | 19 | 100.0 % |

Missed: none.

False rows: Finer (PERSON).

### study99/protocol-synopsis.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 8 | 8 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 12 | 12 | 100.0 % |
| LOCATION | 8 | 8 | 100.0 % |
| PERSON | 4 | 4 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 5 | 0 | 0.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 14 | 14 | 100.0 % |
| STUDY | 5 | 0 | 0.0 % |

Missed: VLM-2817 (PRODUCT, 2 / 2), tirvoplatide (PRODUCT, 3 / 3), 2026-512345-21-00 (STUDY, 1 / 1), PERSÉE (STUDY, 1 / 1), VLM-2817-202 (STUDY, 3 / 3).

False rows: 18 rue des Ateliers (ADDRESS, automatic), ICFEp (LOCATION), Babinski (PERSON), Borg (LOCATION), Rankin (PERSON), Parkinson (PERSON).

### study99/protocol-synopsis.docx, lists of the study

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 8 | 8 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 12 | 12 | 100.0 % |
| LOCATION | 8 | 8 | 100.0 % |
| PERSON | 4 | 4 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 5 | 5 | 100.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 14 | 14 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |

Missed: none.

False rows: 18 rue des Ateliers (ADDRESS, automatic).

### marjolaine/protocol-ich-m11.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 11 | 8 | 72.7 % |
| CRO | 10 | 2 | 20.0 % |
| DATE | 39 | 39 | 100.0 % |
| EMAIL | 17 | 17 | 100.0 % |
| INVESTIGATOR | 27 | 26 | 96.3 % |
| LOCATION | 32 | 29 | 90.6 % |
| PATIENT | 3 | 3 | 100.0 % |
| PERSON | 37 | 37 | 100.0 % |
| PHONE | 15 | 12 | 80.0 % |
| POSTCODE | 9 | 6 | 66.7 % |
| PRODUCT | 42 | 0 | 0.0 % |
| SITE | 9 | 9 | 100.0 % |
| SPONSOR | 16 | 15 | 93.8 % |
| STUDY | 29 | 5 | 17.2 % |
| VENDOR | 15 | 9 | 60.0 % |

Missed: 71 Larkspur Road (ADDRESS, 1 / 1), Kaaiweg 57 (ADDRESS, 1 / 1), Lindenkamp 162 (ADDRESS, 1 / 1), Quillmere (CRO, 4 / 6), Quillmere Clinical Research (CRO, 2 / 2), Quillmere Clinical Research Ltd (CRO, 2 / 2), Versepuech A (INVESTIGATOR, 1 / 1), Aarhus (LOCATION, 2 / 2), Namur (LOCATION, 1 / 2), 030 23125 736 (PHONE, 1 / 1), 07700 900 264 (PHONE, 1 / 1), 07700 900 831 (PHONE, 1 / 1), 2018 (POSTCODE, 1 / 1), 5004 (POSTCODE, 1 / 1), 8210 (POSTCODE, 1 / 1), DVH-417 (PRODUCT, 3 / 3), OLVIPEN (PRODUCT, 6 / 6), Talorsetide (PRODUCT, 9 / 9), talorsetide (PRODUCT, 24 / 24), Dravenholt (SPONSOR, 1 / 2), 2027-511862-40-00 (STUDY, 2 / 2), DVH-417-101 (STUDY, 3 / 3), DVH-417-201 (STUDY, 3 / 3), DVH-417-305 (STUDY, 5 / 5), DVH-417-306 (STUDY, 2 / 2), MARJOLAINE (STUDY, 5 / 5), ROMARIN (STUDY, 3 / 6), SARRIETTE (STUDY, 1 / 1), Hartsmoor (VENDOR, 1 / 1), Hartsmoor Logistics (VENDOR, 5 / 5).

False rows: Sponsor Responsibilities (PERSON), Fridericia (PERSON), Achilles (PERSON), Route (LOCATION), Tophi (PERSON), Neutrophil (PERSON), Haemoglobin (PERSON), Hy (PERSON), Dr Osbert (PERSON), Intercurrent (LOCATION), Addendum (PERSON).

### marjolaine/protocol-ich-m11.docx, lists of the study

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 11 | 8 | 72.7 % |
| CRO | 10 | 10 | 100.0 % |
| DATE | 39 | 39 | 100.0 % |
| EMAIL | 17 | 17 | 100.0 % |
| INVESTIGATOR | 27 | 27 | 100.0 % |
| LOCATION | 32 | 29 | 90.6 % |
| PATIENT | 3 | 3 | 100.0 % |
| PERSON | 37 | 37 | 100.0 % |
| PHONE | 15 | 12 | 80.0 % |
| POSTCODE | 9 | 6 | 66.7 % |
| PRODUCT | 42 | 42 | 100.0 % |
| SITE | 9 | 9 | 100.0 % |
| SPONSOR | 16 | 16 | 100.0 % |
| STUDY | 29 | 29 | 100.0 % |
| VENDOR | 15 | 15 | 100.0 % |

Missed: 71 Larkspur Road (ADDRESS, 1 / 1), Kaaiweg 57 (ADDRESS, 1 / 1), Lindenkamp 162 (ADDRESS, 1 / 1), Aarhus (LOCATION, 2 / 2), Namur (LOCATION, 1 / 2), 030 23125 736 (PHONE, 1 / 1), 07700 900 264 (PHONE, 1 / 1), 07700 900 831 (PHONE, 1 / 1), 2018 (POSTCODE, 1 / 1), 5004 (POSTCODE, 1 / 1), 8210 (POSTCODE, 1 / 1).

False rows: Sponsor Responsibilities (PERSON), Fridericia (PERSON), Achilles (PERSON), Route (LOCATION), Tophi (PERSON), Neutrophil (PERSON), Haemoglobin (PERSON), Hy (PERSON), Intercurrent (LOCATION), Addendum (PERSON).

### Environment

- Python: 3.13.18
- secretum: 0.1.0b2
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- en-core-web-md: 3.8.0

## Detection measurement on STUDY-99

| Group | Expected | Found | Missed | Rate | Criterion | Result |
| --- | --- | --- | --- | --- | --- | --- |
| denylist | 200 | 200 | 0 | 100.0 % | 100 % | pass |
| identifiers | 141 | 141 | 0 | 100.0 % | 100 % | pass |
| names-dates | 149 | 148 | 1 | 99.3 % | 90 % | pass |
| names-dates-listings | 338 | 338 | 0 | 100.0 % | 90 % | pass |

### Per category

| Group | Category | Expected | Missed | Rate |
| --- | --- | --- | --- | --- |
| denylist | INVESTIGATOR | 59 | 0 | 100.0 % |
| denylist | PRODUCT | 21 | 0 | 100.0 % |
| denylist | SITE | 48 | 0 | 100.0 % |
| denylist | SPONSOR | 39 | 0 | 100.0 % |
| denylist | STUDY | 33 | 0 | 100.0 % |
| identifiers | EMAIL | 14 | 0 | 100.0 % |
| identifiers | ID | 4 | 0 | 100.0 % |
| identifiers | INITIALS | 5 | 0 | 100.0 % |
| identifiers | NIR | 1 | 0 | 100.0 % |
| identifiers | PATIENT | 84 | 0 | 100.0 % |
| identifiers | PHONE | 25 | 0 | 100.0 % |
| identifiers | POSTCODE | 8 | 0 | 100.0 % |
| names-dates | ADDRESS | 5 | 0 | 100.0 % |
| names-dates | DATE | 71 | 0 | 100.0 % |
| names-dates | LOCATION | 33 | 1 | 97.0 % |
| names-dates | PERSON | 40 | 0 | 100.0 % |
| names-dates-listings | DATE | 174 | 0 | 100.0 % |
| names-dates-listings | LOCATION | 10 | 0 | 100.0 % |
| names-dates-listings | PERSON | 154 | 0 | 100.0 % |

### Per file

| File | Expected | Missed | Rate |
| --- | --- | --- | --- |
| VLM-2817-202_monitoring-visit-report_site03.docx | 56 | 0 | 100.0 % |
| ae-narrative.md | 28 | 1 | 96.4 % |
| ae-narrative.txt | 21 | 0 | 100.0 % |
| interim-monitoring-report.docx | 51 | 0 | 100.0 % |
| investigator-agreement.docx | 38 | 0 | 100.0 % |
| patient-information-sheet.docx | 36 | 0 | 100.0 % |
| protocol-synopsis.docx | 66 | 0 | 100.0 % |
| site-list.xlsx | 59 | 0 | 100.0 % |
| subject-listing-cp1252.csv | 220 | 0 | 100.0 % |
| subject-listing-utf8.csv | 220 | 0 | 100.0 % |
| word-fragmentation-traps.docx | 33 | 0 | 100.0 % |

### Missed occurrences

| File | Category | Value | Left / expected |
| --- | --- | --- | --- |
| ae-narrative.md | LOCATION | Toulouse | 1 / 3 |

### Values to keep

Kept: 65 of 66 (98.5 %).

| File | Value | Lost |
| --- | --- | --- |
| word-fragmentation-traps.docx | Sainte-Marie | 1 |

### Denylist codes

Denylist entities whose expected code (FR-17) is absent from the output: 0.

### False alarms

Detections that match no expected value and no denylist form: 7.

| File | Category | Method | Text | Count |
| --- | --- | --- | --- | --- |
| investigator-agreement.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| patient-information-sheet.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| patient-information-sheet.docx | PERSON | presidio:PERSON | Île-de-France XII | 1 |
| protocol-synopsis.docx | ADDRESS | pattern:address | 18 rue des Ateliers | 1 |
| subject-listing-cp1252.csv | PERSON | presidio:PERSON | SITEID | 1 |
| subject-listing-utf8.csv | PERSON | presidio:PERSON | SITEID | 1 |
| word-fragmentation-traps.docx | LOCATION | presidio:LOCATION | chapelle Sainte-Marie | 1 |

### Environment

- Python: 3.13.18
- secretum: 0.1.0b2
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- en-core-web-md: 3.8.0
- Duration: 8.1 s
