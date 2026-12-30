# Test report 2026-12-30: English documents and new studies (FR-04, FR-40, FR-82, TR-17)

*A report never contains an original value. The values below come from the fictitious studies of the test set (STUDY-99, ORTOLAN, CALANQUE).*

| Item | Value |
| --- | --- |
| Date of execution | 30 December 2026 |
| Executed by | Claude (AI development tool), for review by Fabien Leclercq |
| Protocol | Test set replay (TR-11) and measurement on a new study (TR-17), for a major change of the detection and of the review rule |
| Secretum version and commit | `main` at 9d93aef with the change of this pull request |
| Reason | Trial of 30 December 2026 on the reference workstation: on the ORTOLAN protocol, in English, with almost empty lists, 92 of the 221 lines of the review file were false, and a line without a decision was replaced |
| Environment | Linux development container (not the reference workstation) |

## Results

| Criterion (VMP section 7) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| STUDY-99, terms of the denylist | 100 % | 100 % (200 of 200) | yes |
| STUDY-99, identifiers | 100 % | 100 % (141 of 141) | yes |
| STUDY-99, names, places and dates in text | 90 % | 99.3 % (148 of 149) | yes |
| STUDY-99, names, places and dates in listings | 90 % | 100 % (338 of 338) | yes |
| New study with empty lists, names, places and dates, each document | 90 % | 95.8 % (CALANQUE), 97.5 % (ORTOLAN), 100 % (STUDY-99) | yes |
| New study with empty lists, identifiers | 100 % | 100 % in each document | yes |
| New study with empty lists, false names or places replaced without a decision | 0 | 0 | yes |

The replay on STUDY-99 gives the same result as on 28 December 2026: the same missed value, the same 7 false alarms, 65 of 66 values to keep are kept.

The STUDY-99 replay and the measurement on a new study were run again on 30 December 2026 after the corrections of the independent review (language told without the names of Word styles, 64 more towns that need a decision): the figures of STUDY-99 and ORTOLAN are the same.

## Limits

- The rules were improved on ORTOLAN: its figures are optimistic. CALANQUE was written after the rules, and the rules were not changed to fit it; it is the fairest of the three, but it is one short document, a trial synopsis, by the same author as the rules. A complete protocol of a medicinal product, laid out as the ICH M11 template, is to be added to the test set in a later change.
- On 30 December 2026 the CALANQUE document was laid out again as a trial synopsis, at the request of Fabien Leclercq, and measured again. No rule was changed for it. It adds one false row ("Route", a heading of a table taken for a place), which needs a decision.
- With empty lists, the names of the sponsor, the products, the study and the service providers are not found, and most site names are missed. This is expected: only the denylist of the study gives them. A new study whose lists are empty does not protect them.
- An English street address ("17 Fennel Street") is not found: the address pattern is French. Neither is a British postcode, which the document does not contain. It is a known limit, written in the user guide.
- A person whose name stands far from any usual sentence can be missed (Ingeborg Stavnes, Dr Benkerrou). The user adds it in the Add sheet or in the denylist.

## Acceptance tests

`tests/acceptance/` was written for the former rule, in which a line without a decision is accepted. A separate session adapted it to FR-40, from the SRS and the command line, on the branch `claude/acceptance-fr40-review` (471b433), merged into this change. Its results before the merge: 246 passed, 2 skipped, 5 expected failures. The emulated person now writes a decision in each yellow cell; a new test verifies that an empty yellow cell refuses the review. The ORTOLAN protocol passes the check with every proposal accepted, which was an expected failure before.

A diagnosis made before with the former tests found a defect of the change, corrected before this report: a town of the French list was replaced inside a longer value that the reviewer had rejected ("chapelle Sainte-Marie").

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

## Measurement on a new study

| Document | Language | Rows | To decide | False rows | Automatic false rows |
| --- | --- | --- | --- | --- | --- |
| calanque/protocol-synopsis-en.docx, empty lists | en | 53 | 25 | 4 | 0 |
| calanque/protocol-synopsis-en.docx, lists of the study | en | 63 | 15 | 3 | 0 |
| ortolan/protocol-cip.docx, empty lists | en | 138 | 52 | 12 | 0 |
| ortolan/protocol-cip.docx, lists of the study | en | 146 | 34 | 10 | 0 |
| study99/protocol-synopsis.docx, empty lists | fr | 46 | 27 | 6 | 1 |
| study99/protocol-synopsis.docx, lists of the study | fr | 45 | 4 | 1 | 1 |

### calanque/protocol-synopsis-en.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 2 | 1 | 50.0 % |
| CRO | 5 | 0 | 0.0 % |
| DATE | 9 | 9 | 100.0 % |
| EMAIL | 4 | 4 | 100.0 % |
| INVESTIGATOR | 9 | 8 | 88.9 % |
| LOCATION | 13 | 13 | 100.0 % |
| PATIENT | 1 | 1 | 100.0 % |
| PERSON | 17 | 16 | 94.1 % |
| PHONE | 4 | 4 | 100.0 % |
| POSTCODE | 1 | 1 | 100.0 % |
| PRODUCT | 7 | 0 | 0.0 % |
| SITE | 7 | 2 | 28.6 % |
| SPONSOR | 6 | 0 | 0.0 % |
| STUDY | 7 | 0 | 0.0 % |
| VENDOR | 5 | 1 | 20.0 % |

