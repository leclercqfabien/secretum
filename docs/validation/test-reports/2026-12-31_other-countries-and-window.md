# Test report 2026-12-31: telephone numbers and postcodes of other countries, documents restored and checked in the window

*A report never contains an original value. The values below come from the fictitious studies of the test set (STUDY-99, ORTOLAN, CALANQUE, MARJOLAINE).*

| Item | Value |
| --- | --- |
| Date of execution | 31 December 2026 |
| Executed by | Claude (AI development tool), for review by Fabien Leclercq; the trial on the reference Mac by Fabien Leclercq |
| Protocol | Test set replay (TR-11), measurement on a new study (TR-17); trial of the window |
| Secretum version and commit | Detection: this pull request, on 8616f64. Trial: 9034668 with 442d028, build 457 (a907f0d) |
| Reason | Major change of the detection: FR-89, FR-83 (anomaly #11) |
| Environment | Detection: Linux development container (not the reference workstation). Trial: reference Mac |

## Results

| Criterion (VMP section 7) | Threshold | Result | Pass |
| --- | --- | --- | --- |
| STUDY-99, terms of the denylist | 100 % | 100 % (200 of 200) | yes |
| STUDY-99, identifiers | 100 % | 100 % (141 of 141) | yes |
| STUDY-99, names, places and dates in text | 90 % | 99.3 % (148 of 149) | yes |
| STUDY-99, names, places and dates in listings | 90 % | 100 % (338 of 338) | yes |
| New study with empty lists, known formats of FR-01 and FR-89 | 100 % | 100 % in each document; MARJOLAINE 44 of 44 (38 on 30 December) | yes |
| New study with empty lists, false names or places replaced without a decision | 0 | 0 | yes |

No row is added to the review of ORTOLAN, CALANQUE and STUDY-99. MARJOLAINE has six more rows, the six values missed until now; one of them ("2018" before "Antwerpen", after a street) needs a decision. MARJOLAINE showed the need for these formats, so it no longer measures them fairly: the rules were written for the formats of these countries in general, and their limits are tested on other invented values (`test_foreign_formats.py`).

Still missed in MARJOLAINE with empty lists: three foreign street addresses, and two towns (Aarhus, Namur) that the language model does not see. A trial the same day led to a rule for streets and towns: later figures in [the report of 0.1.0b4](2026-12-31_beta-0.1.0b4.md).

## Rows of the review file

| Document | Language | Rows | To decide | False rows | Automatic false rows |
| --- | --- | --- | --- | --- | --- |
| calanque/protocol-synopsis-en.docx, empty lists | en | 61 | 33 | 2 | 0 |
| calanque/protocol-synopsis-en.docx, lists of the study | en | 61 | 13 | 1 | 0 |
| ortolan/protocol-cip.docx, empty lists | en | 136 | 51 | 3 | 0 |
| ortolan/protocol-cip.docx, lists of the study | en | 137 | 25 | 1 | 0 |
| study99/protocol-synopsis.docx, empty lists | fr | 49 | 30 | 6 | 1 |
| study99/protocol-synopsis.docx, lists of the study | fr | 45 | 4 | 1 | 1 |
| marjolaine/protocol-ich-m11.docx, empty lists | en | 162 | 79 | 11 | 0 |
| marjolaine/protocol-ich-m11.docx, lists of the study | en | 164 | 45 | 10 | 0 |

## Trial of the window on the reference Mac (pull request #10, FR-87, FR-90)

Trial by Fabien Leclercq on 31 December 2026, before the merge, with the fictitious ORTOLAN protocol. Each step was reported as **OK**, without further detail.

| Step | Result |
| --- | --- |
| Neutralise: family of one line, then of several lines changed; "Finish later", "Resume", then application; the Finder shows the exported file | OK |
| Restore this file: Touch ID cancelled, then accepted | OK |
| Restore a copy whose name has no run ID: the window asks for the run | OK |
| Restore a copy with an altered code: the window reports it | OK |
| Check the source protocol, then "Neutralise this document" | OK |
