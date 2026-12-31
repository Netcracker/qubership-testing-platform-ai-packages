---
description: Validate, dry-run, and run a DDRS bulk workbook locally (ddrs.pyz + Seagull).
---

# DDRS run bulk workbook

Validate, dry-run, and optionally run a DDRS bulk workbook locally via `tools/ddrs/ddrs.pyz` and Seagull.

Read and follow the deployed **ddrs-run-bulk-workbook** skill of this package. Do **not** give the user raw command lines as the primary interface — you run
validate/dry-run/run after confirmation.

## How to use (user)

```text
/ddrs-run-bulk-workbook
/ddrs-run-bulk-workbook international-voice.xlsx
/ddrs-run-bulk-workbook sandbox international-voice.xlsx
/ddrs-run-bulk-workbook dry-run only
```

Default workbook path after compose: `ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx`. After promote: `tests-ddrs/input/<workbook>.xlsx`.

## Safety

- Always **validate** then **dry-run** before a real OCS run.

- Confirm workbook, environment file, and Seagull path with the user before the real run.

- Never log secrets from the env JSON.
