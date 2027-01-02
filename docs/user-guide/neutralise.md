# Neutralise a document in the window (FR-87, FR-88)

Secretum finds what identifies the sponsor, the study and the people in a document, shows it to you, then writes a copy with codes in place of these values. The original document never changes, and nothing leaves your Mac.

## Start

1. Open **Secretum** and drop the document on **Neutralise a document**, or right click on it in the Finder and choose **Quick Actions > Secretum – Neutralise**. Word, Excel, CSV and text files are read ([supported files](formats.md)).
2. Choose the study of the document. If it does not exist yet, click **New study…**: the study is [created](new-study.md) from this document, then Secretum goes on.
3. Click **Find what to neutralise**. A long protocol can take a minute.

## Review

The text of the document is on the left: the body, then the headers, footers, notes, comments, properties and name of the file. The values found are marked in it. Tables are shown one cell per line, and pictures are not shown.

The list is on the right:

| Group | What it holds | What you do |
| --- | --- | --- |
| To decide | Names, places and companies that are not certain | Decide each one |
| Added | The terms that you added | Nothing; keep one in clear to take it off |
| Certain | Dates, telephone numbers, French towns and hospitals… already neutralised | Read them; keep one in clear if it is a mistake |
| Denylist, always neutralised | The terms of the lists of the study | Nothing: they cannot be kept in clear |

The values to decide and the certain values are grouped by family: sponsor, sites, persons, towns, dates… A value that does not belong to its family is often a false positive. Decide value by value: a real name can stand among the false positives.

- **Neutralise** (key N) and **Keep in clear** (key K; G on a Mac in French) apply to the lines selected. Cmd-click selects several lines. Secretum then goes to the next decision; **Undo** (Cmd-Z) takes back the last one.
- Click a value in the text to select its line. Click a line to go to its first place. A value that stands only inside a longer one ("Valcourt" in "Laurent Valcourt") is shown there when you select its line; it matters if you keep the longer one in clear.
- **A term is missing?** Select it in the text, then choose its family in **Neutralise the selected text as…**. It is neutralised everywhere in the document, whatever the capital letters and accents.
- **Wrong family?** Secretum can take the name of a software for a person. Select the line, then choose the right family in **Change the family of the lines selected…**. The value is then neutralised everywhere with a code of this family, and proposed in it for the denylist of the study. In `review.xlsx`, it is rejected in its row and written on the Add sheet.
- **Neutralised document** shows the text with the codes. It helps you to decide; the file itself is made, then checked, when you apply.

A decision applies to every place where the value stands: check that they all are the same person or place. The rules are those of the [review file](review-file.md).

Secretum can miss a name. Read the text, not only the list.

## Finish later

**Finish later** keeps your decisions. The review waits on the home screen, under **Reviews to finish**: click **Resume**. Decisions are kept in `review.xlsx`, in the folder of the run, so you can also finish in Numbers or Excel.

- If the lists or settings of the study changed since, or if Secretum was updated, the review cannot be resumed: it is marked **out of date**. Click **Neutralise again**: a new review starts from the copy of the document, without the decisions already taken. Then delete the old one.
- A document marked **checked, not exported yet** passed the check, but the outputs folder could not be written: click **Export…**.
- **Delete…** deletes a review that you do not want to finish, with its copy of the document, after Touch ID. Your document is not touched.

## Apply

**No file is made before you click Apply with Touch ID**, even for the values that are certain. The button is available once every decision is taken. The request of macOS gives the run, the study, and how many values are replaced and kept in clear. Secretum neutralises the document, checks the result, and exports it to the outputs folder.

- **The document is ready**: the Finder opens with the file selected; **Show in the Finder** opens it again, and so does **Done**. Go back to the window of Secretum to complete the study. Keep the run ID (`2026-12-30_R0001`) in the name of the file: Restore needs it. If Secretum says that places beside codes deserve a look, read the [run report](report-and-log.md) before you send the file.
- **The check stopped the export**: a term to neutralise is still in the file. Nothing was exported. Neutralise the document again and add what is missing.

## Complete the study

After a document, Secretum proposes to keep your decisions for the next ones. All of this is optional.

- **Always neutralise**: the values that you neutralised, for the denylist of the study. A surname alone and a word with a usual meaning ("Tours") are not ticked, because they would be replaced everywhere in the next documents. Nor is a short form that two people or sites could bear, such as "Dr Petitjean" when the study knows Jean and Anne Petitjean: tick it only if it is one person in all your documents.
- **Always keep in clear**: the values that you kept, for the allowlist. None is ticked: tick only terms that never name a person, a site or a company of the study.
- **Still empty in this study**: for example, no service provider is known yet. Leave **Not known yet**, or choose **Not applicable** if the study has none: the reminder then stops. To give the terms, click **Complete the study…**.

**Add with Touch ID** writes them. A review of the same study that still waits must then be started again, because the lists have changed: finish it first.

## Check a document (FR-90)

Drop a document on **Check a document**, on the home screen, and choose its study. Secretum says what kind of value it finds and in which part of the document; it changes nothing, and asks for no confirmation. **Neutralise this document** goes on with the same study. A file that Secretum exported is checked as the file of its run: the values you kept in clear do not fail the check.
