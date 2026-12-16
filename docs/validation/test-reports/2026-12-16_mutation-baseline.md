# Test report 2026-12-16: mutation testing baseline

| Item | Value |
| --- | --- |
| Date of execution | 16 December 2026 |
| Executed by | Claude (AI development tool), quality harness thread |
| Protocol | Mutation testing, VMP section 7.2 (first measurement, not a qualification run) |
| Secretum version and commit | 0.0.1, batch 1 task 6 (`147b644`) plus the tests of this change |
| Reason | First measurement, to set the mutation threshold of the VMP |
| Environment | Linux container, Python 3.13, `uv sync --locked` |
| Tool | mutmut 3.10.0, `uv run mutmut run --max-children 4`; configuration in `pyproject.toml` |

## Results

A mutant is a copy of the code with one small change (an operator, a constant, a condition). A mutant is **killed** when at least one test fails, and **survives** otherwise. A surviving mutant shows a change of behaviour that no test notices, or a change that does not alter behaviour (equivalent mutant), such as a change to the wording of an error message.

| Module | Risks | Mutants | Killed | Score |
| --- | --- | --- | --- | --- |
| `replace/codes.py` | R-09 | 34 | 34 | 100 % |
| `detect/matching.py` | R-01 | 79 | 76 | 96 % |
| `detect/normalise.py` | R-01 | 61 | 56 | 92 % |
| `detect/pipeline.py` | R-01 to R-03 | 70 | 63 | 90 % |
| `detect/lists.py` | R-17 | 252 | 204 | 81 % |
| `restore.py` | R-09 to R-11 | 326 | 260 | 80 % |
| `detect/patterns.py` | R-02 | 558 | 441 | 79 % |
| `replace/mapping.py` | R-09, R-11 | 205 | 159 | 78 % |
| `replace/engine.py` | R-09 | 48 | 33 | 69 % |
| `detect/presidio.py` | R-03, R-13 | 117 | 61 | 52 % |
| **Total** | | **1,750** | **1,387** | **79 %** |

`netguard.py` (R-13) is not mutated: the mutation tool cannot run inside the audit hook it would change. It is covered instead at 100 % of its branches by direct tests of the hook (`tests/unit/test_netguard.py`).

## Analysis

- The score is below the proposed threshold of 90 % (VMP section 7.2). This is a first measurement during development, not a qualification result: no deviation is opened.
- A sample of the survivors in `replace/engine.py` shows mutations of error messages (equivalent for behaviour, but the messages are part of SR-04 and SR-11) and of the checks that refuse overlapping detections or detections outside the text, which no test exercises yet.
- `detect/presidio.py` has the lowest score: its tests do not yet check the configuration of the recogniser and the disabled download of the public suffix list (SR-08) in detail.
- Action: each batch 1 task raises the score of the modules it touches; the survivors of each high-priority module are analysed in the test report of the release. The list of survivors is given by `uv run mutmut results`.

## Property-based tests

Run with the `explore` profile (2,000 examples each) on the same commit: 5 passed. One anomaly found and recorded as issue #8 (`normalise_term` not idempotent for characters that fold to a space); the test is marked `xfail(strict=True)` until the fix.

## Conclusion

Baseline recorded. No decision required.
