---
description: Patch subscriber MSISDN/IMSI/account in composed bulk input xlsx (subscriber-bindings.json).
---

# DDRS apply subscribers

Replace stale **CALLING NUMBER**, **IMSI**, and **ACCOUNT NUMBER** in sandbox bulk input workbooks after customer recreate — without re-running
compose from the rate plan.

Read and follow the deployed **ddrs-apply-subscribers** skill of this package. You run `python -m ddrs_compose apply-subscribers`; the user edits bindings via
chat or the JSON file.

## How to use (user)

```text
/ddrs-apply-subscribers
/ddrs-apply-subscribers international-voice.xlsx
/ddrs-apply-subscribers all books
/ddrs-apply-subscribers MSISDN 1005… IMSI 00101… account 2001… for sms-usages.xlsx
```

Bindings file: `ddrs-bulk-usage/tests-ddrs/design/subscriber-bindings.json`.

## Safety

- Dry-run first when numbers are new.

- Optional `--persist-plan` only when the user expects a later re-compose with the same subscriber.
