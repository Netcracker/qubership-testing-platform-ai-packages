# agent-usage user guide

This package records how often the tasks of the packages that depend on it run. It adds no task and no command:
everything below happens when a task of another package starts.

## What is recorded

One event per task start: the package, its version, the skill, the time with the offset of this machine's time
zone, the name of the machine, and the name of its operating-system user. Nothing else: no argument values, no
file paths, no project names, no file contents. The full picture, with a diagram of where the events go, is the
[Usage telemetry](../../../docs/design/usage-telemetry.md) page.

## What you can set

| Variable | Meaning |
| --- | --- |
| `AGENT_USAGE_COLLECTOR_URL` | The URL that receives the events, one POST per event. Unset by default: without it, nothing is sent anywhere. |
| `AGENT_USAGE_UPLOAD` | `0`, `false`, or `off` turns the upload off. The local log keeps receiving the events. |

## Where the events are

The log is `~/.apm/usage/usage.jsonl`, one event per line, newest last (`APM_HOME` moves the home). It is yours
to read and to delete; the recorder starts a new log on the next task.

A recording failure never changes what a task prints or how it exits: the recorder runs as a separate process,
and the task ignores it.
