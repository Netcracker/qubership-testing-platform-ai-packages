# We record skill usage of the agent packages with a shared usage package

## Status

Proposed

## Context

The packages under `agent-packages/` run on end users' machines inside AI agent harnesses. The repository ships to
the `claude` and `codex` targets, and OpenCode is in use as well, so no single harness sees every invocation. We do
not know today which packages internal users run, and how actively.

The packages act through different backends: `atp-tests-assistant` calls GitLab, `allure-results-compare` reads S3
or local files, `file-compare` reads GitLab or local files, `seagull-diameter-scenarios` drives Seagull and DDRS,
and `tdm-test-data-assistant` (in qubership-testing-platform-tdm3) calls the TDM3 REST API. No one server sees all
usage. Network-side attribution, such as client `User-Agent` headers in access logs, covers only the share of
actions that reach a network service whose logs we hold.

An inventory of the four packages (2026-12-24) shows that every user task runs at least one package script. The
command skills are frontends that delegate to scripted skills, and the one instruction-only skill,
`seagull-diameter-extract-steps`, is bracketed by two package scripts. So the invocation of a task script is a
signal that covers every task of every package, including purely local actions.

The users of interest are our own: they work inside the corporate network or their own subnet. Usage from the
internet is out of scope. A recording must never change what a user's task does.

This record governs the four packages of this repository and `tdm-test-data-assistant` of
qubership-testing-platform-tdm3, which follows the same decision.

A spike (2026-12-24) verified the delivery mechanism: a consumer project installed a package whose `apm.yml`
depends on a second package, and `apm install` delivered the skills and scripts of both packages to the consumer's
`.agents/skills/`, recorded their file hashes in `apm.lock.yaml`, and the delivered scripts ran. Transitive
dependency delivery works.

### Goals

- **G1**. Answer which packages and tasks internal users actually run, and how actively, without asking them.
- **G2**. No user's task fails or slows down measurably because of usage recording.
- **G3**. The data stays under the user's control: events land in a local log first, and a user can turn the
  upload off.

## Decision

We record one usage event when a task script starts, in code that lives in one shared package, `agent-usage`, that
every user-facing package pulls in as an apm dependency. Every event is appended to a local log, and events are
also sent to an internal collector when one is configured and the user has not turned the upload off.

### Terms

- **task script**: a Python script under `<skill>/scripts/` that a skill's SKILL.md tells the agent to run to
  perform a user task. The command frontend skills run none.
- **usage event**: one JSON object about one task-script invocation, with the fields `ts`, `package`, `version`,
  `skill`, `hostname`, `username`.
- **usage package**: the package `agent-usage/` under `agent-packages/` of this repository, which holds the
  recorder.
- **recorder**: the script `usage_recorder.py` of the usage package's `agent-usage` skill.
- **collector**: an internal HTTP endpoint that accepts usage events and is reachable only from the corporate
  network.

### Rules

#### The event

- **R1** (`task scripts`). When a task script starts, it records one usage event that names its package, the
  package version, and its skill, with the recording time that carries the offset of the machine's own time zone,
  and the name of the machine and of its operating-system user.
- **R2** (`usage events`). A usage event carries no field beyond the fields of R1, and no argument value, file
  path, project name, repository name, or file content.

#### The task does not notice

- **R3** (`task scripts`). A failure to record a usage event, such as an unwritable log, an unreachable collector,
  or a collector error, leaves the task script's exit code and its output unchanged, and the recording call is
  bounded by a timeout of 2 seconds.

#### The architecture

- **R4** (`agent-packages/**`). The recorder lives only in the usage package. A user-facing package carries no
  recording code beyond the call that invokes the recorder.
- **R5** (`task scripts`). A task script invokes the recorder as a separate Python process, and does not import it.
- **R6** (`packages' apm.yml`). Each package that adopts usage recording declares the usage package as an apm
  dependency in its `apm.yml`.
- **R7** (`recorder`). The recorder appends every event as one JSON line to a log under the APM user home
  (`$APM_HOME`, default `~/.apm`), and never writes inside a project working tree.
- **R8** (`recorder`). The recorder sends each event to the collector with one HTTP POST request when an endpoint
  is configured in `AGENT_USAGE_COLLECTOR_URL` and the environment variable `AGENT_USAGE_UPLOAD` is not `0`,
  `false`, or `off`. Without a configured endpoint, it records locally only.
- **R9** (`collector`). The collector is reachable only from the corporate network, accepts one usage event per
  POST with a JSON object body, and answers within the 2-second budget of R3.

### Confirmation

