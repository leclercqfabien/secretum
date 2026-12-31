# Command line

```
secretum [--help] [--version] <command> [options]
```

Every launch, `--help` included, prints the notice of use on the standard error (FR-63). `secretum --help` and `secretum <command> --help` describe every command and option (FR-65).

In a terminal, each message is a block: a title between two lines of dashes, then text wrapped at the width of the window; the result of the command is always shown last (FR-76). When the output goes to a script, an agent skill or a file, the text stays plain: warnings and checks on the standard output, one line per error on the standard error, and nothing for a success without `--json`.

## Commands

| Command | Purpose | Human-only |
| --- | --- | --- |
| `secretum propose --study STUDY FILE…` | Ask the local model (Ollama, loopback only) for denylist and allowlist proposals | No |
| `secretum propose --validate PROPOSAL_FILE` | Accept or reject each proposed term, then update the lists | Yes |
| `secretum neutralise --study STUDY FILE` | Detect, create the run and its review file; stop before replacement | No |
| `secretum neutralise --run RUN_ID` (or `--review-file runs/RUN_ID/review.xlsx`) | Apply the review decisions, replace, check, export | Yes |
| `secretum check --study STUDY FILE` or `--run RUN_ID` | Check a file before sending (use case U4), or check a run | No |
| `secretum check --override RUN_ID` | Override a failed check, with a justification typed when asked | Yes |
| `secretum restore --run RUN_ID FILE` | Restore the original values into a returned text | Yes |
| `secretum purge --run RUN_ID` | Delete a run's mapping table, date keys, review file, copies of the review and override justification | Yes |
| `secretum new-study [--study STUDY]` | [Create a study](new-study.md): folder, first denylist, settings | Yes |
| `secretum window ACTION` | Used by the window of `Secretum.app` only; refuses to answer in a terminal | `create`, `complete`, `apply` and `discard` |

Human-only operations require, in this order (SR-06, SR-07). The terminal check stops scripts and agent skills; the macOS authentication is the one an agent cannot pass, so never approve a Touch ID request you did not start.

1. an interactive terminal, or with `--dialog` a macOS dialog that you confirm with **Continue** (Finder Quick Actions, decision of 17/12/2026): a script, an agent skill or a pipe on the standard input is refused without `--dialog`;
2. a summary shown by Secretum: the operation, the run ID and what it will do (for an override, your justification); read it before you confirm;
3. macOS authentication, by Touch ID or the session password, in the macOS dialog.

If any of the three fails, nothing is read or changed and the command exits with status 7.

In this build:

- `secretum neutralise --study STUDY FILE` is the first step. It detects the values to replace, creates the run, keeps a copy of the source in the run folder, writes the [review file](review-file.md) `review.xlsx` there, and stops: nothing is replaced, nothing is exported. The message gives the run ID. Agents may run this step.
- `secretum neutralise --run RUN_ID` is the second step, human-only. It reads your decisions, replaces the accepted values and the terms you added, writes the mapping table, runs the independent check, writes the report, and exports to the outputs folder only if the check passes (FR-47). Accepted values keep the code shown in the review file and are replaced at every occurrence outside the allowlist (values of fewer than 4 letters or digits only where detected); added terms get the next free numbers. It refuses to run if the lists, the participant pattern, the model or Secretum changed since the review file was written (start a new run), if the copy of the source was changed, or if the decisions were already applied. If it stops on an error before the check is recorded, run it again. If the check passed but the export failed (for example a file of the same name in the outputs folder), fix the cause and run it again: it exports the file that was checked. If the check fails, nothing is exported: the transformed file stays in the run folder, and the run report says what was found by category and part, never the values. The command exits with status 1. Every run writes its report, see [run report and log](report-and-log.md).
- `secretum check --override RUN_ID` is human-only (FR-46). It exports the transformed file of a run whose check failed. Secretum asks for the justification at the terminal: type it there, on one line. Never give it on the command line: it would stay in your shell history, so `--justification` is refused. The justification (10 to 500 characters) is shown with the summary before Touch ID. It is free text and may name values: it is kept only in the run folder, in `override.txt`, readable by you alone and deleted by `purge`. The run report and the log record your account name, the time and the SHA-256 of `override.txt`, never the text itself. The file exported is the file that was checked: if it was changed since, or if the run report is missing or damaged, the override is refused. If the export fails, nothing is recorded and you can try again. A run is overridden once at most. If Secretum stops between the export and the update of the report, the run folder holds the truth: `state.json` says the file was exported and `override.txt` holds the justification, while `report.md` may still say "Override: none".
- `secretum check --study STUDY FILE` checks any supported file with the study's lists (FR-45): denylist terms in the text, the raw XML of every part and the file name; new detections (in a file name, not in the run ID that Secretum added at its end); codes left in the file; and elements to review before sending (comments, tracked changes, hidden text, hidden sheets, rows or columns, author and company properties; numbers that may be RPPS numbers but have no "RPPS" nearby, which are never replaced and do not fail the check). It exits with status 1 if a denylist term or a detection is found. A detection that touches a code (for example a first name left next to `{INVESTIGATOR_01}`) counts as a detection, unless only a courtesy title or punctuation stands next to the code. A title found on its own just before a code ("Pr {INVESTIGATOR_03}", "Prof. {INVESTIGATOR_03}") does not count either, unless a line break separates them; a name next to a code ("Jean {INVESTIGATOR_03}") still does. If the outputs folder is on a file system without hard links, the file is still written once and never replaces another file.
- `secretum purge --run RUN_ID` is human-only (FR-24). It deletes the files of the run that hold original values: the mapping table, the date keys, the review file, the override justification, the copy of the source and any transformed file left in the run folder. It keeps `run.json`, `report.md` and `state.json`, which hold no value, so the run stays on record and its number is never reused. After a purge, the run can no longer be restored, reviewed or overridden; the file already exported to the outputs folder holds codes only and stays. Purge deletes the files on the Mac; this is not a secure erasure (with FileVault, the freed blocks stay encrypted on the disk), and copies may remain in backups (Time Machine) until the backups are deleted: keep backups encrypted (SR-10).
- `secretum new-study` is human-only (FR-79). It asks for the name of the study, the format of its participant numbers and the first terms of its denylist, then creates its folder. See [Create a study](new-study.md).
- `secretum restore --run RUN_ID FILE` is human-only (FR-23). It restores the original values of the run into a returned text, Markdown, CSV, Word or Excel file, writes the restored file to the `restored` folder of the confidential folder and a restore report to the run folder, and exits with status 1 if codes were altered, unknown or missing. See [Restore](restore.md).
- `secretum check --run RUN_ID` checks the file of a run again, without changing anything and without Touch ID (agents may run it): the exported file in the outputs folder, or the transformed file left in the run folder after a failed check. The study's denylist terms and the values of the run's mapping table left in the readable text fail the check (status 1), by the same rule as before the export: an occurrence wholly inside an allowlisted term does not count, the terms you added in the review are searched for like denylist terms, and a value replaced only where it was detected (fewer than 4 letters or digits, or found after the review) is only counted for you to look at; new detections are listed for information only, because you reviewed the values of the run. It is refused for a run whose decisions were not applied, or that was purged (use `check --study` then). A passing `check --run` covers the denylist and the run's values only: look at the detections it lists (also in the `--json` summary) before sending the file. A value that is also a common word (a surname that is an ordinary word, for example) fails the check wherever it remains in the file, except wholly inside an allowlisted term; the finding names the part of the file, never the value, so open that part and decide whether the occurrence is the person or the ordinary word.
- `propose` is planned for v1.1; it exits with status 5 until then.

