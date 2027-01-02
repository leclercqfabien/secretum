# Review the lists when a source document changes (FR-15)

The denylist of a study is only as good as the documents it was written from. When one of them changes, the names that arrive with it are not in the list, and Secretum replaces them only if the detection finds them. Review the lists **before** you neutralise the new version of the document.

## When

| What happens | What may be missing |
| --- | --- |
| Protocol amendment, new version of the synopsis | New name or code of the product, new acronym, new service provider |
| New list of sites, site opened or closed | Site, town, principal investigator |
| Change of investigator, coordinator or project manager | Name of the person |
| New contract, new CRO or laboratory, company renamed or bought | Company, short name, former name |
| New document type in the study (first monitoring report, first listing) | Names of the monitors, format of the participant numbers |

## How

1. Open **Secretum**. In **My studies**, click **Complete…** beside the study, and drop the new documents ([Complete a study](new-study.md#complete-a-study)). Without the application, open `denylist.txt` with TextEdit ([format](lists.md)).
2. Read each family. Tick the new terms that are confidential. A new spelling of a term of the study goes with that term, so that it gets the same code.
3. Compare with the list of changes of the document itself (summary of changes of the amendment, date of the list of sites): for each name it brings, check that it is in the study. Secretum proposes only what it recognises: add the others with **Add a term…**.
4. **Keep the old terms.** A site that closed, an investigator who left and a former company name are still written in the older documents. Never give the code of an old term to a new one: restore would put back the wrong name in the documents already neutralised.
5. Read the allowlist of the study, `allowlist.txt`: a term that is now the name of a person, a site or a company of the study must leave it. A term in both lists is replaced, with a warning.
6. Confirm with Touch ID.
7. Neutralise one of the new documents, and read the whole text in the review. What you add there can be kept for the study at the end ([Complete the study](neutralise.md#complete-the-study)).

A review that waited before the change must be started again, because the lists have changed.

## What is recorded

Each version of a list is kept in `history/`, with the date, the account and the hash, and each run report gives the versions used ([Versions and history](lists.md#versions-and-history-fr-11)). To keep a record of the review itself, note in your study file the date, the document that changed with its version, and your name. Do not write the terms there.
