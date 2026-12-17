---
description: Conventions for developing the file-compare package.
applyTo: "agent-packages/file-compare/{apm.yml,README.md}"
---

## Developing file-compare

These rules apply to every change under `agent-packages/file-compare/`, in addition to the rules for all
packages.

### Names

- A plain-language skill is `diff-<object>-<verb>`, such as `diff-files-compare`.
- A command is `/diff-<verb>-<object>`, such as `/diff-compare-files`. The exception is `/diff-config`, which
  shows and changes the config.
- The rule of one array is `PATTERN=MODE[:KEY]`, and a rule of the config is an object with `path`, `mode`, and
  `key`.

### Scripts

A task has a Python script in the `scripts/` folder of its plain-language skill. The script does the work, and both
skills run it. Shared code goes into the `diff-common` skill: one module per concern, `diff_common.py` for the
config and the errors, and one module per format.

### The exit codes of a comparison

A comparison exits with 0 when the files hold the same data, with 1 when they differ, and with 2 for an error. A
difference is one object with `op`, `path`, `old`, and `new`; the `path` holds the coordinate of the format. The
engines add no field to a difference, so the contract of `diff.json` stays one list.

### The modes of the arrays

An array compares in the mode of the first rule that matches its path, and otherwise in the default mode. The
modes are `ordered` (the default), `unordered`, and `keyed`; a keyed comparison needs a key, and fails without
one. The XML elements key by `XML_UNIQUEATTRS`, and the rows of a CSV by `CSV_KEY`.

### OpenCode commands

The package `file-compare-opencode` has one command file for each command skill. When a command skill is
added, renamed, removed, or gets another `argument-hint`, change the file in its `.apm/prompts/` too, and run its
self-test.

### User documentation

The table of errors in `docs/user-guide.md` lists the errors of the scripts.
