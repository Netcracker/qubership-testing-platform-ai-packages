---
name: allure-compare-results
description: Use only when the user types /allure-compare-results. Compares the results of two runs of Allure, by default the two newest ones, and reports the differences.
disable-model-invocation: true
argument-hint: "[run=<id>] [vs=<id>] [dir=<path>] [output=<path>] [threshold=<number>] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /allure-compare-results

A command frontend for [allure-results-compare](../allure-results-compare/SKILL.md). It
reads the user's arguments literally and runs the script that skill describes; the report,
the triage, and the errors stay there. For an ordinary request in plain language ("compare
the last two runs"), follow allure-results-compare directly instead.

## Arguments

```text
/allure-compare-results [run=<id>] [vs=<id>] [dir=<path>] [output=<path>] [threshold=<number>]
```

| Argument            | Meaning                                                                        |
| ------------------- | ------------------------------------------------------------------------------ |
| none                | Compare the two newest runs.                                                    |
| `run=<id>`          | Compare this run with the one before it.                                        |
| `vs=<id>`           | The other run; needs `run=`. Of the two, the earlier one becomes run A.          |
| `dir=<path>`        | The results tree. Default: `RESULTS_DIR` of the config.                         |
| `output=<path>`     | The output folder. Default: `OUTPUT_DIR` of the config.                          |
| `threshold=<number>`| The Jaccard threshold. Default: `THRESHOLD` of the config, else 0.7.             |

Put a value with spaces in double quotes.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map `run=`, `vs=`, `dir=`, `output=`, and `threshold=` to `--run`, `--vs`, `--dir`,
  `--output`, and `--threshold`.
- When an argument can't be parsed unambiguously, or one is unknown, run nothing. Reply
  with the corrected command and let the user send it or change it.
- Run the script, and show its output as allure-results-compare describes, including the
  triage of the failures. Report the errors as it describes.
