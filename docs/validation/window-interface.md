# Interface of the window: `secretum window ACTION`

Specification of the exchanges between `Secretum.app` and the `secretum` command (SRS, section 6.5). The window holds no rule of its own: every rule of FR-14, FR-75, FR-84 to FR-88 and FR-90 can be tested through this interface, without the window and without reading the code. The examples use fictitious values.

## One request, one answer

`secretum window ACTION` reads one JSON object (4 MiB at most) on its standard input, writes one JSON object on its standard output, and ends. An empty input counts as `{}`. A key left out counts as an empty text, unless the action says otherwise; an unknown key is ignored.

The answers hold original values. The command therefore refuses to answer when its standard output is a terminal (SR-04), and it is not open to an agent (SR-07). Its messages never hold an original value.

```json
{"secretum_version": "…", "command": "window", "exit_status": 0, "status": "ok",
 "description": "success", "message": "done", "cancelled": false, "data": {}}
```

`data` holds the answer of the action. It is absent when the request is refused; `message` then says why, in one sentence, in French on a Mac in French (first non-empty variable among `LC_ALL`, `LC_MESSAGES` and `LANG` starting with `fr`).

| Exit status | Meaning | `data` |
| --- | --- | --- |
| 0 | Done | yes |
| 1 | Done, with something to look at: `apply` that did not export (check failed), `check` that found something, `restore` with anomalies | yes |
| 2 | Request without the expected form: invalid JSON, wrong type, unknown category, standard output that is a terminal. An unknown ACTION also ends with 2, but writes nothing on the standard output | no |
| 3 | Refused: study, document, list, review or environment | no |
| 4 | Network connection blocked | no |
| 6 | Unexpected error; no detail | no |
| 7 | macOS authentication cancelled, failed or impossible; `cancelled` is true when the person cancelled. Nothing is changed, except that `apply` has already kept the decisions in the review file | no |

**Human-only actions** (SR-06, SR-07): `create`, `complete`, `apply`, `discard` and `restore`. Each one asks for a macOS authentication, whose text names the operation, the study and the run. Everything that can be refused beforehand is refused before the authentication. The other actions ask for none.

**Families.** `SPONSOR`, `CRO`, `VENDOR`, `PRODUCT`, `STUDY`, `SITE`, `INVESTIGATOR`, `PERSON`, `LOCATION`, `TERM`.

**Positions** in a text are counted in UTF-16 units, from 0.

## Studies

### `studies` (FR-85)

Request: `{}`. Answer:

| Key | Content |
| --- | --- |
| `studies` | List of `{"name", "readable", "families", "not_applicable"}`. `families`: number of denylist terms by category. `readable` is false when the study cannot be used; the others are still listed (FR-80) |
| `set_aside` | Number of folders that are not studies |
| `reviews` | Reviews that wait: `{"run", "study", "document", "undecided", "to_export", "outdated", "copy"}`. `undecided`: values that still need a decision. `to_export`: decisions applied and check passed, export not done. `outdated`: the lists, the settings of the study or Secretum changed, so that `review` would refuse it; `copy` is then the path of the copy of its document, to give to `neutralise` as `file` (otherwise empty). A change of the language model alone is only seen by `review` |
| `notice` | Notice of use |

### `study` (FR-86)

Request: `{"name"}`. Answer: `{"name", "version", "participant_pattern", "sites_in_france", "terms"}`, where each term is `{"category", "code", "forms"}`; the first of `forms` is the term, the others its spellings. `version` identifies the state of the study; `complete` asks for it.

### `propose` (FR-84)

Reads documents and proposes terms; writes nothing.

| Request | Content |
| --- | --- |
| `files` | Paths of the documents, 20 at most; required, may be an empty list |
| `study` | Existing study to complete, or empty for a new one. Its terms are not proposed again |
| `new_name` | Name of the study to create, checked first (optional) |
| `sites_in_france` | true, false or null (null: setting of the study, or true for a new one) (FR-82) |

Answer: `families`, `languages` (one per document, `fr` or `en`), `participant_pattern` and `participant_example` (empty when none is proposed), and `terms`:

| Key of a term | Content |
| --- | --- |
| `category` | Family |
| `term`, `variants`, `forms` | The term, its other spellings, and both together |
| `occurrences` | Number of places |
| `before`, `shown`, `after` | Context of the first place |
| `ticked` | false when only the language model or a weak sign proposes the term |
| `known` | Term of the study that these spellings complete, or empty |

### `create` (FR-85), human-only

Request: `{"name", "participant_pattern", "sites_in_france", "terms"}`. Each term is `{"category", "forms", "known"}`, with `known` empty. Answer: `{"name", "terms"}`, `terms` being the number written; a term of the common denylist is not written again.

Refused: invalid or existing name, invalid pattern, term without letters or digits, starting with `#`, or holding `;`, `|` or a line break.

### `complete` (FR-86, FR-88), human-only

Request: the keys of `create`, and:

| Key | Content |
| --- | --- |
| `version` | Value given by `study`, or by `apply` after a review; refused if the study has changed since |
| `terms` | With `known` empty, a new term; with `known`, new spellings of this term of the study |
| `allowed` | Terms to add to the allowlist of the study (FR-75) |
| `not_applicable` | Families that the study does not have |

