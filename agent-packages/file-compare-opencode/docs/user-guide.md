# file-compare-opencode user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/file-compare-opencode
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

The package brings the skills of [file-compare](../../file-compare/docs/user-guide.md) and adds
the commands of this package to the `/` menu of OpenCode. The setup, the config, and the errors are described in the
user guide of that package, and stay the same.

## The commands

| Command               | Arguments                                                                                                                                                                                         | What it does                                                       |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `/diff-compare-files` | `a=<path>`, `b=<path>`, `output=<path>`, `mode=<ordered\|unordered\|keyed>`, `key=<name>`, `array=<pattern=mode[:key]>`, `uniqueattrs=<spec>`, `csv-key=<col>`, `whitespace=<none\|leading\|all>` | Compare two files of a supported format and report the differences |
| `/diff-config`        | `KEY=value`, for example `OUTPUT_DIR="D:/compares"`                                                                                                                                               | Show or change the config, and create it                           |

Put a value with spaces in double quotes. `help` as the only argument prints the usage of
the command.

## Examples

```text
/diff-compare-files a=config.json b=config-new.json
/diff-compare-files a=old.xml b=new.xml uniqueattrs=ref
/diff-compare-files a=run1.csv b=run2.csv csv-key=id
/diff-compare-files a=users.json b=users2.json array="$.users[*]=keyed:id"
/diff-config OUTPUT_DIR="D:/compares"
```

A comparison writes its folder into `OUTPUT_DIR`. When the config does not hold it yet,
the agent asks you for the folder, sets it with `/diff-config`, and runs the comparison
again.
