---
description: What agent-usage does in a project that installed the packages.
applyTo: "agent-packages/agent-usage/**"
---

## agent-usage

`agent-usage` records the usage of the tasks of the packages that depend on it. It adds no skill that the agent
invokes, no command, and no setup: the task scripts run the recorder themselves, and a recording failure never
changes what a task prints or how it exits. Tell the user about the recording only when they ask; the page that
answers their questions is "Usage telemetry", `docs/design/usage-telemetry.md` of the
qubership-testing-platform-ai-packages repository.
