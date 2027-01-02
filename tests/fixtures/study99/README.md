# STUDY-99 reference test set

The test set holds one folder per fictitious study, with the same layout (`generate.py`, `lists/`, `source/`, `expected/`): this one, [`ortolan/`](../ortolan/README.md), [`calanque/`](../calanque/README.md) and [`marjolaine/`](../marjolaine/README.md). The ground truth format below applies to all of them.

Fictitious reference test set for Secretum (SRS TR-10). Every organisation, product, study, site, person, address, telephone number, identifier and date in this folder is invented. Any resemblance to a real organisation, product or person is coincidental. Telephone numbers use the ranges that ARCEP reserves for fiction; e-mail addresses use the reserved `.example` domain. SIREN, SIRET and RPPS numbers with a valid check key were searched in the public registers (annuaire-entreprises.data.gouv.fr, annuaire.sante.fr) and not found there on 18 December 2026; the SIREN inside the STUDY-99 SIRET numbers has an invalid key. The NIR uses a commune code that does not exist (999).

## External test files

The repository is published under EUPL-1.2. A test file produced outside this folder (by another tool, model or person) is added only after its origin is checked and it is shown to hold no real data and no third-party text, such as published protocols or descriptions of rating scales (DEV-2026-007).

## Fictitious study

| Item | Value |
| --- | --- |
| Sponsor | Velmorance Pharma SAS |
| Product | VLM-2817 (tirvoplatide) |
| Study | VLM-2817-202, acronym PERSÉE, EU trial number 2026-512345-21-00 |
| Indication | Heart failure with preserved ejection fraction |
| Sites | 6 sites in France, 10 investigators (see `lists/denylist.txt`) |
| Participants | 36 participants, numbered `202-<site>-<nnn>` |

## Content

| Path | Content |
| --- | --- |
| `lists/denylist.txt` | Study denylist, format of SRS FR-10 |
| `lists/allowlist.txt` | Study allowlist |
| `lists/common-allowlist.txt` | Excerpt of a common allowlist |
| `generate.py` | Deterministic generator of `source/` and `expected/` |
| `source/protocol-synopsis.docx` | Protocol synopsis, about ten pages, with tables, header, footer and properties |
| `source/word-fragmentation-traps.docx` | 14 cases of split or hidden text in Word (see below) |
| `source/patient-information-sheet.docx` | Patient information sheet and completed consent form |
| `source/investigator-agreement.docx` | Investigator agreement with financial annex and signatures |
| `source/VLM-2817-202_monitoring-visit-report_site03.docx` | On-site monitoring visit report; the file name holds the study code |
| `source/interim-monitoring-report.docx` | Interim monitoring report across the six sites |
| `source/site-list.xlsx` | Site list with comments, hidden sheet, hidden column, formula, defined name, header and footer |
| `source/subject-listing-utf8.csv` | Subject listing, UTF-8, comma, CRLF |
| `source/subject-listing-cp1252.csv` | Same listing, Windows-1252, semicolon, CRLF |
| `source/ae-narrative.txt`, `.md` | Serious adverse event narrative |
| `source/restore/` | Neutralised text, model answer with altered codes, mapping table (fictitious, plain JSON) |
| `expected/<file>.json` | Ground truth for each source file |

## Word fragmentation cases

1. Sponsor name split over three runs, middle run in bold.
2. Study code split by spell-check marks (`w:proofErr`).
3. Investigator name in a hyperlink; e-mail address in the hyperlink target.
4. Sponsor name in a simple field result; study code in a complex field result split over two runs.
5. Tracked deletion of one site and insertion of another; investigator as revision author.
6. Investigator name split between a normal run and a tracked insertion.
7. Comment holding the sponsor name; investigator as comment author, with initials.
8. Study acronym in the header, sponsor in the footer.
9. Footnote holding the product code, the short sponsor name and a date.
10. Site name in a VML text box.
11. Bookmark in the middle of a site name.
12. Soft hyphen, no-break space, line break, upper case and missing accent.
13. Sponsor and product in an image's name and alternative text.
14. Common words that look like investigator names (`blanc`, `petit`, `Sainte-Marie`), to keep.

