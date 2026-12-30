---
description: Rules for the DDRS bulk usage skills when a request comes in plain language and not as a slash command.
applyTo: "**/*"
---

# DDRS bulk usage rules

These rules hold when the user asks for a DDRS bulk workbook task in plain language ("compose the bulk workbooks",
"adapt the template to our OCS", "apply the new subscriber numbers", "run the workbook locally") and the matching
`ddrs-*` skill applies: ddrs-compose-bulk-workbook, ddrs-adapt-template, ddrs-apply-subscribers,
ddrs-run-bulk-workbook, ddrs-bulk-rating-scope. A `/ddrs-*` slash command already carries the user's explicit
arguments and follows its own page.

## Where compose may write

Compose and discover write to the sandbox `ddrs-bulk-usage/tests-ddrs/` and the scratch `ddrs-bulk-usage/temp/`.
The canonical `tests-ddrs/` of the test repository is read-only for brownfield input: copy or promote files there
only when the user approved them. Re-running compose overwrites the sandbox templates with canonical ones, so an
adapted template that compose must keep needs the user's say-so before the run.

## What needs the user

- A compose whose suite holds more rows than the row-confirmation threshold stops and asks. Shorten the scope, drop a suite, or raise
  the threshold only with the user's answer.
- A real run sends usages to a real OCS. Run it only when the user asked for the real run, after a dry run, and
  name the workbook and the environment you are about to use before it starts.

## The compose tool

`python -m ddrs_compose` works only after activation: `python -m pip install
apm_modules/<your-apm-catalog>/agent-packages/ddrs-bulk-usage/tools/compose` (the README of the package holds the
alternatives). When the module is missing, give the command instead of debugging the environment.