With Presidio, the new detection of the check may find words that the model takes for names or places. Reject them in the review file before the second step: a value rejected there does not fail the check. If the check still fails on a word that is not data, override it with a justification.

Before any command processes data, Secretum checks its environment; see [Folders and security checks](configuration.md).

## Exit status

Every command returns one of these statuses (FR-48). A value is never reused for another meaning.

| Status | Name | Meaning |
| --- | --- | --- |
| 0 | `OK` | The command succeeded. |
| 1 | `FINDINGS` | A check found denylist terms, detections or other blocking elements. |
| 2 | `USAGE` | The command line is invalid. The message does not repeat the arguments, which may hold a file name with an original value. |
| 3 | `REFUSED` | The configuration or the environment is refused: FileVault off, folders not separated, data root inside iCloud Drive, data root permissions too broad, invalid configuration file. |
| 4 | `NETWORK_BLOCKED` | A network connection to a non-loopback address was attempted and blocked (SR-08). |
| 5 | `NOT_IMPLEMENTED` | The command is recognised but not available in this build. |
| 6 | `INTERNAL_ERROR` | Unexpected error. The export is blocked; only the type of the error is shown, never its text. |
| 7 | `NOT_CONFIRMED` | A human-only operation was not confirmed: no interactive terminal, run ID not typed, or macOS authentication failed or cancelled (SR-06, SR-07). Nothing was read or changed. |
| 130 | `INTERRUPTED` | Interrupted by the user (Ctrl-C). |

## JSON summary

With `--dialog`, as the [Finder Quick Actions](quick-actions.md) run it, a human-only operation is shown in a macOS dialog instead of the terminal, the override justification is typed in a dialog, `neutralise` and `check` let you choose the study in a list when `--study` is not given, `restore` takes the run ID from the returned file's name when `--run` is not given, and the result is shown in a notification (or an alert when the command did not succeed). Never confirm a dialog or a Touch ID request that you did not start.

With `--json`, a command prints one line of JSON on the standard output, for the agent skills. The notice and the error messages stay on the standard error.

```json
{"secretum_version": "0.1.0b2", "command": "check", "exit_status": 3, "status": "refused",
 "description": "configuration or environment refused",
 "message": "FileVault is not enabled, or its state cannot be confirmed; Secretum refuses to run without disk encryption (SR-02)"}
```

| Key | Content |
| --- | --- |
| `secretum_version` | Version of Secretum |
| `command` | Command name |
| `exit_status` | Exit status, as in the table above |
| `status` | Name of the exit status, in lower case |
| `description` | Short description of the exit status |
| `message` | Fixed text written by Secretum |

Neither the summary nor any message contains an original value, a file name or a path: they name the setting or the step instead (FR-48, SR-04).
