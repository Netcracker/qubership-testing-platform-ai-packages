# allure-results-compare-opencode

The slash commands of [allure-results-compare](../allure-results-compare/README.md) for OpenCode. OpenCode lists
commands in its `/` menu but not skills, so the skills of that package alone give no `/allure-compare-results`
there. This package adds one command file for each command skill, and it depends on `allure-results-compare`, so
one install brings both.

To install the package and check it, follow the [user guide](docs/user-guide.md).

## Commands

Each command file loads the skill of the same name and passes it the text after the command name as `$ARGUMENTS`.
The rules, the arguments, and the safety checks stay in the skill. The package has no logic of its own.

| Command                   | Does                                                                       |
| ------------------------- | -------------------------------------------------------------------------- |
| `/allure-list-results`    | List the runs of the results tree, with their counts and pass rate         |
| `/allure-compare-results` | Compare the results of two runs of Allure, and report the differences      |
| `/allure-config`          | Show or change the config of allure-results-compare                        |

The arguments and examples are in the
[user guide of the main package](../allure-results-compare/docs/user-guide.md), and the keys of the config under
[Settings](../allure-results-compare/README.md#settings) of that package.

## Keeping it in sync

A command file repeats the `argument-hint` of its skill in `allure-results-compare`. When a command skill is added,
renamed, removed, or gets another `argument-hint`, change the file in `.apm/prompts/` too. The self-test fails until
the two match:

```bash
python agent-packages/allure-results-compare-opencode/tests/selftest.py
```
