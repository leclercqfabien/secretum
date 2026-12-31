# MARJOLAINE test study

Fourth fictitious study of the Secretum test set (SRS TR-10): the complete protocol, in English, of a phase III trial of an invented medicinal product against gout flares (Dravenholt Biopharma, DVH-417-305 MARJOLAINE), with sites in France, Belgium, Germany, Spain and the United Kingdom, a contract research organisation (`CRO`) and three vendors (`VENDOR`). It has its own lists in `lists/` and its ground truth in `expected/`; participant pattern `305-NN-NNN`.

The document has the title page, the 14 sections and the numbered headings of the ICH M11 protocol template (final version, November 2025), and covers the contents that Appendix B of ICH E6(R3) asks of a protocol. Only the headings come from the template.

It was written on 30 December 2026 to measure the detection. Its author did not read the detection code or its word lists, and did not run the detection on it. Every organisation, product, study, site, person, address, identifier and date is invented; the towns are real. Web searches of the invented company, vendor, product, site and personal names found no match. French, British and German telephone numbers are in the ranges reserved for fiction. The ground truth format is described in the [STUDY-99 README](../study99/README.md).

| Path | Content |
| --- | --- |
| `protocol.md` | Text of the protocol, in a light markup |
| `generate.py` | Deterministic generator of `source/` and `expected/`; holds the list of the values to replace and to keep |
| `lists/` | Study denylist and allowlist |
| `source/protocol-ich-m11.docx` | Protocol, 33 pages |
| `expected/protocol-ich-m11.docx.json` | Ground truth |

Some values are in a header, a footer, footnotes, a comment, tracked changes, a hyperlink, a field, a text box, a picture description and the document properties. One value in four is split over two Word runs.

## Companion documents

`companion/` holds the other documents that the study produces, in English, written on 31 December 2026 without running the detection on them. They use the lists of the study; `text/` is their text in a light markup, `values.txt` the values added for them, `source/` and `expected/` the generated documents and their ground truth. Every value is invented.

| File | Content |
| --- | --- |
| `protocol-synopsis.docx` | Synopsis of the protocol |
| `investigator-list.xlsx` | List of investigators |
| `DVH-417-305_monitoring-visit-report_site28.docx` | Monitoring visit report; the file name holds the study code |
| `newsletter-02.docx` | Newsletter to the sites |
| `progress-report.docx` | Progress report |
| `participant-information-sheet.docx` | Participant information and consent form (United Kingdom), with the data protection section |
| `site-initiation-slides.docx` | Support of a site initiation visit, one page per slide |
| `training-and-delegation-log.xlsx` | Training and delegation log of a site |

```
uv run --with python-docx python tests/fixtures/companion.py tests/fixtures marjolaine
```

## Regenerating

```
uv run --with python-docx python tests/fixtures/marjolaine/generate.py tests/fixtures/marjolaine
```
