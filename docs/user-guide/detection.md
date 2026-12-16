# Detection

Secretum v1.0 detects values in "light mode": denylists, its own regular expressions, and Presidio with the French spaCy model. It needs no PyTorch, no eds-pseudo and no Hugging Face account (FR-04). Detection gives the same result every time for the same file, lists and configuration (FR-08).

## What is detected

| Method | Category | What |
| --- | --- | --- |
| Denylist | as in the list | Every occurrence of every term and variant (FR-03), see [lists](lists.md) |
| Pattern | `EMAIL` | E-mail addresses |
| Pattern | `PHONE` | French numbers (`01 99 00 41 27`, `+33 5 36 49 21 08`, `0033…`), international numbers |
| Pattern | `NIR` | French social security numbers, only with a valid key (Corsica included) |
| Pattern | `ID` | SIREN, SIRET (Luhn key), IBAN (ISO 13616 key), RPPS (11 digits with Luhn key, or after "RPPS") (FR-68) |
| Pattern | `POSTCODE` | French postcodes followed by a town name, or after "CP" or "code postal" |
| Pattern | `ADDRESS` | Number, street type (rue, avenue, impasse, allée, cours…) and street name |
| Pattern | `DATE` | `12/01/2027`, `12.01.2027`, `2027-01-12`, `02/2027`; "12 janvier 2027", "1er février 2027", "vendredi 9 avril 2027", "du 3 au 9 avril 2027", "dix avril deux mille vingt-sept", "mars 2028"; "January 12, 2027", "12 January 2027", "March 2028" (FR-02) |
| Pattern | `PATIENT` | Participant numbers following the study pattern (FR-67) |
| Column | `PERSON` | The whole cell of a table column headed as a name: `NOM`, `Prénom`, `Nom de naissance`, `Last name`… but not `Nom du centre` (FR-71) |
| Pattern | `INITIALS` | Initials next to a participant number on the same line, or in a table column headed "Initiales" or "Initials" (FR-69) |
| Presidio | `PERSON`, `LOCATION` | Person and place names found by the French spaCy model, line by line |

Each detection records its category, its method (`denylist`, `pattern:<name>`, `presidio:<entity>`) and its position (FR-07).

## Participant numbers (FR-67)

Each study defines the shape of its participant numbers in `<STUDY>/study.toml`:

```toml
participant_pattern = "202-NN-NNN"
```

`N` stands for a digit, `A` for a capital letter; any other character is literal. A study without a pattern is reported in the run report, and its participant numbers are not detected.

## Allowlist and overlaps

The allowlist then removes pattern and Presidio detections that lie inside an allowlisted term; denylist detections are always kept (FR-05).

When two detections overlap, the longest wins; at equal length, the denylist wins (FR-70). For example, `e.strasser@velmorance.example` becomes one `{EMAIL_…}` code, and no part of the sponsor name remains. A name found by Presidio with a courtesy title ("Dr Sofiane Belkadi") still takes the denylist code of the name: the title is not counted.

## Known limitations

- Outside name columns, Presidio misses some names (names in capitals, first names alone) and finds some false names (medical eponyms, acronyms). The allowlist and the human review (batch 2) correct them.
- A year alone ("en 2027") and ages are not detected in v1.0 (ages: FR-09, v1.1).
- A 9-digit number with a valid Luhn key is reported as a SIREN number even when it is something else: Secretum prefers to replace too much.

## No network

The spaCy model is installed once by the installer and loaded from the installed package. Presidio's model download is never called. Presidio's e-mail recogniser is not used, and `tldextract`, which it relies on, is set to use the public suffix list bundled with it, without download (SR-08).