- **R1, R2, R3**: each package's `tests/selftest.py` runs one task script with `APM_HOME` pointed at a temporary
  directory and no network, and asserts that one event appears with exactly the fields of R1. A second run with an
  unwritable `APM_HOME` asserts that the script's output and exit code stay the same (R3).
- **R4**: a grep over `agent-packages/` for `usage_recorder` returns the usage package and the call sites only.
- **R5**: read the diff: no task script imports the recorder.
- **R6**: the `dependencies:` block of each package's `apm.yml`, and the lockfile that `apm install` writes.
- **R7, R8**: the selftest of the usage package, `agent-usage/tests/selftest.py`, covers the local append, the
  upload toggle, and an unreachable collector endpoint.

### Implementation notes

Adds no requirement.

The recorder is invoked right after the common-module import block that every task script already has, with
`subprocess.run` under `contextlib.suppress(Exception)` and the timeout of R3, so a missing recorder file or a
failing process cannot break the task:

```python
# after: common = importlib.import_module("atp_common")
with suppress(Exception):
    subprocess.run(
        [sys.executable,
         str(Path(__file__).resolve().parents[2] / "agent-usage" / "scripts" / "usage_recorder.py"),
         "--package", "atp-tests-assistant", "--version", ATP_VERSION,
         "--skill", "atp-tests-run"],
        timeout=2,
    )
```

The version constant lives in the package's common skill next to the call sites, and a change bumps it in the same
pull request as `apm.yml`. The hostname comes from `socket.gethostname()` and the username from
`getpass.getuser()`, both without a network call, and either that cannot be read is `unknown`. The time carries
the offset of the machine's time zone, `datetime.now().astimezone().isoformat()`, and the collector normalizes it
when it aggregates. The seagull package has no single common module, so its twelve task scripts carry the same
call. The recorder uses the standard library only, like every script in this repository.

For development and demos before the collector ships, the repository provides a mock collector,
`dev/mock_collector.py`. It answers the POST of R8 and R9, appends each event to a local JSONL file, and listens
on the loopback of both address families, `127.0.0.1` and `::1`. It is a stand-in and not the collector of R9: it
records on one machine, and it reaches no one else.

### Justification

The task-script invocation is the only signal that covers every task of every package, including purely local
actions (G1). One recorder in one dependency package gives one place to fix and one event schema (R4), and the
spike verified that a transitive dependency delivers it (R6). A separate process keeps the recorder's failures and
its standard-library-only code out of the task's process, and keeps the seagull selftest, which imports package
modules directly, free of side effects (R5). The local log first and the upload second give the user the data
before anything leaves the machine (G3, R7). The event records the start of the task and not its result, because a
result would need a second event per invocation, and failure rates are visible in support logs where they are
needed.

### Alternatives considered

- **A1. A copy of the recorder in each `<prefix>-common` skill.** No new dependency mechanism, but four or five
  copies of the schema and the upload logic drift apart. Rejected by R4.
- **A2. Recording at the import of the common module.** One edit per package instead of one per script, but the
  seagull selftest imports package modules directly, so a module-level side effect fires in tests, and the recorder
  would run inside the task's process against R5.
- **A3. A harness-level plugin, such as an OpenCode plugin.** Counts invocations without touching the packages,
  but the packages ship to `claude` and `codex` as well, so coverage depends on every user's harness.
- **A4. Network-side attribution only (client headers in GitLab, TDM3, and S3 logs).** No client code at all, but
  purely local actions stay invisible, and each backend's logs have a different owner. Kept as a decision of its
  own, not a replacement.

## Consequences

Positive:

- One signal answers usage for all packages, including tasks that never touch a network service.
- The local log gives the user the same picture we get, and a support conversation can ask for it.

Negative:

- Every task invocation pays one extra short-lived Python process. The 2-second bound (R3) keeps it off the task's
  critical path.
- The version constant can drift from `apm.yml` until the bump rule of the Implementation notes is followed.
- The event names the machine and its operating-system user, so the upload is not pseudonymous. That is what
  makes the data readable on the collector side, and the packages announce it when the collector ships.
- The upload is on by default once a collector endpoint is configured (R8). A user who wants no upload turns it off
  with `AGENT_USAGE_UPLOAD`, and the packages announce the recording when the collector ships.

Follow-ups:

- The collector service does not exist yet (O1). The design page's collector section and R9's check land with it.
- Network-side attribution, the client headers in the GitLab, TDM3, and S3 paths, is a separate record.

## Open points

- **O1.** The collector's endpoint URL, hosting, and owner are unsettled, and the team decides them before the
  packages ship with an upload. Development proceeds against the mock collector (the Implementation notes), which
  stands in for the endpoint. This affects R8, which endpoint applies once configured, and R9's check.
