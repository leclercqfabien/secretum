# Detection on the companion documents, 2 January 2027

| Item | Value |
| --- | --- |
| Executed by | Claude (AI development tool), for review by Fabien Leclercq |
| Requirements | TR-11, FR-01, FR-02, FR-69, FR-89 |
| Command | `uv run python -m tests.support.companions` |
| Reason | Correction of DEV-2026-012 and DEV-2026-013 |
| Environment | Linux development container |

The 29 documents are read with the lists of their study, before review. Every criterion of the VMP, section 7.1, is met: denylist terms and identifiers of known format 100 %, names, places, addresses and dates above 90 %, no false value replaced without a decision.

**This result is biased.** These documents revealed that postcodes and years of birth alone in a column were missed, and the correction was made with that knowledge. Before it, 19 of the 30 postcodes and 8 of the 406 dates were missed (DEV-2026-012). The independent evidence is in `tests/acceptance/test_table_headers.py`. The other rules were not adjusted to these documents; what they still miss is listed below.

Two lists of investigators in English, of CALANQUE and MARJOLAINE, are read as French, probably because of their many proper names. The missed "Lindenkamp 162" is a street of another country alone in its cell.

## Results

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 40 | 38 | 95.0 % |
| CRO | 27 | 27 | 100.0 % |
| DATE | 406 | 405 | 99.8 % |
| EMAIL | 75 | 75 | 100.0 % |
| INITIALS | 14 | 14 | 100.0 % |
| INVESTIGATOR | 157 | 157 | 100.0 % |
| LOCATION | 151 | 150 | 99.3 % |
| PATIENT | 80 | 80 | 100.0 % |
| PERSON | 336 | 326 | 97.0 % |
| PHONE | 101 | 101 | 100.0 % |
| POSTCODE | 30 | 30 | 100.0 % |
| PRODUCT | 51 | 51 | 100.0 % |
| SITE | 147 | 147 | 100.0 % |
| SPONSOR | 67 | 67 | 100.0 % |
| STUDY | 135 | 135 | 100.0 % |
| TERM | 14 | 14 | 100.0 % |
| VENDOR | 26 | 26 | 100.0 % |

| Document | Language | Rows | To decide | False rows | Automatic false rows |
| --- | --- | --- | --- | --- | --- |
| study99/investigator-list.xlsx | fr | 69 | 5 | 1 | 0 |
| study99/newsletter-02.docx | fr | 39 | 7 | 3 | 0 |
| study99/participant-information-notice.docx | fr | 23 | 3 | 1 | 0 |
| study99/progress-report.docx | fr | 65 | 10 | 4 | 0 |
| study99/site-initiation-slides.docx | fr | 27 | 2 | 2 | 0 |
| study99/steering-committee-minutes.docx | fr | 38 | 9 | 1 | 0 |
| ortolan/PLV-TS4-301_monitoring-visit-report_site12.docx | fr | 68 | 12 | 4 | 0 |
| ortolan/device-deficiency-report.docx | fr | 26 | 5 | 0 | 0 |
| ortolan/investigation-synopsis-fr.docx | fr | 38 | 10 | 6 | 0 |
| ortolan/investigator-list.xlsx | fr | 87 | 15 | 0 | 0 |
| ortolan/newsletter-03.docx | fr | 43 | 12 | 3 | 0 |
| ortolan/participant-information-notice.docx | fr | 26 | 5 | 0 | 0 |
| ortolan/progress-report.docx | fr | 64 | 15 | 4 | 0 |
| ortolan/site-initiation-slides.docx | fr | 33 | 7 | 3 | 0 |
| calanque/follow-up-letter_site15.docx | en | 24 | 9 | 0 | 0 |
| calanque/investigator-list.xlsx | fr | 61 | 6 | 3 | 0 |
| calanque/monitoring-visit-report_site15.docx | en | 55 | 8 | 0 | 0 |
| calanque/newsletter-01.docx | en | 33 | 8 | 0 | 0 |
| calanque/participant-information-sheet.docx | en | 21 | 6 | 0 | 0 |
| calanque/progress-report.docx | en | 61 | 14 | 1 | 0 |
| calanque/site-initiation-slides.docx | en | 35 | 7 | 0 | 0 |
| marjolaine/DVH-417-305_monitoring-visit-report_site28.docx | en | 68 | 10 | 0 | 0 |
| marjolaine/investigator-list.xlsx | fr | 101 | 12 | 3 | 0 |
| marjolaine/newsletter-02.docx | en | 47 | 13 | 1 | 0 |
| marjolaine/participant-information-sheet.docx | en | 28 | 11 | 0 | 0 |
| marjolaine/progress-report.docx | en | 81 | 22 | 1 | 0 |
| marjolaine/protocol-synopsis.docx | en | 40 | 13 | 2 | 0 |
| marjolaine/site-initiation-slides.docx | en | 37 | 10 | 2 | 0 |
| marjolaine/training-and-delegation-log.xlsx | en | 27 | 3 | 0 | 0 |

