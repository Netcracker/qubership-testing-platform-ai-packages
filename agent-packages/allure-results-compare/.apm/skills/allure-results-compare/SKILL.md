---
name: allure-results-compare
description: Use when the user asks to compare the results of two runs of Allure tests, or a run with the one before it, and to see what changed, for example "compare the last two runs", "what changed since the previous run", "compare the results of 2026-12-14 and 2026-12-15". Compares the testcase sets, the statuses, the counts, and the steps, and reports the differences.
user-invocable: false
---

# Compare the results of two runs

Every run leaves its Allure results in `YYYY-MM-DD/HH-MM-SS/allure-results` of the results
tree. A script builds a snapshot of each of the two runs, compares the snapshots, writes the
comparison into the output folder, and prints the report. The agent builds no request, parses
no Allure file, and reads no Allure report.

## Run

```bash
python <skill folder>/scripts/compare_results.py [--run ID] [--vs ID] [--dir PATH] [--output PATH] [--threshold NUMBER]
```

Run the script from the folder in which the package is installed, so that it finds
`.allure-results-compare/config.json`. If `python` isn't found, try `python3` or `py -3`.
Quote each value for the shell.

The script prints the report in Markdown. Show it to the user exactly as it is, the whole
report included: don't shorten, reformat, or summarize it unless the user asks. You may add
your triage after it, as [Triage the failures](#triage-the-failures) describes. An error
comes as one JSON object on stderr with exit status 1; report its `message` and the remedy
it names.

## Map the request to options

| User says                                         | Option                          |
| -----------------------------------------------   | ------------------------------- |
| "compare the last two runs", no run named         | none                            |
| "compare the run of 2026-12-14 with the previous" | `--run 2026-12-14`              |
| "compare A with B", two runs named                | `--run A --vs B`                |
| a results folder in the request                   | `--dir PATH`                    |
| an output folder in the request                   | `--output PATH`                 |
| a threshold in the request                        | `--threshold NUMBER`            |

A run is named by its id `YYYY-MM-DD/HH-MM-SS`; a part of an id finds the run when it is
unique. Pass the id as the user wrote it. Of two named runs, the script makes the earlier
one run A and the later one run B, whatever the order of the arguments.

## How the comparison works

The script first measures the similarity of the two testcase sets with the Jaccard index,
the shared part of their union, and compares it with THRESHOLD of the config, `--threshold`,
or 0.7. When the similarity is below the threshold, the report says `UNRELATED`: the
testcase sets differ too much, the runs are not comparable, and the script exits with
status 2. Tell the user that the comparison is not meaningful, name the similarity and the
threshold, and offer to check which runs were meant, with allure-results-list. Don't triage
an unrelated comparison.

Otherwise the report says `COMPARABLE` and holds the deltas of the counts, the testcases
added and removed, the testcases that changed their status with their first failed step and
its message, and the step-level differences of the common testcases. The step-level
differences are informational: the step names are normalized, so a value that differs from
run to run, and a branch that the state of the environment takes, show up as differences
without the test having changed. Don't report them as problems unless the user asks.

## When OUTPUT_DIR is not set

The script fails with `output_dir_missing`. Ask the user for the folder that receives the
snapshots and the reports, and set it with allure-config-manage (`OUTPUT_DIR`), then run the
comparison again. Don't pick a folder yourself.

## Triage the failures

For a comparable pair with status changes, add your reading of the failures after the
report. Take every fact from the report or from `diff.json` of the comparison folder, and
mark what you report beyond them as your reading. Don't invent causes that the report does
not support, and quote each failure message as it is printed.

- A testcase that failed at the same step with the same message in both runs has a
  persistent problem; say so.
- A testcase that failed in B at an earlier step than it reached in A stopped earlier. A
  message with an HTTP status, a timeout, or a connection error points at the environment
  or the infrastructure rather than the test.
- A testcase that failed in B and passed in A, whose message is an assertion mismatch, is a
  candidate for a regression or a change of the test data.
- Testcases that share a failed step, a message, or a cause go into one group, and the
  groups come in the order of their weight: the first group holds the most testcases.
- A testcase that passed in both runs but shows a large step-level difference in the report
  may be flaky or environment-dependent; say that only when the user asks about it.
