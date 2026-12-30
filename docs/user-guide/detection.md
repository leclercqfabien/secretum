# Detection

Secretum v1.0 detects values in "light mode": denylists, its own regular expressions, and Presidio with the French spaCy model. It needs no PyTorch, no eds-pseudo and no Hugging Face account (FR-04). Detection gives the same result every time for the same file, lists and configuration (FR-08).

## What is detected

| Method | Category | What |
| --- | --- | --- |
| Denylist | as in the list | Every occurrence of every term and variant (FR-03), see [lists](lists.md) |
| Pattern | `EMAIL` | E-mail addresses |
| Pattern | `PHONE` | French numbers (`01 99 00 41 27`, `+33 5 36 49 21 08`, `0033…`), international numbers with `+` or `00` (`+41 22 123 45 67`, `0041 22 123 45 67`) |
| Pattern | `NIR` | French social security numbers, only with a valid key (Corsica included) |
| Pattern | `ID` | SIREN, SIRET (Luhn key), IBAN (ISO 13616 key), RPPS (11 digits, only with the word "RPPS" within 30 characters on the same line) (FR-68). An 11-digit number that may be an RPPS number (starting with 10, valid key) but has no "RPPS" nearby is not replaced: it is reported so that you check it by hand. Digits may be grouped with ordinary, no-break or narrow no-break spaces; an IBAN followed by a word (`BIC`, `EUR`) is still found |
| Pattern | `POSTCODE` | French postcodes followed by a town name, or after "CP" or "code postal" |
| Pattern | `ADDRESS` | Number, street type (rue, avenue, impasse, allée, cours…) and street name, digits included ("rue du 8 Mai 1945") |
| Pattern | `DATE` | `12/01/2027`, `12.01.2027`, `2027-01-12`, `02/2027`; "12 janvier 2027", "1er février 2027", "vendredi 9 avril 2027", "du 3 au 9 avril 2027", "dix avril deux mille vingt-sept", "mars 2028"; "January 12, 2027", "JANUARY 12, 2027", "12 January 2027", "March 2028"; American `04/16/2027`; clinical `12-JAN-2027`, `12JAN2027`, `12 JAN 2027`, `05-févr-2027`; `2027/01/12` (FR-02). A numeric date is taken as day/month or month/day, whichever is valid: it is replaced either way |
| Pattern | `PATIENT` | Participant numbers following the study pattern, also when glued to letters or an underscore (`ECG_202-03-001.pdf`) (FR-67) |
| Column | `PERSON` | The whole cell (letters only, at most 80 characters) of a table column headed only with name words: `NOM`, `Prénom`, `Nom et prénom`, `NOM_PRENOM`, `Patient name`… but not `Nom du centre` or `Site name`. `Nom d'épouse`, `Prénom usuel`, `Principal Investigator Name` are name columns too, and in a two-column Word table the label in the first cell counts (`Nom du patient | BRÉVANNES`). `N/A`, `Inconnu`, `Oui`, `Non renseigné`, `Sans objet`, `À compléter` are not names; allowlisted terms stay; a denylist term keeps its own code (FR-71, FR-70) |
| Pattern | `INITIALS` | Initials next to a participant number on the same line or in the next CSV cell, or in a table column headed "Initiales" or "Initials" (FR-69). Common clinical acronyms (`RAS`, `EIG`, `ECG`, `SAE`, `IRM`…) and the start of a longer word in capitals are not taken as initials |
| Presidio | `PERSON`, `LOCATION` | Person and place names found by the French spaCy model, line by line |

Each detection records its category, its method (`denylist`, `pattern:<name>`, `presidio:<entity>`) and its position (FR-07).

## Words that are not proposed (FR-74)

The language model takes some headings and labels for names or places. Secretum does not propose them when they stand alone:

- `Audit`, `Centre(s)`, `Champ(s)`, `Critère(s)`, `List(e)`, `Montant`, `Président(e)`, `Signature(s)`, `Téléphone`;
- visit numbers (`S12`, `V3`, `J28`), a phase numeral after "phase" ("phase II") and courtesy titles alone (`Dr`, `Monsieur`), but not `S001`, which may be a subject number, nor `Mme Le`, which may be a name;
- the names that Word gives to its own styles (`Quote Char`, `Strong`). Styles named by a user are still read.

After a courtesy title, the word is still proposed: "M. Champ" may be a person. A denylist term is always replaced, even if it is one of these words. If someone in your study bears one of these names, add it to the study denylist.

## Countries (FR-77)

Country names, in French or in English ("France", "États-Unis", "UK"), are not proposed as places. Cities, regions and addresses still are; a place that holds more than the country ("Lyon, France") is proposed whole.

A country name that may be the name of a person is still proposed: after a title ("Mme France"), just before or after a word with a capital letter ("France Martin", "MARTIN France"), after a surname in capitals and a comma ("MARTIN, France"), after a label ("Prénom : France"), or beside a name. After a surname in small letters and a comma ("Martin, France"), it is not, because a city is written the same way ("Lyon, France"): look at the names of your document. Chad, Dominique, Georgia, Jordan and Maurice are always proposed, because they are above all first names. To replace a country in a study, add it to the study denylist, which always wins.

## Participant numbers (FR-67)

Each study defines the shape of its participant numbers in `<STUDY>/study.toml`:

```toml
participant_pattern = "202-NN-NNN"
```

`N` stands for a digit, `A` for a capital letter; any other character is literal. The quotes are straight quotes. A study without a pattern is reported by the first step of `neutralise` and in the run report, and its participant numbers are not detected (FR-80). [Create a study](new-study.md) asks for this format.

## Allowlist and overlaps

The allowlist then removes pattern and Presidio detections that lie inside an allowlisted term; denylist detections are always kept (FR-05).

When two detections overlap, the longest wins; at equal length, the denylist wins (FR-70). For example, `e.strasser@velmorance.example` becomes one `{EMAIL_…}` code, and no part of the sponsor name remains. When two detections only partly overlap, the part of the shorter one that the longer does not cover is replaced on its own, so no fragment stays in clear text. A name found by Presidio with a courtesy title ("Dr Sofiane Belkadi", "M. le Dr Sofiane Belkadi") still takes the denylist code of the name: the title is not counted.

## Known limitations

- Outside name columns, Presidio misses some names (names in capitals, first names alone) and finds some false names (medical eponyms, acronyms). The allowlist and the human review (batch 2) correct them.
- A year alone ("en 2027") and ages are not detected in v1.0 (ages: FR-09, v1.1).
- A 9-digit number with a valid Luhn key is reported as a SIREN number even when it is something else: Secretum prefers to replace too much.

## No network

The spaCy model is installed once by the installer and loaded from the installed package. Presidio's model download is never called. Presidio's e-mail recogniser is not used, and `tldextract`, which it relies on, is set to use the public suffix list bundled with it, without download (SR-08).
