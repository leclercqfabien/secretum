# Create a study (FR-79)

Each study has a folder of its own in the data folder (`~/IA/Secretum` by default), with its lists, its settings and its runs. Creating a study is a human-only operation: you confirm it with Touch ID or your session password (SR-06, SR-07).

## From the Finder

1. Right click on a document of the study, then **Quick Actions > Secretum – Neutralise**.
2. In the list of studies, choose the last item, **New study…**.
3. Answer the seven questions. Leave an answer empty if you have nothing to give (`N/A` or "none" is not accepted); **Cancel** stops, and nothing is created.
4. Read the summary, choose **Continue**, then confirm with Touch ID.

Secretum creates the study and goes on with your document. If you gave no term at all, it stops there instead, and the Finder shows the empty denylist: nothing of the sponsor would be found.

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

A term already in the common denylist is not written again; the summary says how many.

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

The codes `CRO` and `VENDOR` are for the contract research organisation and the other service providers (laboratory, data capture): add them in `denylist.txt` ([format](lists.md)).

TextEdit may write curly quotes (`“ ”`): Secretum then refuses the file and says so. Turn them off in **Edit > Substitutions > Smart Quotes**.

A folder made in the Finder can be read by other accounts of the Mac: Secretum makes it private at the first run (SR-02).

## A study is not in the list (FR-80)

The list shows only the folders that hold a `denylist.txt` and whose name is allowed; it gives the number of folders left out. Check that the file is named exactly `denylist.txt` (not `denylist.txt.rtf`), and that the folder name has no space and no accent.
