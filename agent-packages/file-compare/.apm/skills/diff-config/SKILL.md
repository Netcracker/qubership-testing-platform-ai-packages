---
name: diff-config
description: Use only when the user types /diff-config. Shows the config of file-compare, or changes its values, and creates it when there is none.
disable-model-invocation: true
argument-hint: "[KEY=value ...] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /diff-config

A command frontend for [diff-config-manage](../diff-config-manage/SKILL.md). It reads the
user's arguments literally and runs the script that skill describes; the output and the
errors stay there. For an ordinary request in plain language ("show the config"), follow
diff-config-manage directly instead.

## Arguments

```text
/diff-config [KEY=value ...]
```

| Argument    | Meaning                                                                                               |
| ----------- | ----------------------------------------------------------------------------------------------------- |
| none        | Show the config.                                                                                      |
| `KEY=value` | Set `OUTPUT_DIR`, `ARRAY_MODE`, `ARRAY_KEY`, `ARRAYS`, `XML_UNIQUEATTRS`, `CSV_KEY`, or `WHITESPACE`. |
| `KEY=`      | Remove a folder or a key, or return a mode or a list to its default.                                  |

Put a value with spaces, commas, or JSON in double quotes.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map each `KEY=value` to `--set KEY=value`, with the key as typed. Without arguments, run
  the script without options.
- When an argument is not `KEY=value`, or the key is unknown, run nothing. Reply with the
  corrected command and let the user send it or change it.
- Run the script, and show its output as diff-config-manage describes. Report the errors
  as it describes.
