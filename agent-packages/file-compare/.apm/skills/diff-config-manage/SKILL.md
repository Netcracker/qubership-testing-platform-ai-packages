---
name: diff-config-manage
description: Use when the user asks to show or change the settings of file-compare, or to create its config, for example "show the file-compare config", "set the output folder", "compare arrays by id from now on".
user-invocable: false
---

# Manage the config of file-compare

A script shows `.file-compare/config.json` and changes its values, and creates the file
when there is none.

## Run

```bash
python <skill folder>/scripts/manage_config.py [--set KEY=value ...]
```

Run the script from the folder in which the package is installed. If `python` isn't
found, try `python3` or `py -3`. Quote each value for the shell; a value that holds
spaces, commas, or JSON goes into double quotes.

The script prints the config in Markdown. Show it to the user exactly as it is. An error
comes as one JSON object on stderr with exit status 2; report its `message` and the
remedy it names. Exit status 2 also means a wrong command line.

## Map the request to options

| User says                              | Option                        |
| -------------------------------------- | ----------------------------- |
| "show the config"                      | none                          |
| a folder for the reports               | `--set OUTPUT_DIR=PATH`       |
| "arrays compare without order"         | `--set ARRAY_MODE=unordered`  |
| "compare arrays by ID"                 | `--set ARRAY_KEY=id`          |
| a rule for one array                   | `--set ARRAYS=[...]`          |
| XML elements keyed by an attribute     | `--set XML_UNIQUEATTRS=[...]` |
| a key column of the CSV                | `--set CSV_KEY=COL`           |
| "ignore the indentation of text files" | `--set WHITESPACE=leading`    |

The values of `ARRAYS` and `XML_UNIQUEATTRS` are JSON lists, for example:

```bash
manage_config.py --set "ARRAYS=[{\"path\": \"$.users[*]\", \"mode\": \"keyed\", \"key\": \"id\"}]"
manage_config.py --set "XML_UNIQUEATTRS=[\"ref\", {\"tag\": \"section\", \"attr\": \"name\"}]"
```

A rule of `ARRAYS` holds the `path` of the array (a JSONPath with `$`, parts, and an
optional `[*]` at the end), its `mode` (`ordered`, `unordered`, or `keyed`), and, for the
`keyed` mode, its `key` (a property name, or a list of names). An entry of
`XML_UNIQUEATTRS` is an attribute name, a `tag@attr` text, or an object with `tag` and
`attr`.

All values are checked before anything is written, so a wrong one changes nothing. An
empty value removes `OUTPUT_DIR`, `ARRAY_KEY`, and `CSV_KEY`, and returns `ARRAY_MODE`,
`ARRAYS`, `XML_UNIQUEATTRS`, and `WHITESPACE` to their defaults.

## How the config is used

The comparison reads the config from the working directory up. The command line of
compare_files.py wins over the config, so a rule of the config holds until the user
changes or removes it, and a one-off rule of the command line applies to one comparison
only.