Missed: 17 Fennel Street (ADDRESS, 1 / 1), Brennmoor (CRO, 1 / 1), Brennmoor Clinical Services (CRO, 4 / 4), Dr Benkerrou (INVESTIGATOR, 1 / 1), Ingeborg Stavnes (PERSON, 1 / 1), ORV-5120 (PRODUCT, 3 / 3), nerulafant (PRODUCT, 4 / 4), CH des Trois-Balmes (SITE, 1 / 1), Centre hospitalier des Trois-Balmes (SITE, 2 / 2), Clinique des Embruns-Gris (SITE, 1 / 1), Institut thoracique de Merlevent (SITE, 1 / 1), Orvandel (SPONSOR, 1 / 1), Orvandel Biosciences (SPONSOR, 2 / 2), Orvandel Biosciences Ltd (SPONSOR, 3 / 3), 2027-509876-14-00 (STUDY, 1 / 1), CALANQUE (STUDY, 1 / 1), GOELAND (STUDY, 1 / 1), ORV-5120-202 (STUDY, 1 / 1), ORV-5120-304 (STUDY, 3 / 3), Lumiquay (VENDOR, 1 / 1), Lumiquay Laboratories (VENDOR, 2 / 2), Tessellis (VENDOR, 1 / 2).

False rows: Phase III (PERSON), Change (LOCATION), Route (LOCATION), Bonferroni (PERSON).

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

False rows: Phase III (PERSON), Change (LOCATION), Route (LOCATION).

### ortolan/protocol-cip.docx, empty lists

| Category | Expected | Found | Rate |
| --- | --- | --- | --- |
| ADDRESS | 11 | 11 | 100.0 % |
| DATE | 28 | 28 | 100.0 % |
| EMAIL | 15 | 15 | 100.0 % |
| ID | 3 | 3 | 100.0 % |
| INITIALS | 4 | 4 | 100.0 % |
| INVESTIGATOR | 30 | 27 | 90.0 % |
| LOCATION | 21 | 21 | 100.0 % |
| PATIENT | 5 | 5 | 100.0 % |
| PERSON | 43 | 43 | 100.0 % |
| PHONE | 17 | 17 | 100.0 % |
| POSTCODE | 11 | 11 | 100.0 % |
| PRODUCT | 33 | 0 | 0.0 % |
| SITE | 21 | 7 | 33.3 % |
| SPONSOR | 16 | 0 | 0.0 % |
| STUDY | 22 | 4 | 18.2 % |
| TERM | 19 | 1 | 5.3 % |

Missed: Armelle Quintaval (INVESTIGATOR, 2 / 8), Pr Quintaval (INVESTIGATOR, 1 / 1), MICTEO (PRODUCT, 8 / 8), PLV-TS4 (PRODUCT, 7 / 7), SURALINK (PRODUCT, 3 / 3), TIBRAVIA (PRODUCT, 15 / 15), Centre hospitalier Sainte-Ombeline (SITE, 5 / 5), Clinique urologique des Hauts-Prés (SITE, 1 / 4), Groupe hospitalier Sainte-Isaure (SITE, 3 / 3), Hôpital privé du Grand-Ormeau (SITE, 3 / 5), Institut pelvien de Valcourt (SITE, 2 / 2), Pellavane (SPONSOR, 2 / 2), Pellavane Medical (SPONSOR, 8 / 8), Pellavane Medical SAS (SPONSOR, 6 / 6), 2027-A00418-52 (STUDY, 2 / 2), ORTOLAN (STUDY, 7 / 7), PLV-TS3-101 (STUDY, 3 / 3), PLV-TS4-301 (STUDY, 6 / 6), Castelrive (TERM, 10 / 10), Castelrive Clinical Research (TERM, 5 / 5), LORIOT (TERM, 3 / 4).

False rows: Foley (PERSON), 6.7 Concomitant (PERSON), MedDRA (PERSON), Annex B. Example (PERSON), Annex C. Daily (PERSON), Annex E. Committees (PERSON), Urologist (PERSON), Annex F. Summary (PERSON), Annex G. Anticipated (PERSON), Change (LOCATION), Finer (PERSON), Annex I. Participant (PERSON).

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

False rows: 6.7 Concomitant (PERSON), Annex B. Example (PERSON), Annex C. Daily (PERSON), Annex E. Committees (PERSON), Urologist (PERSON), Annex F. Summary (PERSON), Annex G. Anticipated (PERSON), Change (LOCATION), Finer (PERSON), Annex I. Participant (PERSON).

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
| SITE | 7 | 5 | 71.4 % |
| SPONSOR | 14 | 12 | 85.7 % |
| STUDY | 5 | 0 | 0.0 % |

Missed: VLM-2817 (PRODUCT, 2 / 2), tirvoplatide (PRODUCT, 3 / 3), Clinique des Tilleuls (SITE, 1 / 1), Polyclinique de la Brède (SITE, 1 / 1), Laboratoires Velmorance (SPONSOR, 1 / 1), Velmorance (SPONSOR, 1 / 1), 2026-512345-21-00 (STUDY, 1 / 1), PERSÉE (STUDY, 1 / 1), VLM-2817-202 (STUDY, 3 / 3).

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

### Environment


- Python: 3.13.18
- secretum: 0.1.0b2
- presidio-analyzer: 2.2.366
- spacy: 3.8.21
- fr-core-news-md: 3.8.0
- en-core-web-md: 3.8.0

## Deviations

None.

## Conclusion

| Decision | Name | Date |
| --- | --- | --- |
| | | |
