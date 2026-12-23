# file-compare user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/file-compare
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

For OpenCode, use `--target opencode`:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/file-compare
```

OpenCode 2.0.23 or later is required. APM writes the skills to `.agents/skills/` and the commands to
`.opencode/commands/`. Run `apm compile` once, so that the instruction of the package reaches `AGENTS.md`. OpenCode
reads the commands, the skills, and the config as they are, so it needs no restart; restart it only when a command
does not appear in the `/` menu.

You need Python 3.9 or later on the machine. The scripts use only its standard library.

## Set up the config

The skills need to know where a comparison writes its folder, and how the arrays compare
by default.

1. Create `.file-compare/config.json` in the folder in which you start your agent: type
   `/diff-config`, which writes the file, and fill in your values, or copy the example
   below.
2. Without the file, give the values in the request or the command, for example
   `/diff-compare-files a=config.json b=config-new.json output="D:/compares"`. A
   comparison needs the output folder: the agent asks for it, sets `OUTPUT_DIR` with
   `/diff-config`, and runs the comparison again.

```json
{
  "OUTPUT_DIR": "D:/compares",
  "ARRAY_MODE": "ordered",
  "ARRAY_KEY": "",
  "ARRAYS": [
    { "path": "$.users[*]", "mode": "keyed", "key": "id" }
  ],
  "XML_UNIQUEATTRS": ["ref"],
  "CSV_KEY": "",
  "WHITESPACE": "none"
}
```

| Key               | Holds                                                                                                     | When it can stay empty                      |
| ----------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------- |
| `OUTPUT_DIR`      | The folder that receives the folders of a comparison.                                                     | Until the first comparison; the agent asks. |
| `ARRAY_MODE`      | The mode of a JSON array without a rule: `ordered`, `unordered`, or `keyed`. It returns to `ordered`.     | When the default suits.                     |
| `ARRAY_KEY`       | The key of a keyed array without a rule: a property name, or names joined with `+`.                       | When no rule names a keyed array.           |
| `ARRAYS`          | The rules of the arrays, as a JSON list of `{"path", "mode", "key"}` objects.                             | When the modes come from the command line.  |
| `XML_UNIQUEATTRS` | The attributes that key the XML elements, as a JSON list of `"attr"`, `"tag@attr"`, or `{"tag", "attr"}`. | When the XML compares positionally.         |
| `CSV_KEY`         | The column that keys the rows of a CSV file: a header name, or a 1-based number.                          | When the rows compare positionally.         |
| `WHITESPACE`      | The whitespace of a text file that does not count: `none`, `leading`, or `all`. It returns to `none`.     | When the text compares as it is.            |

A rule of `ARRAYS` names an array and its mode. The `path` is a JSONPath with `$`, its
parts, and an optional `[*]` at the end; a `*` part of the pattern matches any single part
of the path. So `$.users[*]` names the array of `$.users`, and `$[*].tags` names the
`tags` array of every element of the root array. A `keyed` rule carries the `key`: the
name of a property, or a list of names for a composite key.

To set one key from the command, give it as `KEY=value`, with the value in double quotes
when it holds spaces:

```text
/diff-config OUTPUT_DIR="D:/compares"
```

Every command of the package takes `help` as its only argument and prints its usage.

## Compare two files

```text
/diff-compare-files a=config.json b=config-new.json
/diff-compare-files a=old.xml b=new.xml uniqueattrs=ref
/diff-compare-files a=run1.csv b=run2.csv csv-key=id
/diff-compare-files a=users.json b=users2.json array="$.users[*]=keyed:id"
```

The formats come from the extensions: `.json`, `.xml`, `.csv`, and the text of `.txt`,
`.text`, `.log`, `.md`, and `.list`. Both files must have the same format. The script
prints the report and writes the folder of the comparison.

`a=` and `b=` name the two files. `output=` is the folder of the comparison for that run,
in the place of `OUTPUT_DIR`. `mode=`, `key=`, and `array=<pattern=mode[:key]>` set the
modes of the JSON arrays for that comparison, in the place of `ARRAY_MODE`, `ARRAY_KEY`,
and `ARRAYS`. `uniqueattrs=<spec>` keys the XML elements, `csv-key=<col>` keys the rows of
a CSV file, and `whitespace=<none|leading|all>` names the whitespace of a text file that
does not count, each in the place of its key of the config.

The report holds the verdict, the options the comparison applied, and one row per
difference: the operation (added, removed, or changed), the coordinate of the format, and
the old and the new value. After the report, the agent reads the differences: it groups
the changes that share a cause, and says what a change means in the file. What the agent
reports beyond the facts of the report is marked as its reading.

### The modes of the arrays

`{1, 2, 3}` and `{3, 2, 1}` compare by the mode of the array. In the `ordered` mode, the
default, the order counts, and the report holds the changes of the rearranged items. In
the `unordered` mode the order does not count, and the two arrays are equal. In the
`keyed` mode the items pair by the value of a property, the order does not count, and a
change reports under the key of the item: `$.users[id=BB].name` — readable, and stable
when the items move.

| The array holds               | Mode                     | The key                         |
| ----------------------------- | ------------------------ | ------------------------------- |
| Primitives, the order counts  | `ordered`                | —                               |
| Primitives, order-insensitive | `unordered`              | —                               |
| Objects with a natural key    | `keyed`                  | The property, or names with `+` |
| Objects without a key         | `ordered` or `unordered` | —                               |

The XML elements work the same way: without `XML_UNIQUEATTRS` they compare positionally,
with one they pair by its value wherever the element stands.

## The folders of a comparison

Each comparison writes one folder into `OUTPUT_DIR`, named after the two files and the
time:

```text
D:/compares/Compare_2026-12-16-10-00-00_config_vs_config-new/
├── report.md                            the report, as the script prints it
├── diff.json                            the differences, for the agent and for scripts
└── report.html                          the differences as a colored page
```

`diff.json` holds the two files, the format, the options the comparison applied, and one
object per difference with its `op`, its `path`, and its `old` and `new` values in full.
The cells of the report hold a shortened text of the values; the full values are always
in `diff.json`. The HTML page colors the added rows green, the removed red, and the
changed yellow, and opens in any browser; it needs no network. A comparison never writes
into the compared files.

## Errors

The scripts report an error as one JSON object on stderr. A comparison exits with status
2 for an error, 1 when the files differ, and 0 when they hold the same data; the config
script exits with status 1 for an error. The agent reports the `message` and the remedy.

| Error                   | When                                                                   | Remedy                                                        |
| ----------------------- | ---------------------------------------------------------------------- | ------------------------------------------------------------- |
| `config_unreadable`     | The config holds no JSON object, or cannot be read.                    | Fix or recreate the config with `/diff-config`.               |
| `config_unwritable`     | The config cannot be written.                                          | Check the permissions of the folder.                          |
| `output_dir_missing`    | `OUTPUT_DIR` is empty and no `output=` was given.                      | Name the folder to the agent; it sets it with `/diff-config`. |
| `output_dir_unwritable` | The output folder cannot be created or written.                        | Check the permissions, or set another folder.                 |
| `file_missing`          | One of the two files does not exist.                                   | Check the paths of the request.                               |
| `file_unreadable`       | A file cannot be read.                                                 | Check the permissions and the encoding.                       |
| `format_unsupported`    | The extension names no format of the package.                          | Rename the file, or copy it to a `.txt`.                      |
| `format_mismatch`       | The two files have different formats.                                  | Compare files of the same format.                             |
| `parse_error`           | A file does not hold what its extension promises.                      | Fix the file, or compare it as text.                          |
| `bad_argument`          | The command line is wrong, for example an array rule without its mode. | Correct the command.                                          |
| `unknown_key`           | `/diff-config` was given a key that the config doesn't hold.           | Use a key from the table above.                               |
| `invalid_value`         | A value is wrong, for example an `ARRAY_MODE` outside the three modes. | Correct the value. Nothing was changed.                       |

## Check the package

```bash
python agent-packages/file-compare/tests/selftest.py
```

The self-test writes sample files into a temporary folder and runs the scripts against
them, and compares the command files of `.apm/prompts/` with the command skills. It does
not touch your files and does not need a network.