### study99/investigator-list.xlsx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 21 | 21 | 100.0 % |
| EMAIL | 11 | 11 | 100.0 % |
| INVESTIGATOR | 13 | 13 | 100.0 % |
| LOCATION | 11 | 11 | 100.0 % |
| PERSON | 11 | 11 | 100.0 % |
| PHONE | 14 | 14 | 100.0 % |
| SITE | 15 | 15 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |

Missed: none.

False rows: Cherche (LOCATION).

### study99/newsletter-02.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 7 | 7 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 6 | 6 | 100.0 % |
| LOCATION | 12 | 12 | 100.0 % |
| PERSON | 9 | 8 | 88.9 % |
| PHONE | 2 | 2 | 100.0 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 9 | 9 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |

Missed: Kevin Rastoul (PERSON, 1 / 1).

False rows: Chers (LOCATION), Bonne (PERSON), newsletter-02 (LOCATION).

### study99/participant-information-notice.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 3 | 3 | 100.0 % |
| DATE | 4 | 4 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 3 | 3 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PERSON | 2 | 2 | 100.0 % |
| PHONE | 2 | 2 | 100.0 % |
| POSTCODE | 3 | 3 | 100.0 % |
| PRODUCT | 3 | 3 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 4 | 4 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |

Missed: none.

False rows: Examens (LOCATION).

### study99/progress-report.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 29 | 29 | 100.0 % |
| INVESTIGATOR | 9 | 9 | 100.0 % |
| LOCATION | 4 | 4 | 100.0 % |
| PATIENT | 7 | 7 | 100.0 % |
| PERSON | 16 | 15 | 93.8 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |

Missed: Kevin Rastoul (PERSON, 1 / 1).

False rows: Présélectionnés (PERSON), Total (SITE), Trouver (LOCATION), Coût (LOCATION).

### study99/site-initiation-slides.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 4 | 4 | 100.0 % |
| INVESTIGATOR | 3 | 3 | 100.0 % |
| LOCATION | 2 | 2 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 12 | 12 | 100.0 % |
| PHONE | 4 | 4 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 3 | 3 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 3 | 3 | 100.0 % |

Missed: none.

False rows: État (LOCATION), Livraison (PERSON).

### study99/steering-committee-minutes.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 16 | 16 | 100.0 % |
| INVESTIGATOR | 10 | 10 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 15 | 15 | 100.0 % |
| SITE | 1 | 1 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 2 | 2 | 100.0 % |

Missed: none.

False rows: Réunion (LOCATION).

### ortolan/PLV-TS4-301_monitoring-visit-report_site12.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 31 | 31 | 100.0 % |
| INITIALS | 9 | 9 | 100.0 % |
| INVESTIGATOR | 7 | 7 | 100.0 % |
| LOCATION | 1 | 1 | 100.0 % |
| PATIENT | 17 | 17 | 100.0 % |
| PERSON | 16 | 16 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 1 | 1 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| TERM | 2 | 2 | 100.0 % |

