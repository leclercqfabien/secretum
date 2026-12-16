# Run report and log

## Run report (FR-42)

Each run writes `runs/<run ID>/report.md` in the study folder of the data root (mode 0600). It gives:

- the run ID and the date (UTC);
- the SHA-256 of the source file and of the mapping table;
- whether the check passed, whether the file was exported, and any override (none in this build);
- the versions of Python, Secretum, Presidio, spaCy, lxml and the spaCy model;
- the SHA-256 of each list used;
- the number of replacements per category and detection method;
- the review decisions: in this build there is no review file yet, so every detection counts as accepted;
- the check result, as printed by the command.

The report holds no original value: only codes, categories, method names, counts, hashes and versions. An empty section says "None.".

## Log (FR-43)

Every operation that reaches the data root (`neutralise`, `check`, and later `restore`, `purge`, list validation and overrides) adds one line to `logs/secretum.log` in the data root. The file has mode 0600 in a folder of mode 0700. Each line is a JSON object:

```json
{"message": "run 2027-01-12_R0001: check passed; file exported to the outputs folder", "operation": "neutralise", "result": "ok", "run_id": "2027-01-12_R0001", "time": "2027-01-12T09:14:03+00:00", "user": "fabien"}
```

- `time` is in UTC; `user` is the macOS user name.
- `result` is the exit status name (`ok`, `findings`, `refused`, …), as in the command-line exit statuses.
- The log names no file and no study, and holds no original value: only Secretum's own fixed messages.

If the log cannot be written, the command ends with an internal error (status 6), even if its work was done: an operation must not go unrecorded. Check the free space and the permissions of `logs/`.
