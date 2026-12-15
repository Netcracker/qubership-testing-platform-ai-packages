# allure-results-compare-opencode user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/allure-results-compare-opencode
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

The package brings the skills of [allure-results-compare](../../allure-results-compare/docs/user-guide.md) and adds
the commands of this package to the `/` menu of OpenCode. The setup, the config, and the errors are described in the
user guide of that package, and stay the same.

## The commands

| Command                   | Arguments                                                                             | What it does                                                           |
| ------------------------- | ------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `/allure-list-results`    | `date=<text>`, `dir=<path>`                                                           | List the runs of the results tree, with their counts and pass rate     |
| `/allure-compare-results` | `run=<id>`, `vs=<id>`, `dir=<path>`, `output=<path>`, `threshold=<number>`            | Compare the results of two runs, by default the two newest ones        |
| `/allure-config`          | `KEY=value`, for example `RESULTS_DIR="C:/allure/Opensearch/Results"`                 | Show or change the config, and create it                               |

Put a value with spaces in double quotes. `help` as the only argument prints the usage of
the command.

## Examples

```text
/allure-list-results
/allure-list-results date=2026-12
/allure-compare-results
/allure-compare-results run=2026-12-15
/allure-compare-results run=2026-12-14/01-30-28 vs=2026-12-15/01-27-18
/allure-config RESULTS_DIR="C:/allure/Opensearch/Results"
/allure-config OUTPUT_DIR="D:/allure-compare"
```

A comparison writes its folder into `OUTPUT_DIR`. When the config does not hold it yet,
the agent asks you for the folder, sets it with `/allure-config`, and runs the comparison
again.
