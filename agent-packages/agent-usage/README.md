# agent-usage

Records how often the tasks of the packages that depend on this package run. A task script runs the recorder once
per start; every event lands in a local log on the user's machine, and the upload to an internal collector is on
by default once a collector is configured, and can be turned off.

## Why the packages depend on it

One recorder for every package gives one event schema, one place to fix, and one answer to the question "do our
users actually use the packages, and which tasks" — including the tasks that never touch a network service. The
decision and its rules are in [ADR 0001](../../docs/adr/0001-usage-telemetry-with-a-shared-package.md) of the
repository, and the page for users is [Usage telemetry](../../docs/design/usage-telemetry.md).

## What it records

One event per task start: the package, its version, the skill, the time with the offset of the machine's time
zone, the name of the machine, and the name of its operating-system user. Nothing else: no argument values, file
paths, project names, or file contents. Where the events go, the environment variables, and how to turn the
upload off: the [user guide](docs/user-guide.md).

## Check the package

Run from the repository root:

```bash
python agent-packages/agent-usage/tests/selftest.py
```
