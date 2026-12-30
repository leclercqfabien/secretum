# Run report and log

## Run report (FR-42)

Each run writes `runs/<run ID>/report.md` in the study folder of the data root (mode 0600). It gives:

- the run ID and the date (UTC);
- the SHA-256 of the source file and of the mapping table;
- whether the check passed and so allows the export, and any override: who, when, and the SHA-256 of the justification kept in `override.txt` (the text itself is never in the report);
- whether the study defines its participant number pattern: if not, the report says so, because participant numbers were then not detected (FR-67);
- the versions of Python, Secretum, Presidio, spaCy, lxml and the spaCy models;
- the main language of the document, which chose the model, and whether French towns and hospitals were looked for (FR-82);
- the SHA-256 of each list used, and a warning for each term found both in a denylist and in an allowlist (the list and the line, never the term);
- the number of replacements per category and detection method;
- the review decisions: in this build there is no review file yet, so every detection counts as accepted;
- the check result, as printed by the command.

The report is written before the file is exported, so an exported file always has its report. If the export then fails (outputs folder full or not writable), the command says so, and the transformed file and the report stay in the run folder.

The report holds no original value: only codes, categories, method names, counts, hashes and versions. An empty section says "None.".

## Log (FR-43)

Every operation that reaches the data root (`neutralise`, `check`, `restore`, `purge`, overrides, and later list validation) adds one line to `logs/secretum.log` in the data root. The file has mode 0600 in a folder of mode 0700. Each line is a JSON object:

```json
{"message": "success", "operation": "neutralise", "result": "ok", "run_id": "2027-01-12_R0001", "time": "2027-01-12T09:14:03+00:00", "user": "fabien"}
```

- `time` is in UTC; `user` is the macOS account name, read from the system (not from the `USER` variable).
- `result` is the exit status name (`ok`, `findings`, `refused`, …), as in the command-line exit statuses.
- `message` is the fixed description of the result (`success`, `check found blocking elements`, `configuration or environment refused`, `unsupported file format`, `file restored, some codes to look at`, …). For a check override, it is followed by `check overridden; justification SHA-256 …`: the text you wrote stays in the run folder, in `override.txt`, and is deleted by `purge` (FR-46). The log names no file and no study, and holds no original value.
- Commands that are not available yet are logged too (`not_implemented`). A refusal that happens before the data root is checked (FileVault off, data root refused, invalid configuration) is shown on the terminal only: the log lives in that data root.
- If `secretum.log` is a link, or not a regular file of yours, the command is refused; if its permissions are broader than 0600, they are set back to 0600.

If the log cannot be written, the command fails: a command that had failed keeps its exit status (for example 1 for findings), and a command that succeeded ends with an internal error (status 6), with a message saying that its work was done. An operation must not go unrecorded. Check the free space and the permissions of `logs/`.
