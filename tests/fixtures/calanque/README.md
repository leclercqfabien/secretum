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

## Regenerating

```
uv run --with python-docx python tests/fixtures/calanque/generate.py tests/fixtures/calanque
```
