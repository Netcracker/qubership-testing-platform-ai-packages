# Usage telemetry in the agent packages

The agent packages record how often their tasks run, so that we can see which packages our users actually use and
which ones gather dust. The recording runs on your machine, writes to a local log first, and sends nothing anywhere
until a collector is configured and you have not turned the upload off. The pilot records the tasks of
atp-tests-assistant; the other packages follow. The design decision lives in
[ADR 0001](../adr/0001-usage-telemetry-with-a-shared-package.md).

## What is recorded

Every time a task of a package runs, one event with these fields is written:

| Field | Example | What it says |
| --- | --- | --- |
| `ts` | `2026-12-24T16:55:41+04:00` | When the task started, with the offset of this machine's time zone |
| `package` | `atp-tests-assistant` | Which package ran |
| `version` | `0.19.0` | The package version |
| `skill` | `atp-tests-run` | Which skill ran |
| `hostname` | `NB-1234` | The name of the machine |
| `username` | `asmirnov` | The name of its operating-system user |

The same event lands in your local log, and when the upload is on, the same event goes to the internal collector.
Nothing is added on the way: the collector receives exactly the event your log holds.

## What is never recorded

The event carries no argument values, file paths, project names, repository names, or file contents. We learn that
`atp-tests-run` ran in a package of version `0.19.0` on the machine named in `hostname` under the user named in
`username`, and nothing about your tests, your environments, or your pipelines. The two names are what makes the
data readable on our side; if you would rather they did not reach the collector, turn the upload off.

A recording problem never changes what your task does. If the log cannot be written, the collector is unreachable,
or the recorder itself fails, the task finishes with the same exit code and the same output as without recording.
The recording call is bounded by a 2-second timeout.

## Where the events go

```mermaid
flowchart LR
    you["You run a task, for example /atp-run-tests"] --> start["The task script starts"]
    start --> local["One event is appended to the local log"]
    local -->|"upload on, collector configured"| collector["Internal collector (corporate network only)"]
    local -->|"no collector configured, or upload off"| stays["Nothing leaves your machine"]
```

- **The local log** always receives the event. It lives under the APM user home, `~/.apm/usage/usage.jsonl` (the
  `APM_HOME` variable moves it).
  The log never appears inside your project working tree.
- **The internal collector** receives the event only when both hold: an endpoint is configured in
  `AGENT_USAGE_COLLECTOR_URL`, and you have not turned the upload off. The collector is reachable only from the
  corporate network, so an installation outside it records locally and sends nothing.

## How to turn the upload off

Set the environment variable `AGENT_USAGE_UPLOAD` to `0`, `false`, or `off`:

```bash
export AGENT_USAGE_UPLOAD=off
```

With the upload off, events still land in the local log, which stays on your machine. To stop recording entirely,
remove the `agent-usage` package, or ask us to; the packages keep working without it.

## Where to look when something looks wrong

- A task behaved oddly after an update, and you suspect the recording: check that the task's exit code and output
  match what the skill documents. If they do, the recording is not the cause; the task never reads the recorder's
  result.
- You want to see what we would see: open `~/.apm/usage/usage.jsonl`. Each line is one event, one per task
  invocation, newest last.
- The local log grows without bound: it is a plain JSONL file, and deleting it is safe. The recorder starts a new
  one on the next task.

## How it works

The recorder is a small standard-library-only script, `agent-usage/scripts/usage_recorder.py`, that every package
gets through an apm dependency. Each task script invokes it once, as a separate process, right after the common
module loads. A failed invocation is swallowed. To see the events arrive before the collector exists, run the mock
collector of the repository, `python dev/mock_collector.py`, and point `AGENT_USAGE_COLLECTOR_URL` at
`http://localhost:8077/usage-events`; it appends every event to a local file. The full decision, the rules a
change is checked against, and the alternatives we rejected are in
[ADR 0001](../adr/0001-usage-telemetry-with-a-shared-package.md).