Answer: `{"name", "terms"}`, `terms` being the number of new terms written. A term cannot be both in `terms` and in `allowed`.

## Review of a document

### `neutralise` (FR-87)

First step: creates the run and its `review.xlsx`; replaces nothing. Request: `{"file", "study"}`. Answer: the review, as below, with `in_icloud` (the document is in a synchronised folder), `no_pattern` (the study has no participant number format) and `list_warnings` (number).

### `review` (FR-87)

Request: `{"run"}`. Answer: the review as it was left.

| Key | Content |
| --- | --- |
| `run`, `study`, `document` | Run ID, study, name of the document |
| `text` | The text of the whole document |
| `sections` | `{"start", "part"}`: where the body, headers, footers, comments and properties start |
| `marks` | `{"start", "length", "code"}`: each value proposed, where it stands |
| `inside` | Same form: values that stand only inside a longer one |
| `items` | One per code, in the order in which they appear in the document. `id` is the ID column of `review.xlsx`, whose rows are sorted by category |
| `additions` | `{"term", "category", "places"}`: terms added by the person; `places` is a list of `[start, length]` |

| Key of an item | Content |
| --- | --- |
| `id` | Row number, used by `decide` and `apply` |
| `category`, `code`, `value`, `occurrences` | As in `review.xlsx` |
| `locked` | true for a denylist term, which cannot be kept in clear text |
| `to_decide` | true when the value needs a decision (FR-40) |
| `decision` | `accept`, `reject` or empty |
| `moved` | true when the person gave the value another family: it is rejected here and stands in `additions` |

### `locate` (FR-87)

Where a term chosen by the person stands. Request: `{"term", "text"}`, `text` being the text of the review. Answer: `{"term", "places"}`. Refused when the term is not made of whole words of the text, is longer than 200 characters or holds a brace.

### `decide` (FR-87)

Keeps the decisions in `review.xlsx`; applies nothing. Answer: `{"undecided"}`, the number of values that still need a decision.

| Request | Content |
| --- | --- |
| `run` | Run ID |
| `decisions` | Object: row number, as a text, to `accept`, `reject` or an empty text. A row that is not named keeps its decision |
| `additions` | List of `{"term", "category"}`. It replaces the additions kept before. An empty list removes them all |

To change the family of a value, reject its row and add the value in the other family.

### `apply` (FR-40, FR-41, FR-87, FR-88), human-only

Request: that of `decide`. Keeps the decisions, then replaces, checks and exports. Refused before the authentication when a value has no decision, when a list, a setting or the copy of the document changed, or when the decisions were already applied. For a review whose `to_export` is true, only the export is done again.

| Answer | Content |
| --- | --- |
| `run`, `study` | |
| `exported` | false when the check failed: exit status 1 |
| `shown` | Path of the exported file, or of the run report |
| `findings` | What stopped the export: `{"category", "part"}`, never a value |
| `near_codes` | Number of detections beside codes, for information |
| `list_warnings` | Number |
| `version` | Version of the study, for `complete` |
| `terms` | Terms proposed for the denylist, in the form of `propose` (FR-14) |
| `kept` | Values proposed for the allowlist: `{"category", "term"}` (FR-75); never ticked by the window |
| `empty` | Families still empty among `SPONSOR`, `CRO`, `VENDOR`, `PRODUCT`, `SITE`, `INVESTIGATOR` |

Nothing enters a list by `apply`: only `complete` writes.

### `discard` (FR-87), human-only

Request: `{"run"}`. Deletes a review that is not applied, with its copies. Answer: `{"run"}`. Refused once the decisions are applied.

## Documents to restore or to check (FR-90)

### `document`

Request: `{"file"}`. Answer:

| Key | Content |
| --- | --- |
| `run` | Run ID read in the name of the file, if this run can be restored; otherwise empty |
| `runs` | Runs that can be restored: `{"run", "study"}` |
| `checked_as_run` | true when `check` will use the run of this file, and so needs no study |

### `restore`, human-only

Request: `{"file", "run"}`. Answer:

| Key | Content |
| --- | --- |
| `run`, `study` | |
| `shown`, `report` | Paths of the restored file and of the restore report |
| `restored` | Number of codes replaced by their value |
| `anomalies` | `{"kind", "code", "found"}`, `kind` being `altered`, `unknown` or `missing`. `code`: code expected, or empty. `found`: what is written in the document, or empty. Exit status 1 when there is one |
| `absent_properties` | Number of codes that were only in the document properties, for information |

### `check`

Request: `{"file", "study"}`; `study` is not used when `checked_as_run` is true. Writes nothing. Answer:

| Key | Content |
| --- | --- |
| `run`, `study` | `run` is empty when the lists of a study are used |
| `passed` | false when something must be neutralised: exit status 1 |
| `findings` | `{"category", "part"}`: what makes the check fail |
| `to_look_at` | Same form: for information, does not make the check fail |
| `features` | `{"name", "count"}`: comments, tracked changes, hidden parts, properties |
| `codes` | Number of Secretum codes in the document |
| `list_warnings` | Number |
