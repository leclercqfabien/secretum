# Detection

Secretum v1.0 detects values in "light mode": denylists, its own regular expressions, a list of French towns and hospitals, the labels of the document, and Presidio with the French and English spaCy models. It needs no PyTorch, no eds-pseudo and no Hugging Face account (FR-04). Detection gives the same result every time for the same file, lists and configuration (FR-08).

## What is detected

| Method | Category | What |
| --- | --- | --- |
| Denylist | as in the list | Every occurrence of every term and variant (FR-03), see [lists](lists.md) |
| Pattern | `EMAIL` | E-mail addresses |
| Pattern | `PHONE` | French numbers (`01 99 00 41 27`, `+33 5 36 49 21 08`, `0033…`), international numbers with `+` or `00` (`+41 22 123 45 67`, `0041 22 123 45 67`), and national numbers of other countries: groups that start with a zero (`07700 900 264`, `030 23125 736`), or any number after "Tel.", "Phone", "Mobile", "Fax"… (FR-89) |
| Pattern | `NIR` | French social security numbers, only with a valid key (Corsica included) |
| Pattern | `ID` | SIREN, SIRET (Luhn key), IBAN (ISO 13616 key), RPPS (11 digits, only with the word "RPPS" within 30 characters on the same line) (FR-68). An 11-digit number that may be an RPPS number (starting with 10, valid key) but has no "RPPS" nearby is not replaced: it is reported so that you check it by hand. Digits may be grouped with ordinary, no-break or narrow no-break spaces; an IBAN followed by a word (`BIC`, `EUR`) is still found |
| Pattern | `POSTCODE` | French postcodes followed by a town name, or after "CP" or "code postal". Postcodes of other countries: British (`NR9 9ZZ`), any number after "Postal code", "ZIP" or "PLZ", and, when a street or a country confirms it, Dutch (`Damrak 4, 1012 AB Amsterdam`), with a country prefix (`Hafenweg 3, D-20099 Hamburg`) or in four or five digits (`8210 Aarhus, Denmark`). You must [decide](review-file.md) for the others, because a year, a quantity or a code may look the same: `Kaaiweg 57, 2018 Antwerpen`, `1012 AB Amsterdam` alone, `P-1234 Protocol`. A dose (`5000 IU Heparin`) is not taken for a postcode. The number is replaced in the address only, not elsewhere in the document (FR-89) |
| Pattern | `ADDRESS` | Number, street type (rue, avenue, impasse, allée, cours…) and street name, digits included ("rue du 8 Mai 1945"). Streets of other countries need a [decision](review-file.md): a number with a usual street word (`17 Fennel Street`, `Bahnhofstraße 5`, `Calle Mayor 8`), or a name with a number just before a postcode (FR-89) |
| Pattern | `LOCATION` | The town beside a postcode or a street of another country (`8210 Aarhus, Denmark`), with a decision. The language models find other towns (FR-89) |
| Pattern | `DATE` | `12/01/2027`, `12.01.2027`, `2027-01-12`, `02/2027`; "12 janvier 2027", "1er février 2027", "vendredi 9 avril 2027", "du 3 au 9 avril 2027", "dix avril deux mille vingt-sept", "mars 2028"; "January 12, 2027", "JANUARY 12, 2027", "12 January 2027", "March 2028"; American `04/16/2027`; clinical `12-JAN-2027`, `12JAN2027`, `12 JAN 2027`, `05-févr-2027`; `2027/01/12`; dates joined, `12/01/2027-15/01/2027`, `12/01-15/01/2027`, `12-15/01/2027` (FR-02). A numeric date is taken as day/month or month/day, whichever is valid: it is replaced either way |
| Pattern | `PATIENT` | Participant numbers following the study pattern, also when glued to letters or an underscore (`ECG_202-03-001.pdf`) (FR-67) |
| Pattern | `DATE` | A year of birth in a sentence: `née en 1950`, `born in 1950`, `né à Rennes en 1950`, `Year of birth: 1950`. It is replaced only there; any other year alone stays in clear text (FR-02) |
| Column | `POSTCODE` | A cell of a column headed `Code postal`, `CP`, `Postcode`, `Postal code`, `ZIP` or `PLZ`, when it holds only a postcode, of any country: 4 to 10 capitals and digits (`35200`, `5004`, `D-34117`). It is replaced only in such cells (FR-01) |
| Column | `DATE` | A year alone (`1959`) in a column whose header speaks of a date, a year or a birth: `Year of birth`, `Année de naissance`, `Date of diagnosis`, but not `Patients per year`. It is replaced only in such cells (FR-02) |
| Column | `PERSON` | The whole cell (letters only, at most 80 characters) of a table column headed only with name words: `NOM`, `Prénom`, `Nom et prénom`, `NOM_PRENOM`, `Patient name`… but not `Nom du centre` or `Site name`. `Nom d'épouse`, `Prénom usuel`, `Principal Investigator Name` are name columns too, and in a two-column Word table the label in the first cell counts (`Nom du patient | BRÉVANNES`). `N/A`, `Inconnu`, `Oui`, `Non renseigné`, `Sans objet`, `À compléter` are not names; allowlisted terms stay; a denylist term keeps its own code (FR-71, FR-70) |
| Pattern | `INITIALS` | Initials next to a participant number on the same line or in the next CSV cell, or in a table column headed "Initiales" or "Initials" (FR-69). Common clinical acronyms (`RAS`, `EIG`, `ECG`, `SAE`, `IRM`…) and the start of a longer word in capitals are not taken as initials |
| Presidio | `PERSON`, `LOCATION` | Person and place names found by the spaCy model of the language of the document, line by line |
| List | `LOCATION`, `SITE` | French towns that have a hospital, and French hospitals ([below](#french-towns-and-hospitals-fr-82)) |
| Rule | `SITE`, `SPONSOR`, `CRO`, `VENDOR`, `PERSON` | Establishments, organisations and persons that the document names itself ([below](#names-given-by-the-document-fr-83)) |

Each detection records its category, its method (`denylist`, `pattern:<name>`, `list:<name>`, `rule:<name>`, `presidio:<entity>`) and its position (FR-07).

## French or English (FR-04)

Secretum finds the main language of the document, French or English, from its most frequent small words, and reads the document with the model of that language. A paragraph that is clearly in the other language, such as a French summary in an English protocol, is read with the other model. In an English document, names of two words or more are also looked for with the French model, which knows French names better. The run report gives the language.

A document in another language is read as one of these two: its names are less well found. Fill in the denylist with care, and read the whole result.

## French towns and hospitals (FR-82)

For a study with sites in France, Secretum looks for the towns that have a hospital and for the hospitals, from the national register of health establishments (FINESS, open data; copy supplied with Secretum, never downloaded when you use it):

- a town, written with a capital letter: "Rennes", "RENNES", "La Rochelle", "du Mans"; not after a title ("Dr Laval" is a person);
- a hospital, with a word such as "CHU", "Hôpital" or "Clinique" before a town or a known name ("CHU de Rennes", "Hôpital Pontchaillou"), or "Hospital" after a town ("Rennes University Hospital").

A town whose name is also a common word, a first name, a common surname or an acronym ("Tours", "Vienne", "Nancy", "Beaumont", "Gap") is proposed too, but you must [decide](review-file.md): in "le sens de la rotation", "sens" is not a town. If you accept it, only the places where it has a capital letter are replaced.

Not every hospital is in the register under its usual name: put your sites in the study denylist, which gives each one its own code. To leave a town or a hospital in clear text in every document of the study, add it to the [allowlist](lists.md).

If the study has no site in France, write this in `<STUDY>/study.toml`, and these lists are not used:

```toml
sites_in_france = false
```

Without this line, they are used. The run report says it.

## Names given by the document (FR-83)

A small company or a site abroad is on no list. Secretum reads what the document says of it, in French and in English:

- an establishment, with a word such as "Centre hospitalier", "Clinique", "Institut", "Hospital" or "Infirmary" and a name with capital letters: "Institut pelvien de Valcourt", "Thornwick Infirmary". Beside a hospital of the list above, the words that follow are proposed apart: in "CHU de Rennes Montclair", "CHU de Rennes" is replaced and "Montclair" needs a decision. The model does not always see a person there: in "Le CHU Rennes Jean Dupont a signé", "Jean Dupont" is proposed as a site; change its family in the review;
- the value beside a label in a table, below a column header, or after a label on a line ("Promoteur : …"): sponsor, CRO, central laboratory, supplier, site, centre investigateur, investigator, coordonnateur, project manager…; or after a phrase ("sponsored by …");
- for a company, its shorter names: "Castelrive Clinical Research" also gives "Castelrive".

These terms are then looked for in the whole file. You must [decide](review-file.md) on each one: Secretum only knows where it stands. A name of a single word is replaced only where it has a capital letter. To give a term its own code in every document of the study, add it to the study [denylist](lists.md): Secretum never does it for you.

## Words that are not proposed (FR-74)

The language model takes some headings and labels for names or places. Secretum does not propose them when they stand alone:

- `Audit`, `Centre(s)`, `Champ(s)`, `Critère(s)`, `List(e)`, `Montant`, `Président(e)`, `Signature(s)`, `Téléphone`;
- visit numbers (`S12`, `V3`, `J28`), a phase ("Phase III", or "II" after "phase") and courtesy titles alone (`Dr`, `Monsieur`), but not `S001`, which may be a subject number, nor `Mme Le`, which may be a name;
- the label of a part of the document (`Annex B`, `Table 3`), and English headings alone: `Annex`, `Appendix`, `Background`, `Biostatistician`, `Investigator(s)`, `Item`, `Monitor`, `Participant(s)`, `Patient(s)`, `Sponsor`, `Visit(s)`;
- English and French headings and job titles alone: `Summary`, `Résumé`, `Committees`, `Comité(s)`, `Example`, `Exemple`, `Concomitant`, `Glossary`, `Abbreviations`, `References`, `Synopsis`; `Urologist`, `Cardiologue`, `Lead statistician` (medical specialties and trades of a study);
- the title of a numbered heading or of an annex, when its words are also written in lower case in the document ("Annex B. Example"). In "Annex B. Jane Roe", only the name is proposed;
- the names that Word gives to its own styles (`Quote Char`, `Strong`). Styles named by a user are still read.

The "Declaration of Helsinki" ("Déclaration d'Helsinki") also stays in clear text in every study, as if it were in your allowlist (FR-05). "Helsinki" alone is still proposed as a town. The word "SIRET" stays too; the numbers are replaced.

After a courtesy title, the word is still proposed: "M. Champ" may be a person. A denylist term is always replaced, even if it is one of these words. If someone in your study bears one of these names, add it to the study denylist.

## Countries (FR-77)

Country names, in French or in English ("France", "États-Unis", "UK"), are not proposed as places. They tell the reader the context, so they stay in clear text, also at the end of a longer place: in "Lyon, France", only "Lyon" is replaced. A country is not proposed as a term of a new study either. Cities, regions and addresses still are.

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

- A street of another country without a usual street word is found only before a postcode ("Lindenkamp 162, 34117 Kassel"). A street without a number is not found. A town alone, far from a postcode or a street, is found only if it is on the French list or if the language model knows it: "Aarhus" alone may be missed. Add them in the review.
- A range of two months without a space ("01/2027-12/2027") stays in clear text, also in the history of a patient. In a patient document, add it in the review.
- A postcode of another country without a country, a prefix, a label or a street near it (`2018 Antwerpen`), and a national telephone number that does not start with a zero and has no label (`86 12 34 56`), are not detected: too many other numbers look like them. Add them in the review.
- The names of the product and of the study have no form that can be recognised: only the denylist finds them. The sponsor, the service providers and the sites are found only where a label or a usual word names them.
- Outside name columns, Presidio misses some names (names in capitals, first names alone) and finds some false names (medical eponyms, acronyms). The allowlist and the human review (batch 2) correct them.
- A postcode or a year alone in its cell, when a title stands above the table (the header is then not in the first row) or when the header does not say what the column holds: add it in the review.
- A year alone in a sentence ("en 2027", "depuis 2019"), except after a word of birth ("née en 1950", "born in Lyon in 1950"), and ages are not detected in v1.0 (ages: FR-09, v1.1).
- A 9-digit number with a valid Luhn key is reported as a SIREN number even when it is something else: Secretum prefers to replace too much.

## No network

The spaCy models are installed once by the installer and loaded from the installed packages. Presidio's model download is never called. Presidio's e-mail recogniser is not used, and `tldextract`, which it relies on, is set to use the public suffix list bundled with it, without download (SR-08).