Missed: none.

False rows: État (LOCATION), Valsalva (PERSON), Aveugle (PERSON), Rappel (PERSON).

### ortolan/device-deficiency-report.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 10 | 10 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 2 | 2 | 100.0 % |
| LOCATION | 2 | 2 | 100.0 % |
| PATIENT | 2 | 2 | 100.0 % |
| PERSON | 9 | 9 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 1 | 1 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 3 | 3 | 100.0 % |
| TERM | 1 | 1 | 100.0 % |

Missed: none.

False rows: none.

### ortolan/investigation-synopsis-fr.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 2 | 2 | 100.0 % |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 1 | 1 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PERSON | 5 | 5 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| POSTCODE | 2 | 2 | 100.0 % |
| PRODUCT | 5 | 5 | 100.0 % |
| SITE | 1 | 1 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 8 | 8 | 100.0 % |
| TERM | 2 | 2 | 100.0 % |

Missed: none.

False rows: Six centres en France (SITE), Principal (LOCATION), Vessie (LOCATION), Valsalva (PERSON), Résidu (LOCATION), Kegel (PERSON).

### ortolan/investigator-list.xlsx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 9 | 9 | 100.0 % |
| DATE | 22 | 22 | 100.0 % |
| EMAIL | 12 | 12 | 100.0 % |
| INVESTIGATOR | 10 | 10 | 100.0 % |
| LOCATION | 9 | 9 | 100.0 % |
| PERSON | 18 | 18 | 100.0 % |
| PHONE | 18 | 18 | 100.0 % |
| POSTCODE | 9 | 9 | 100.0 % |
| SITE | 15 | 15 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| TERM | 1 | 1 | 100.0 % |

Missed: none.

False rows: none.

### ortolan/newsletter-03.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 8 | 8 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 5 | 5 | 100.0 % |
| LOCATION | 10 | 10 | 100.0 % |
| PERSON | 9 | 9 | 100.0 % |
| PHONE | 2 | 2 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 8 | 8 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |

Missed: none.

False rows: Dates (PERSON), Réunion (LOCATION), newsletter-03 (PERSON).

### ortolan/participant-information-notice.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 3 | 3 | 100.0 % |
| DATE | 5 | 5 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 5 | 5 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PERSON | 3 | 3 | 100.0 % |
| PHONE | 2 | 2 | 100.0 % |
| POSTCODE | 3 | 3 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 4 | 4 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |
| TERM | 1 | 1 | 100.0 % |

Missed: none.

False rows: none.

### ortolan/progress-report.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 17 | 17 | 100.0 % |
| INVESTIGATOR | 6 | 6 | 100.0 % |
| LOCATION | 6 | 6 | 100.0 % |
| PATIENT | 7 | 7 | 100.0 % |
| PERSON | 19 | 18 | 94.7 % |
| PRODUCT | 4 | 4 | 100.0 % |
| SITE | 6 | 6 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |
| TERM | 4 | 4 | 100.0 % |

Missed: Gwendal Astruquier (PERSON, 1 / 1).

False rows: Destinataires (LOCATION), Total (SITE), Sangle (LOCATION), Micrologiciel (PERSON).

### ortolan/site-initiation-slides.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 1 | 1 | 100.0 % |
| LOCATION | 1 | 1 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 14 | 14 | 100.0 % |
| PHONE | 4 | 4 | 100.0 % |
| PRODUCT | 4 | 4 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 6 | 6 | 100.0 % |
| TERM | 3 | 3 | 100.0 % |

Missed: none.

False rows: Micrologiciel (PERSON), Valsalva (PERSON), État (LOCATION).

### calanque/follow-up-letter_site15.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 1 | 1 | 100.0 % |
| CRO | 3 | 3 | 100.0 % |
| DATE | 5 | 5 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 2 | 2 | 100.0 % |
| LOCATION | 1 | 1 | 100.0 % |
| PATIENT | 2 | 2 | 100.0 % |
| PERSON | 9 | 9 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| SITE | 1 | 1 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 3 | 3 | 100.0 % |

