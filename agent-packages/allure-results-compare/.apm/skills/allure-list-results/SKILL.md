---
name: allure-list-results
description: Use only when the user types /allure-list-results. Lists the runs of the results tree of Allure, with their testcase counts and pass rate.
disable-model-invocation: true
argument-hint: "[date=<text>] [dir=<path>] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /allure-list-results

A command frontend for [allure-results-list](../allure-results-list/SKILL.md). It reads the
user's arguments literally and runs the script that skill describes; the output and the
errors stay there. For an ordinary request in plain language ("which runs are there"),
follow allure-results-list directly instead.

## Arguments

```text
/allure-list-results [date=<text>] [dir=<path>]
```

| Argument      | Meaning                                                              |
| ------------  | -------------------------------------------------------------------- |
| none          | List every run.                                                      |
| `date=<text>` | Keep the runs whose ID contains this text, such as `date=2026-12`.   |
| `dir=<path>`  | The results tree. Default: `RESULTS_DIR` of the config.              |

Put a value with spaces in double quotes.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map `date=` and `dir=` to `--date` and `--dir`.
- When an argument can't be parsed unambiguously, or one is unknown, run nothing. Reply
  with the corrected command and let the user send it or change it.
- Run the script, and show its output as allure-results-list describes. Report the errors
  as it describes.