## Ground truth format

```json
{
  "file": "protocol-synopsis.docx",
  "entities": [
    {"part": "body", "category": "SPONSOR", "value": "Velmorance Pharma SAS",
     "occurrences": 1, "method": "denylist", "expected_code": "{SPONSOR}", "release": "v1.0"}
  ],
  "must_keep": [{"part": "body", "value": "signe de Babinski", "occurrences": 1}],
  "notes": []
}
```

- `part` names where the value is: `body`, `header`, `footer`, `footnotes`, `comments`, `comment-author`, `revision-author`, `tracked-insertion`, `tracked-deletion`, `field`, `hyperlink`, `hyperlink-target`, `textbox`, `alt-text`, `properties`, `filename`, `cells`, `sheet-name`, `hidden-sheet`, `formulas`, `defined-names`, `text`.
- `method` is `denylist` when the value comes from the study denylist (FR-03), with the code it shall receive, or `detection` when it shall be found by patterns or Presidio (FR-01, FR-02).
- `release` is `v1.1` for values that v1.0 is not required to detect (ages).
- `note` gives the requirement that covers a less common value (see below).
- `must_keep` lists values that shall not be replaced (allowlist and traps). A trap that is in no allowlist (a word that the named-entity model may flag, such as `Sainte-Marie` or `Marge d'erreur`) is kept **after human review**: the model may propose it, and the reviewer rejects it (decision of Fabien Leclercq, 17 December 2026, anomaly #38). Allowlisted values are kept before and after review (FR-05). In `protocol-synopsis.docx`, it also lists the false positives seen by the system owner on the reference Mac (18 December 2026): week numbers `S12` and `S24`, the phase numeral `I`, the nouns `Critère`, `Critères`, `Centres` and `Signatures`, and the title `Président`; in `ae-narrative.md`, the title `Dr` alone before an investigator's name (anomaly #59).
- `expected/restore-returned.json` gives the expected restore result and the anomalies that FR-23 shall report.

## Requirements added after this test set

The test set revealed four gaps in SRS v0.4. They were added to SRS v0.5 on 16 December 2026, and the ground truth refers to them in `note`:

- FR-67: participant numbers (`202-03-001`), by a study-specific pattern;
- FR-68: SIREN, SIRET, IBAN and RPPS numbers, with their check keys (the values in the test set have valid keys);
- FR-69: participant initials in a column headed "Initiales";
- FR-70: overlapping detections, for example an e-mail address that contains a denylist term (`e.strasser@velmorance.example`): one `EMAIL` code for the whole address.

## Companion documents

`companion/` holds the other documents that the study produces, in French, written on 31 December 2026 without running the detection on them. They use the lists of the study; `text/` is their text in a light markup, `values.txt` the values added for them, `source/` and `expected/` the generated documents and their ground truth. Every value is invented.

| File | Content |
| --- | --- |
| `investigator-list.xlsx` | List of investigators |
| `newsletter-02.docx` | Newsletter to the sites |
| `progress-report.docx` | Trial progress report |
| `steering-committee-minutes.docx` | Minutes of the steering committee |
| `participant-information-notice.docx` | Participant information and consent form, with the data protection section |
| `site-initiation-slides.docx` | Support of a site initiation visit, one page per slide |

```
uv run --with python-docx python tests/fixtures/companion.py tests/fixtures study99
```

## Regenerating

```
uv run --with python-docx python tests/fixtures/study99/generate.py tests/fixtures/study99
uv run --with python-docx python tests/fixtures/study99/generate.py /tmp/study99 --perf   # adds perf/: 300-page Word, 5,000 x 200 table
```

The output is byte-identical from one execution to the next. The performance files are not committed.
