---
name: agent-usage
description: The recorder of the usage events of the packages that depend on this package. Not a task; the agent never invokes it.
user-invocable: false
---

# The usage recorder

The task scripts of the packages that depend on `agent-usage` run `scripts/usage_recorder.py` as a separate
process, once per task start. It has no task of its own, so the agent does not run it and does not read it.

What is recorded, where the events go, and how a user turns the upload off: the "Usage telemetry" page,
`docs/design/usage-telemetry.md` of the qubership-testing-platform-ai-packages repository, and ADR-0001 beside it.
