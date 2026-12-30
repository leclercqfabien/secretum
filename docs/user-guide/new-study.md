# Create and complete a study (FR-79, FR-84 to FR-86)

Each study has a folder of its own in the data folder (`~/IA/Secretum` by default), with its lists, its settings and its runs. Creating or completing a study is a human-only operation: you confirm it with Touch ID or your session password (SR-06, SR-07).

## In the window of Secretum

Open **Secretum**: the window shows **My studies**. Click **New study…**. When you [neutralise a document](neutralise.md) whose study does not exist yet, **New study…** starts from this document.

1. Give the name of the study. Nothing else is required: you can complete the study later, when you know more.
2. Drop the documents that you have: a protocol, a synopsis, a list of sites. Word, Excel, CSV and text files are read, on your Mac only.
3. Leave **Sites in France** ticked if the study has some: the French towns and hospitals are then looked for ([detection](detection.md#french-towns-and-hospitals-fr-82)).
4. Click **Find the terms**. Secretum shows what it found, by family: sponsor, CRO, service providers, products, study, sites, investigators, other persons, towns, other terms.
5. Read each family. A line that is ticked will always be neutralised in this study. A line **To check** is not ticked: tick it only if it is confidential.
6. Click **Create the study with Touch ID**. The request of macOS gives the name of the study and the number of terms.

Each line gets one code, whatever the spelling. This is why the lines matter:

- **Group** the lines that name the same person or thing;
- **Separate** a line that holds the names of two persons: one code for both would put back the wrong name on restore;
- **Edit…** a line to correct it or to add a spelling, one on each line;
- **Move to** another family, if Secretum chose the wrong one;
- **Add a term…** for what the documents do not say.

**Participant numbers**, at the bottom of the families, holds the format of the numbers: `N` for a digit, `A` for a letter. Secretum fills it in when it finds numbers in the documents.

Secretum only proposes. It can miss a term that nothing in the document points to, so read the families even when they look complete.

The study created, **Neutralise** goes on with the document you started from.

## Complete a study

In **My studies**, each study shows its number of terms and its families still empty, except those that you said the study does not have ([neutralise a document](neutralise.md#complete-the-study)). Click **Complete…** at any time, for example when the list of sites arrives:

- add documents, or click **Continue without document**;
- the terms already in the study are shown with their code. They do not change, so a document neutralised before can still be restored;
- a new spelling of a term of the study is shown as **Other spelling of…** and gets the same code. To do it yourself, select the new line and the line of the study, then **Group**.

To correct or remove a term of the study, open `denylist.txt` ([below](#change-a-study-or-create-it-by-hand)). If the file is changed while the window is open, the window refuses to save: open the study again.

## Without the application

If you installed Secretum with the Terminal only, **New study…** in the Finder asks the seven questions below in dialogs. Leave an answer empty if you have nothing to give (`N/A` or "none" is not accepted); **Cancel** stops, and nothing is created. Secretum creates the study and goes on with your document. If you gave no term at all, it stops there instead, and the Finder shows the empty denylist: nothing of the sponsor would be found.

## In a terminal

```
secretum new-study
```

The questions are the same. The terms are confidential: they are typed when Secretum asks for them, never on the command line, which would keep them in the shell history. With `--dialog`, the questions are asked in dialogs, and no document is needed.

## The questions

| Question | Example | What it becomes |
| --- | --- | --- |
| Name of the study folder | `STUDY-99` | The folder. Letters without accent, digits, `.`, `-` and `_`, no space; it starts with a letter or a digit. |
| Format of the participant numbers | `202-NN-NNN` | `participant_pattern` in `study.toml`: `N` for a digit, at least two, `A` for a capital letter. Without it, participant numbers are not detected. |
| Sponsor | `Velmorance Pharma \| Velmorance` | `{SPONSOR}` |
| Product | `VLM-2817 ; tirvoplatide` | `{PRODUCT_0001}`, `{PRODUCT_0002}` |
| Study number and acronym | `VLM-2817-202 \| PERSÉE` | `{STUDY}` |
| Sites | `Clinique des Tilleuls ; Hôpital Sainte-Aldegonde` | `{SITE_01}`, `{SITE_02}` |
| Investigators | `Jean-Baptiste Petit \| Pr Petit` | `{INVESTIGATOR_01}` |

Separate several terms with `;` (a comma does not separate: `Petit, Martin` is one term), and the other spellings of the same term with `|`. All the spellings of a term get the same code, and restore puts back the first one.

An answer that cannot be used is asked again with the reason, three times at most. In particular, one spelling cannot belong to two terms: with two investigators named Petit, `Dr Petit` would not say which one to put back.

A term already in the common denylist is not written again; the summary says how many. In the window, it is not proposed; another spelling of it is proposed as a term of the study, with its own code.

## What is created

The folder is private (mode 0700). A folder that already exists is never changed: choose another name.

| File | Content |
| --- | --- |
| `denylist.txt` | The terms you typed ([format](lists.md)) |
| `allowlist.txt` | Empty: the terms never to replace |
| `study.toml` | The settings of the study |
| `history/` | The versions of the lists |

Read `denylist.txt` and complete it before the first real use: a term that is not in it is replaced only if the detection finds it.

## Change a study, or create it by hand

Open the files with TextEdit, as plain text (**Format > Make Plain Text**). In `study.toml`, the format goes between straight quotes:

```toml
participant_pattern = "202-NN-NNN"
```

If the study has no site in France, add this line, without quotes, so that French towns and hospitals are not looked for ([detection](detection.md#french-towns-and-hospitals-fr-82)):

```toml
sites_in_france = false
```

If the study has no CRO, for example, `not_applicable = ["CRO"]` stops the reminder of the window; it has no effect on the detection.

The codes `CRO` and `VENDOR` are for the contract research organisation and the other service providers (laboratory, data capture): add them in `denylist.txt` ([format](lists.md)).

TextEdit may write curly quotes (`“ ”`): Secretum then refuses the file and says so. Turn them off in **Edit > Substitutions > Smart Quotes**.

A folder made in the Finder can be read by other accounts of the Mac: Secretum makes it private at the first run (SR-02).

## A study is not in the list (FR-80)

The list shows only the folders that hold a `denylist.txt` and whose name is allowed; it gives the number of folders left out. Check that the file is named exactly `denylist.txt` (not `denylist.txt.rtf`), and that the folder name has no space and no accent.