Missed: none.

False rows: none.

### calanque/investigator-list.xlsx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 20 | 20 | 100.0 % |
| EMAIL | 9 | 9 | 100.0 % |
| INVESTIGATOR | 5 | 5 | 100.0 % |
| LOCATION | 7 | 7 | 100.0 % |
| PERSON | 11 | 10 | 90.9 % |
| PHONE | 12 | 12 | 100.0 % |
| SITE | 10 | 10 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |

Missed: Piotr Zalewicki (PERSON, 1 / 2).

False rows: Hospital (LOCATION), Coordinating (LOCATION), Principal (LOCATION).

### calanque/monitoring-visit-report_site15.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| CRO | 3 | 3 | 100.0 % |
| DATE | 32 | 32 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 3 | 3 | 100.0 % |
| LOCATION | 1 | 1 | 100.0 % |
| PATIENT | 13 | 13 | 100.0 % |
| PERSON | 18 | 17 | 94.4 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 3 | 3 | 100.0 % |
| SPONSOR | 1 | 1 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 1 | 1 | 100.0 % |

Missed: Beatriz Quintanar (PERSON, 1 / 1).

False rows: none.

### calanque/newsletter-01.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 7 | 7 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 3 | 3 | 100.0 % |
| LOCATION | 9 | 9 | 100.0 % |
| PERSON | 9 | 8 | 88.9 % |
| PHONE | 1 | 1 | 100.0 % |
| SITE | 7 | 7 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: Beatriz Quintanar (PERSON, 1 / 1).

False rows: none.

### calanque/participant-information-sheet.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 3 | 3 | 100.0 % |
| CRO | 1 | 1 | 100.0 % |
| DATE | 3 | 3 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 3 | 3 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PERSON | 3 | 3 | 100.0 % |
| PHONE | 2 | 2 | 100.0 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 4 | 4 | 100.0 % |
| STUDY | 6 | 6 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: none.

False rows: none.

### calanque/progress-report.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| CRO | 3 | 3 | 100.0 % |
| DATE | 22 | 22 | 100.0 % |
| INVESTIGATOR | 8 | 8 | 100.0 % |
| LOCATION | 6 | 6 | 100.0 % |
| PATIENT | 6 | 6 | 100.0 % |
| PERSON | 17 | 17 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 5 | 5 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: none.

False rows: Total (SITE).

### calanque/site-initiation-slides.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| CRO | 3 | 3 | 100.0 % |
| DATE | 7 | 7 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 2 | 2 | 100.0 % |
| LOCATION | 2 | 2 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 13 | 13 | 100.0 % |
| PHONE | 4 | 4 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 1 | 1 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |
| VENDOR | 3 | 3 | 100.0 % |

Missed: none.

False rows: none.

### marjolaine/DVH-417-305_monitoring-visit-report_site28.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 1 | 1 | 100.0 % |
| CRO | 2 | 2 | 100.0 % |
| DATE | 39 | 39 | 100.0 % |
| INVESTIGATOR | 4 | 4 | 100.0 % |
| LOCATION | 1 | 1 | 100.0 % |
| PATIENT | 17 | 17 | 100.0 % |
| PERSON | 17 | 15 | 88.2 % |
| PHONE | 1 | 1 | 100.0 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 1 | 1 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: Benoît Castagnoux (PERSON, 1 / 2), Keziah Dunstaple (PERSON, 1 / 3).

False rows: none.

### marjolaine/investigator-list.xlsx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 12 | 10 | 83.3 % |
| CRO | 1 | 1 | 100.0 % |
| DATE | 18 | 18 | 100.0 % |
| EMAIL | 16 | 16 | 100.0 % |
| INVESTIGATOR | 13 | 13 | 100.0 % |
| LOCATION | 12 | 12 | 100.0 % |
| PERSON | 12 | 12 | 100.0 % |
| PHONE | 18 | 18 | 100.0 % |
| POSTCODE | 10 | 10 | 100.0 % |
| SITE | 16 | 16 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |

