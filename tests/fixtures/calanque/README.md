# CALANQUE test study

Third fictitious study of the Secretum test set (SRS TR-10, TR-17): the synopsis, in English, of a phase III trial of an invented medicinal product (Orvandel Biosciences, ORV-5120-304 CALANQUE), with sites in France and in the United Kingdom, a contract research organisation (`CRO`), two vendors (`VENDOR`) and a short summary in French. It has its own lists in `lists/` and its ground truth in `expected/`; participant pattern `304-NN-NNN`.

It is a synopsis, not a protocol: trial identification, rationale, objectives and estimands, overall design, population, intervention, schema, schedule of activities, safety, statistics, organisation. The elements of the design follow the synopsis of the ICH M11 protocol template; no text is taken from it.

It was written on 30 December 2026, after the detection rules of the same change, to measure them on a document that they were not written with. Every organisation, product, study, site, person, address, identifier and date is invented; the towns are real. The ground truth format is described in the [STUDY-99 README](../study99/README.md).

| Path | Content |
| --- | --- |
| `generate.py` | Deterministic generator of `source/` and `expected/` |
| `lists/` | Study denylist and allowlist |
| `source/protocol-synopsis-en.docx` | Protocol synopsis |
| `expected/protocol-synopsis-en.docx.json` | Ground truth |

## Companion documents

`companion/` holds the other documents that the study produces, in English, written on 31 December 2026 without running the detection on them. They use the lists of the study; `text/` is their text in a light markup, `values.txt` the values added for them, `source/` and `expected/` the generated documents and their ground truth. Every value is invented.

| File | Content |
| --- | --- |
| `investigator-list.xlsx` | List of investigators |
| `monitoring-visit-report_site15.docx` | Monitoring visit report |
| `follow-up-letter_site15.docx` | Follow-up letter to the investigator |
| `newsletter-01.docx` | Newsletter to the sites |
| `progress-report.docx` | Progress report |
| `participant-information-sheet.docx` | Participant information and consent form (United Kingdom), with the data protection section |
| `site-initiation-slides.docx` | Support of a site initiation visit, one page per slide |

```
uv run --with python-docx python tests/fixtures/companion.py tests/fixtures calanque
```

## Regenerating

```
uv run --with python-docx python tests/fixtures/calanque/generate.py tests/fixtures/calanque
```
