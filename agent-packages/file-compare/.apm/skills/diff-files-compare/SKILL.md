---
name: diff-files-compare
description: Use when the user asks to compare two files and see what changed, for example "compare config.json with config-new.json", "what changed in this XML", "diff these two files", "compare the two CSV exports ignoring the order of the rows". Reports the differences with the coordinate of the format.
user-invocable: false
---

# Compare two files

A script compares the two files, writes the comparison into the output folder, and prints
the report. The agent builds no diff itself and reads no file to look for changes.

## Run

```bash
python <skill folder>/scripts/compare_files.py --a PATH --b PATH [--output PATH] [--mode MODE] [--key NAME] [--array PATTERN=MODE[:KEY]] [--uniqueattrs SPEC] [--csv-key COL] [--whitespace none|leading|all]
```

Run the script from the folder in which the package is installed, so that it finds
`.file-compare/config.json`. If `python` isn't found, try `python3` or `py -3`. Quote each
value for the shell.

The script prints the report in Markdown. Show it to the user exactly as it is, the whole
report included: don't shorten, reformat, or summarize it unless the user asks. You may
add your reading of the differences after it, as [Read the differences](#read-the-differences)
describes. An error comes as one JSON object on stderr with exit status 2; report its
`message` and the remedy it names. Exit status 1 means the files differ, and 0 that they
hold the same data.

## Map the request to options

| User says                             | Option                                 |
| ------------------------------------- | -------------------------------------- |
| two files, nothing else               | `--a A --b B`                          |
| an output folder in the request       | `--output PATH`                        |
| "ignore the order of the rows/arrays" | `--mode unordered`                     |
| "compare by id/key"                   | `--mode keyed --key NAME`              |
| the key of one named array            | `--array PATTERN=keyed:NAME`           |
| XML elements keyed by an attribute    | `--uniqueattrs attr` or `tag@attr,...` |
| the key column of a CSV               | `--csv-key COL`                        |
| "ignore the indentation/whitespace"   | `--whitespace leading` or `all`        |

The formats come from the extensions: `.json`, `.xml`, `.csv`, and the text of `.txt` and
its kin. Both files must have the same format. Of the options, only `--a` and `--b` are
required; the rest come from the config, and the command line wins over it.

## How the comparison works

Each difference holds the coordinate of its format: a JSONPath for JSON
(`$.users[2].name`), an XPath for XML (`/document/story/section[2]/@ref`), a row and a
column for CSV (`R7:C3`), and a line with its columns for text (`L12:C5-9`).

A JSON array compares in one of three modes. `ordered` (the default) pairs the items by
their similarity, so an item inserted in the middle does not shift the tail, and the
order of the items counts. `unordered` compares the items as a multiset: the order does
not count, and a value that changed shows as a removal and an addition. `keyed` pairs the
items by the value of a property, ignores the order, and reports a change under the key
of the item, for example `$.users[id=BB].name`; the key can be several names joined with
`+`. The rules of the config name the arrays and their modes, and the option `--array`
adds a rule for one comparison. XML elements key by a unique attribute in the same way.

The text compares without the line endings, and with the whitespace of the mode. The CSV
header row compares positionally, and the rest of the rows by the key column or
positionally.

## When OUTPUT_DIR is not set

The script fails with `output_dir_missing`. Ask the user for the folder that receives the
reports, and set it with diff-config-manage (`OUTPUT_DIR`), then run the comparison
again. Don't pick a folder yourself.

## Read the differences

After the report, add your reading of the differences when the user asks what the changes
mean or what to do about them. Take every fact from the report or from `diff.json` of the
comparison folder, and mark what you report beyond them as your reading. Don't invent
causes that the differences do not support.

- A change of a value is a fact; its meaning comes from the file. A changed version
  number, a changed threshold, or a changed path can be intended, accidental, or an
  artifact of the tool that wrote the file. Say what the difference is, and let the user
  judge why.
- A removal and an addition of the same array in the `unordered` mode is the sign of a
  value that changed; name the old and the new value, and offer the `keyed` mode to see
  what changed inside.
- When the report holds many differences of the same kind, group them: "12 lines differ
  only in whitespace", "the same attribute changed on 5 elements". Say what a group has
  in common, and let one example carry the group.
