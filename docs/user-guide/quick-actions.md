# Finder Quick Actions

The installer adds four Quick Actions to the Finder (SRS section 6.2). Right click on a file, then **Quick Actions** (or **Services**), then the Secretum action. They run the `secretum` command for you; nothing is typed in a terminal.

| Quick Action | On | What it does |
| --- | --- | --- |
| Secretum – Neutralise | a source document, in any folder except the outputs folder | Opens the document in the window of `Secretum.app`, where you choose its study and [review it](neutralise.md). Without the application: first step of `neutralise`, you choose the study in a list, whose last item, **New study…**, [creates a study](new-study.md); Secretum creates the run and its review file `review.xlsx`, and replaces nothing yet. |
| Secretum – Apply review | the file `review.xlsx` of a run folder, once you have filled it in and saved it under that name; not needed if you review in the window | Second step of `neutralise`: applies your decisions, checks the result and exports it. Human-only. When the check passes, a Finder window opens on the outputs folder with the exported file selected. On any other file (a copy, an export such as `review2.xlsx`, a Numbers document, the source document) it stops with a message before asking anything. |
| Secretum – Check | any file before you send it | `check` with the study's lists; you choose the study in a list. On a file that Secretum exported, in the outputs folder and named with the run ID of an existing run, it checks that file as the file of its run (`check --run`): the values you rejected in the review do not fail it, and new detections are listed for you to look at. |
| Secretum – Restore | a file returned from outside, whose name still holds the run ID (`….2026-12-17_R0003.docx`; if the name holds several, the last one is used) | `restore` with that run's mapping table. Human-only. A Finder window opens with the restored file selected, in `restored/` of the confidential folder. |

## Human-only operations

Applying the review, restoring and creating a study are human-only (SRS SR-06, SR-07). From a Quick Action:

1. A macOS dialog shows what is about to be done: the operation, the run ID and its effects. Read it, then choose **Continue**, or **Cancel** to stop.
2. macOS asks for Touch ID or your session password. Secretum never sees the password.

Cancelling either step stops the operation before anything is read or changed. A dialog left open for 5 minutes counts as a cancel. After a cancel, no message is shown: nothing more is done.

To override a failed check, run `secretum check --override RUN_ID --dialog` (or in a terminal without `--dialog`): the justification is typed in a dialog, then the same confirmation follows.

## Results

As soon as an action has written a file, a Finder window opens with that file selected, and the message says what to do next in one sentence: `review.xlsx` after Neutralise, the exported file after Apply review (the run report `report.md` if the check failed), the restored file after Restore, also when some codes need a look. Check writes no file.

After **Neutralise** without the application, a short notification gives the run ID and the number of values to review, and a Finder window opens on the run folder with `review.xlsx` selected. When a command succeeds, a macOS notification gives the result. When it fails, is refused or finds something (for example a failed check), one alert gives the reason in short sentences. If you see an error window of macOS about a shell script instead, Secretum could not start or show its result: install it again. Neither ever shows a value of your documents (SR-04); the details are in the run report (`report.md` in the run folder).

## If a Quick Action is missing

Run the installer again (`scripts/install.sh`): it writes the Quick Actions to `~/Library/Services`. If they still do not appear, open System Settings > Keyboard > Keyboard Shortcuts > Services and tick them under **Files and Folders**. `scripts/install.sh --uninstall` removes them with the program.
