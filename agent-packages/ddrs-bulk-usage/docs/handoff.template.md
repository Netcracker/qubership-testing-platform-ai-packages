<!-- markdownlint-disable MD022 MD031 MD055 MD056 -->

# DDRS bulk compose handoff

Generated: {{timestamp}}

## Summary

{{summary}}

## Artifacts (sandbox)

| File | Promote to (canonical) |
|------|-------------------------|
{{artifact_rows}}

## Validate (sandbox)

```bash
python tools/ddrs/ddrs.pyz validate ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx
```

## Optional run

```bash
python tools/ddrs/ddrs.pyz run ddrs-bulk-usage/tests-ddrs/input/<workbook>.xlsx \
  --env environment-configuration/environment-configuration-template-hardcode.json --dry-run
```

## Promote

Copy approved paths from `ddrs-bulk-usage/tests-ddrs/` into `tests-ddrs/`.
