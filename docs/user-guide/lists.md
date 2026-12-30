# Denylists and allowlists

Denylists are confidential documents: they name the sponsor, the product, the sites and the investigators. Allowlists are not: their terms stay in clear text in the files you send, so never put a confidential term in one. Both live in the data root, never in the repository, protected by FileVault and the folder permissions (SR-02).

## Files

| File | Content |
| --- | --- |
| `common/denylist.txt` | Terms to replace in every study (optional) |
| `common/allowlist.txt` | Terms never to replace in any study: medical terms, scale names, public substance names (optional) |
| `<STUDY>/denylist.txt` | Terms of the study (required) |
| `<STUDY>/allowlist.txt` | Terms of the study never to replace (optional) |

A missing optional list counts as empty and is recorded with the version `absent`.

## Format (FR-10)

Each list is a UTF-8 text file, one term per line. Blank lines and lines starting with `#` are ignored.

A denylist line holds the term, its category and its code, then optionally its variants, separated by `|`:

```
# term ; category ; code ; variant | variant
Velmorance Pharma ; SPONSOR ; {SPONSOR} ; Velmorance Pharma SAS | Laboratoires Velmorance | Velmorance
Clinique des Tilleuls ; SITE ; {SITE_01}
Jean-Baptiste Petit ; INVESTIGATOR ; {INVESTIGATOR_03} ; Pr Petit | Pr J.-B. Petit
```

An allowlist line holds the term only:

```
signe de Babinski
classification NYHA
```

Categories and codes follow Appendix A and FR-21 of the SRS: `{CATEGORY}` or `{CATEGORY_N…N}`, with 2 digits for `SITE` and `INVESTIGATOR` and 4 digits for the other categories. The code's category must be the line's category. `CRO` is for a contract research organisation, `VENDOR` for another service provider (laboratory, data capture), `PERSON` for the staff of the sponsor and of the service providers, `TERM` for any other confidential term.

## How terms are matched (FR-06)

A term matches regardless of letter case, accents (`Hopital` matches `Hôpital`), spaces of any kind and line breaks (one or several), soft hyphens, a line break after a hyphen, typographic or straight apostrophes and hyphens, and surrounding punctuation, quotes or brackets. A term is never found inside a longer word: `Blanc` does not match `Blanchard`. Abbreviations and other spellings match only when they are listed as variants. Where several terms match at the same place, the longest wins.

Every occurrence of a denylist term receives the code set in the denylist, in every run of the study (FR-17).

## Allowlist (FR-05)

The allowlist is applied after detection. A value found by a pattern or by name recognition inside an allowlisted term (for example `Babinski` in `signe de Babinski`) is not replaced. If name recognition finds a longer name that overlaps an allowlisted term (for example `Pichot P` with `Pichot` allowlisted, or `Beck Morel` with `échelle de Beck` allowlisted), the allowlisted part stays and the rest is replaced only if it still holds a word of two letters or more: `Morel` is replaced, the initial `P` is not. A value found by a pattern (telephone number, identifier) that overlaps an allowlisted term is replaced whole. A denylist term is always replaced, even inside an allowlisted term; the conflict is reported.

## Validation (FR-16)

Secretum validates the lists before every use, and refuses them if:

- a line does not follow the format, or a term or variant is empty;
- a category is unknown, or a code does not follow FR-21 or does not match its category;
- one code is used on several lines, including between the common and the study denylists: write the variants of a term on its own line (`Acme ; SPONSOR ; {SPONSOR} ; Acme Holding`), so that a code always gives back one value at restore. The same line in the common and the study denylist is refused too: keep it in one of them;
- one term, or one variant, has two different codes, including between the common and the study denylists.

The error names the list and the line, never the term. A term present both in a denylist and in an allowlist is accepted with a warning: the denylist wins. The warning ("Warning: <list>, line <n>: term also in an allowlist; the denylist wins") is shown by both steps of `neutralise`, by `check --study` and by `check --run`, and written in the run report; it names the denylist and the line, never the term.

## Versions and history (FR-11)

Each list version is identified by the SHA-256 of its content, and each run records the version of every list it used.

The first time Secretum reads a new version of a list, it keeps a copy in the `history/` folder next to the list (`<list>_<date>_<hash>.txt`, mode 0600) and adds a line to `history/changes.tsv` with the date (UTC), the macOS user name, the list, the previous version and the new version. A list edited in a text editor is therefore recorded at the next run, attributed to the user running Secretum. Changes made through Secretum (list validation, from batch 2) are recorded when they are made.

To restore an earlier version, copy it from `history/` over the list; the change is recorded at the next run.
