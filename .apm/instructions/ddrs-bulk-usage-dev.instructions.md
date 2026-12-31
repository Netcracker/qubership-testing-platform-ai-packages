---
description: Conventions for developing the ddrs-bulk-usage package.
applyTo: "agent-packages/ddrs-bulk-usage/{apm.yml,README.md}"
---

## Developing ddrs-bulk-usage

These rules apply to every change under `agent-packages/ddrs-bulk-usage/`, in addition to the rules for all packages.

### Tests

Run `python agent-packages/ddrs-bulk-usage/tests/selftest.py` after a change; the run is mandatory on a machine that
changed the package. It needs pytest, openpyxl, and pyyaml; CI installs them in `package-tests.yaml`. The compose
tests live in `tools/compose/tests`, the SKILL.md frontmatter check in `tests/test_skill_frontmatter.py`.

### Commands and skills

- A command is `/ddrs-<verb>-<object>` (compose-bulk-workbook, adapt-template, apply-subscribers,
  run-bulk-workbook). When the command contract lands, its plain-language skill is `ddrs-<object>-<verb>`.
- The package ships one command file in `.apm/prompts/` for each command. Prompts do not deploy to Codex targets
  (microsoft/apm#1781); the instructions file is the always-deployed channel, so keep it consistent with the
  commands and skills.

### Safety contract

The rules that must not weaken live in `.apm/instructions/ddrs-bulk-usage.instructions.md`: the sandbox-versus-
canonical discipline, the row-confirmation gate, and the dry run before a real run. A new or changed skill must not
contradict them.

### Activation

APM 1.0.0 runs neither the `scripts:` key nor a `lifecycle:` block of a dependency package, so the package cannot
activate itself at the consumer's `apm install`. The `README` documents the manual activation and the optional
consumer-side lifecycle block; do not re-introduce a package-side activation hook or an `x-workplace:` block.