Missed: Lindenkamp 162 (ADDRESS, 2 / 2).

False rows: Coordinating (LOCATION), Deputy (PERSON), Principal (LOCATION).

### marjolaine/newsletter-02.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 1 | 1 | 100.0 % |
| CRO | 1 | 1 | 100.0 % |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 5 | 5 | 100.0 % |
| LOCATION | 13 | 12 | 92.3 % |
| PERSON | 8 | 8 | 100.0 % |
| PHONE | 3 | 3 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 10 | 10 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: Namur (LOCATION, 1 / 1).

False rows: Baker (PERSON).

### marjolaine/participant-information-sheet.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 3 | 3 | 100.0 % |
| CRO | 3 | 3 | 100.0 % |
| DATE | 4 | 4 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 4 | 4 | 100.0 % |
| LOCATION | 5 | 5 | 100.0 % |
| PERSON | 4 | 4 | 100.0 % |
| PHONE | 2 | 2 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 2 | 2 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 4 | 4 | 100.0 % |
| STUDY | 6 | 6 | 100.0 % |
| VENDOR | 2 | 2 | 100.0 % |

Missed: none.

False rows: none.

### marjolaine/progress-report.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| CRO | 3 | 3 | 100.0 % |
| DATE | 26 | 25 | 96.2 % |
| INVESTIGATOR | 11 | 11 | 100.0 % |
| LOCATION | 13 | 13 | 100.0 % |
| PATIENT | 4 | 4 | 100.0 % |
| PERSON | 20 | 19 | 95.0 % |
| PRODUCT | 3 | 3 | 100.0 % |
| SITE | 8 | 8 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 5 | 5 | 100.0 % |
| VENDOR | 3 | 3 | 100.0 % |

Missed: first quarter of 2028 (DATE, 1 / 1), Rowena Thistlebury (PERSON, 1 / 1).

False rows: Total (SITE).

### marjolaine/protocol-synopsis.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 2 | 2 | 100.0 % |
| CRO | 1 | 1 | 100.0 % |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 1 | 1 | 100.0 % |
| INVESTIGATOR | 1 | 1 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PERSON | 8 | 8 | 100.0 % |
| PHONE | 1 | 1 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 6 | 6 | 100.0 % |
| SITE | 1 | 1 | 100.0 % |
| SPONSOR | 3 | 3 | 100.0 % |
| STUDY | 10 | 10 | 100.0 % |
| VENDOR | 3 | 3 | 100.0 % |

Missed: none.

False rows: Weekly (LOCATION), Baker (PERSON).

### marjolaine/site-initiation-slides.docx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| CRO | 3 | 3 | 100.0 % |
| DATE | 6 | 6 | 100.0 % |
| EMAIL | 2 | 2 | 100.0 % |
| INVESTIGATOR | 2 | 2 | 100.0 % |
| LOCATION | 3 | 3 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 13 | 13 | 100.0 % |
| PHONE | 5 | 5 | 100.0 % |
| PRODUCT | 3 | 3 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| SPONSOR | 2 | 2 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 3 | 3 | 100.0 % |

Missed: none.

False rows: Baker (PERSON), Hy (PERSON).

### marjolaine/training-and-delegation-log.xlsx

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| DATE | 17 | 17 | 100.0 % |
| INITIALS | 5 | 5 | 100.0 % |
| INVESTIGATOR | 10 | 10 | 100.0 % |
| LOCATION | 2 | 2 | 100.0 % |
| PERSON | 16 | 15 | 93.8 % |
| PRODUCT | 1 | 1 | 100.0 % |
| SITE | 2 | 2 | 100.0 % |
| STUDY | 4 | 4 | 100.0 % |
| VENDOR | 1 | 1 | 100.0 % |

Missed: Blandine Martinvast (PERSON, 1 / 5).

False rows: none.

### Environment

- Python: 3.13.18
- secretum: 0.1.0b4
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- en-core-web-md: 3.8.0
