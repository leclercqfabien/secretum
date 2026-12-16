# Command line

```
secretum [--help] [--version] <command> [options]
```

Every launch, `--help` included, prints the notice of use on the standard error (FR-63). `secretum --help` and `secretum <command> --help` describe every command and option (FR-65).

## Commands

| Command | Purpose | Human-only |
| --- | --- | --- |
| `secretum propose --study STUDY FILE…` | Ask the local model (Ollama, loopback only) for denylist and allowlist proposals | No |
| `secretum propose --validate PROPOSAL_FILE` | Accept or reject each proposed term, then update the lists | Yes |
| `secretum neutralise --study STUDY FILE` | Detect, create the run and its review file; stop before replacement | No |
| `secretum neutralise --run RUN_ID` | Apply the review decisions, replace, check, export | Yes |
| `secretum check FILE` or `--run RUN_ID` | Check a file before sending (use case U4), or check a run | No |
| `secretum check --override RUN_ID --justification TEXT` | Override a failed check | Yes |
| `secretum restore --run RUN_ID FILE` | Restore the original values into a returned text | Yes |
| `secretum purge --run RUN_ID` | Delete a run's mapping table, date keys and review file | Yes |

Human-only operations require an interactive terminal and macOS authentication (Touch ID or the session password), and are never available to an agent (SR-06, SR-07). In this pre-alpha build, every command exits with status 5 after the environment checks.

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
| 130 | `INTERRUPTED` | Interrupted by the user (Ctrl-C). |

## JSON summary

With `--json`, a command prints one line of JSON on the standard output, for the agent skills. The notice and the error messages stay on the standard error.

```json
{"secretum_version": "0.0.1", "command": "check", "exit_status": 3, "status": "refused",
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
