---
name: diff-common
description: Shared script code of the file-compare skills: the config, the errors, and the diff engines of the formats. Not a task; the agent never invokes it.
user-invocable: false
---

# Shared code of the file-compare skills

The scripts of the other skills of this package import the modules of
`scripts/` through `importlib`, with the folder on `sys.path`. The modules have no task of
their own, so the agent doesn't run them.

## What diff_common.py holds

| Part             | Holds                                                                                   |
| ---------------- | --------------------------------------------------------------------------------------- |
| `find_config`    | `.file-compare/config.json`, found from the working directory up.                       |
| `output_dir`     | The output folder, created when missing, or the error that says to ask the user for it. |
| `file_format`    | The format of a file from its extension: JSON, XML, CSV, or text.                        |
| `read_text_file` | The text of a file, or the error that says it cannot be read.                           |
| `difference`     | One entry of the list of differences: `{"op", "path", "old", "new"}`.                   |
| `canonical`      | The text of a value for matching: the key order of an object does not matter.           |
| `uniqueattr_key` | The value of the first unique attribute of an XML element.                              |
| `show_value`     | A value as a short text of a cell of a report.                                          |
| `fail`           | One JSON error object on stderr; a comparison fails with status 2, a config with 1.     |

## What the engines hold

`json_diff.py` compares two JSON values and returns the differences with their JSONPath.
An array compares in the mode of the first rule that matches its path, or in the default
mode: `ordered` pairs the items by their canonical form with `difflib.SequenceMatcher`,
`unordered` compares them as a multiset, and `keyed` pairs them by the value of a key.
`build_rules` checks the rule specs of the command line and the config.

`xml_diff.py` compares two XML documents with their XPath. The elements match by tag, and
within a tag by a unique attribute or positionally, paired by similarity. The text of an
element is trimmed, and the text between the elements is ignored.

`text_diff.py` compares two lists of lines with the whitespace mode, and gives a changed
line the columns of its first differing characters.

`csv_diff.py` compares two CSV files: the header row positionally, and the rows by their
key column or positionally, cell by cell.

`report.py` renders the Markdown report and the self-contained HTML report from the list
of differences.

## Output

A script prints its result on stdout in Markdown. An error is one JSON object on stderr,
`{"ok": false, "error": "<code>", "message": "<text>"}`, with exit status 2. The config
holds no secret, and the scripts print no token.
