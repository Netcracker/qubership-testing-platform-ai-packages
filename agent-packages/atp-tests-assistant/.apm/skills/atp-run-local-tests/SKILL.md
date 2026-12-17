---
name: atp-run-local-tests
description: Use only when the user types /atp-run-local-tests. Runs test files or the tests of a tag with Playwright from the local tests folder.
disable-model-invocation: true
argument-hint: "test=<name> ... | scope=<tag> [env=<environment>] [ui=true] [repeat=<n>] [var=NAME=value ...] | help"
metadata:
  opencode/autoinvoke: "false"
---

# /atp-run-local-tests

A command frontend for [atp-local-tests-run](../atp-local-tests-run/SKILL.md). It reads the user's arguments literally
and runs the script that skill describes; the confirmation, the way of waiting, and the handling of the result stay
there. For an ordinary request in plain language ("run the test X locally"), follow atp-local-tests-run directly
instead.

## Arguments

```text
/atp-run-local-tests test=<name> [test=<name> ...] | scope=<tag>  [env=<environment>]
                     [ui=true|false] [repeat=<n>] [var=NAME=value ...]
```

| Argument            | Meaning                                                                            |
| ------------------- | ---------------------------------------------------------------------------------- |
| `test=<name>`       | A test file, by its name. Repeat it to run several.                                |
| `scope=<tag>`       | The tests with this tag, with or without `@`.                                      |
| `env=<environment>` | The environment configuration: the name of its JSON file or a part of it.          |
| `ui=true`           | Open the UI mode of Playwright. The default is `false`.                            |
| `repeat=<n>`        | Run each test this many times. The default is 1.                                   |
| `var=NAME=value`    | A variable for the tests. Repeat it for more.                                      |

Put a name or a value with spaces in double quotes: `test="Create customer"`.

## Behavior

- When the only argument is `help`, `--help`, `-h`, or `?`, run nothing. Print the usage from the "Arguments" section
  above, the syntax line and the table of arguments, and nothing else.
- Give either `test=` or `scope=`. With neither, ask for the test or the tag. Never infer the name.
- When an argument can't be parsed unambiguously, run nothing. Reply with the corrected command and let the user send
  it or change it.
- Map the arguments to the options of the script (`test=` to `--test`, `scope=` to `--scope`, `env=` to `--env`,
  `ui=true` to `--ui`, `repeat=` to `--repeat`, `var=` to `--var`), run it without `--yes`, and ask or don't ask for a
  confirmation, as atp-local-tests-run describes.
- Report the identifiers, the result, and the errors as atp-local-tests-run describes.
