---
name: diff-compare-files
description: Use only when the user types /diff-compare-files. Compares two files of a supported format and reports the differences with the coordinate of the format.
disable-model-invocation: true
argument-hint: "[a=<path>] [b=<path>] [output=<path>] [mode=<ordered|unordered|keyed>] [key=<name>] [array=<pattern=mode[:key]> ...] [uniqueattrs=<spec>] [csv-key=<col>] [whitespace=<none|leading|all>] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /diff-compare-files

A command frontend for [diff-files-compare](../diff-files-compare/SKILL.md). It reads the
user's arguments literally and runs the script that skill describes; the report, the
reading of the differences, and the errors stay there. For an ordinary request in plain
language ("compare these two files"), follow diff-files-compare directly instead.

## Arguments

```text
/diff-compare-files [a=<path>] [b=<path>] [output=<path>] [mode=<ordered|unordered|keyed>]
    [key=<name>] [array=<pattern=mode[:key]> ...] [uniqueattrs=<spec>] [csv-key=<col>]
    [whitespace=<none|leading|all>]
```

| Argument             | Meaning                                                                                                                     |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `a=<path>`           | The earlier file.                                                                                                           |
| `b=<path>`           | The later file.                                                                                                             |
| `output=<path>`      | The folder that receives report.md, diff.json, and report.html. Default: `OUTPUT_DIR` of the config.                        |
| `mode=<m>`           | The mode of every JSON array without a rule. Default: `ARRAY_MODE` of the config, else `ordered`.                           |
| `key=<name>`         | The key of every keyed array without a rule: a property name, or names joined with `+`. Default: `ARRAY_KEY` of the config. |
| `array=<spec>`       | The mode of the named arrays, `pattern=mode[:key]`; repeat for more.                                                        |
| `uniqueattrs=<spec>` | The attributes that key the XML elements, comma-separated: `attr` or `tag@attr`. Default: `XML_UNIQUEATTRS` of the config.  |
| `csv-key=<col>`      | The column that keys the rows of a CSV file: a header name, or a 1-based number. Default: `CSV_KEY` of the config.          |
| `whitespace=<w>`     | The whitespace of a text file that does not count: `none`, `leading`, or `all`. Default: `WHITESPACE` of the config.        |

Put a value with spaces in double quotes.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run no script. Print the usage
  from the "Arguments" section above, the syntax line and the table of arguments, and
  nothing else.
- Map `a=`, `b=`, `output=`, `mode=`, `key=`, `array=`, `uniqueattrs=`, `csv-key=`, and
  `whitespace=` to `--a`, `--b`, `--output`, `--mode`, `--key`, `--array`,
  `--uniqueattrs`, `--csv-key`, and `--whitespace`.
- When an argument can't be parsed unambiguously, or one is unknown, run nothing. Reply
  with the corrected command and let the user send it or change it.
- Run the script, and show its output as diff-files-compare describes, including the
  reading of the differences. Report the errors as it describes.
