# file-compare

Skills that compare two files of a supported format and report what changed: the list of
the differences, each with the coordinate of its format — a JSONPath for JSON, an XPath
for XML, a row and a column for CSV, and a line with its columns for text. The agent reads
the differences and explains them. One skill compares, and one shows and changes the
settings of the package.

The scripts use only the standard library of Python 3.9. A comparison writes its report,
its diff, and an HTML view into the output folder of the config.

## Skills

A task has a plain-language skill, which the agent picks from an ordinary request, and a
command, which the agent runs only when you type its name. The command is a frontend for
the skill with formal arguments.

| Plain-language skill                                          | The command it serves | Purpose                                                     |
| ------------------------------------------------------------- | --------------------- | ----------------------------------------------------------- |
| [diff-files-compare](.apm/skills/diff-files-compare/SKILL.md) | `/diff-compare-files` | Compares two files and reports the differences              |
| [diff-config-manage](.apm/skills/diff-config-manage/SKILL.md) | `/diff-config`        | Shows and changes the config of the package, and creates it |
| [diff-common](.apm/skills/diff-common/SKILL.md)               |                       | Shared script code. Not a task; the agent never invokes it  |

The package instruction
[file-compare](.apm/instructions/file-compare.instructions.md) applies to a plain request:
the agent takes the differences from the script, shows the report as printed, and does not
diff the files itself.

## OpenCode

OpenCode shows commands in its `/` menu but not skills, so the package ships one command
file beside each command skill, in its own `.apm/prompts/`. APM writes the skills to
`.agents/skills/` and the commands to `.opencode/commands/`, and `/diff-compare-files`
there loads the command skill of that name and follows it, as in Claude Code. OpenCode
2.0.23 or later is required: versions before it ignore the metadata of the command skills,
so the model can start a command skill on its own. On a harness whose skills already
appear as commands, such as Claude Code, the command file adds nothing: the skill already
appears in the `/` menu under the same name.

## What a comparison holds

Each difference holds the coordinate of its format, so the agent and the scripts can name
a change precisely:

| Format | Coordinate                                              | Example                                  |
| ------ | ------------------------------------------------------- | ---------------------------------------- |
| JSON   | JSONPath                                                | `$.users[2].name`, `$.users[id=BB].name` |
| XML    | XPath                                                   | `/document/story/section[2]/@ref`        |
| CSV    | Row and column, with the header when the rows are keyed | `R7:C3`, `R[42]:Cname`                   |
| Text   | Line and columns                                        | `L12:C5-9`                               |

A JSON array compares in one of three modes, which the config and the command line give
it: `ordered` (the order counts, and an item inserted in the middle does not shift the
tail), `unordered` (the items are a multiset), and `keyed` (the items pair by the value of
a property, and the order does not count). The XML elements key by a unique attribute in
the same way, and the rows of a CSV key by a column.

Each comparison writes its folder into `OUTPUT_DIR`:

```text
<OUTPUT_DIR>/Compare_2026-12-16-10-00-00_a_vs_b/
├── report.md                            the report, as the script prints it
├── diff.json                            the differences, for the agent and for scripts
└── report.html                          the differences as a colored page
```

## Settings

The package keeps its settings in one file, `.file-compare/config.json`, in the folder in
which the package is installed. A script looks for it from the working directory up.
`/diff-config` creates the file when there is none.

To install the package and run the skills, follow the [user guide](docs/user-guide.md).
