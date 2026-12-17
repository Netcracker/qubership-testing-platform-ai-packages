---
name: allure-config
description: Use only when the user types /allure-config. Shows the config of allure-results-compare, or changes its values, and creates it when there is none.
disable-model-invocation: true
argument-hint: "[KEY=value ...] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /allure-config

A command frontend for [allure-config-manage](../allure-config-manage/SKILL.md). It reads
the user's arguments literally and runs the script that skill describes; the output and the
errors stay there. For an ordinary request in plain language ("show the config"), follow
allure-config-manage directly instead.

## Arguments

```text
/allure-config [KEY=value ...]
```

| Argument    | Meaning                                                                                                       |
| ----------- | ------------------------------------------------------------------------------                                |
| none        | Show the config.                                                                                              |
| `KEY=value` | Set `RESULTS_DIR`, `OUTPUT_DIR`, `THRESHOLD`, `S3_URL`, `S3_ENDPOINT`, `S3_REGION`, `SOURCE`, or `PAGE_SIZE`. |
| `KEY=`      | Remove an optional setting, such as `OUTPUT_DIR`, or return `THRESHOLD` to 0.7.                               |

Put a value with spaces in double quotes.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map each `KEY=value` to `--set KEY=value`, with the key as typed. Without arguments, run
  the script without options.
- When an argument is not `KEY=value`, or the key is unknown, run nothing. Reply with the
  corrected command and let the user send it or change it.
- Run the script, and show its output as allure-config-manage describes. Report the errors
  as it describes.
