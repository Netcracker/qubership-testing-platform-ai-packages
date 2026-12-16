---
description: Conventions for developing the allure-results-compare package.
applyTo: "agent-packages/allure-results-compare/{apm.yml,README.md}"
---

## Developing allure-results-compare

These rules apply to every change under `agent-packages/allure-results-compare/`, in addition to the rules for all
packages.

### Names

- A plain-language skill is `allure-<object>-<verb>`, such as `allure-results-list`.
- A command is `/allure-<verb>-<object>`, such as `/allure-list-results`. The exception is `/allure-config`, which
  shows and changes the config.
- A filter by date is `date=<text>`.

### Scripts

A task has a Python script in the `scripts/` folder of its plain-language skill. The script does the work, and both
skills run it. Shared code goes into the `allure-common` skill.

### The verdict and the threshold

The similarity of two testcase sets is the Jaccard index. A comparison below the threshold is `UNRELATED`, above it
`COMPARABLE`; the report of an unrelated pair holds the verdict only, and the step-level differences of a comparable
pair are informational and never change the verdict.

### OpenCode commands

The package `allure-results-compare-opencode` has one command file for each command skill. When a command skill is
added, renamed, removed, or gets another `argument-hint`, change the file in its `.apm/prompts/` too, and run its
self-test.

### User documentation

The table of errors in `docs/user-guide.md` lists the errors of the scripts.
