---
description: Rules for the allure-results-compare skills when a request about the runs of Allure results, their differences, or the config comes in plain language and not as a command.
applyTo: "**/*"
---

# Allure results compare rules

These rules hold when the user asks about the runs of Allure results or their differences,
in plain language ("list the runs", "which runs are there", "compare the last two runs",
"what changed since the previous run", "compare the results of 2026-12-14 and
2026-12-15") and an `allure-*` skill applies. A command such as `/allure-compare-results`
carries the user's explicit arguments and follows its own page.

- **Use the script.** Take the list of runs and the comparison from the skill's script.
  Don't parse Allure results or Allure reports yourself, and don't answer from files you
  happen to have open.
- **A slow run is announced.** A script that reads S3 takes up to a minute to list a
  tree, and a minute or two to compare two runs. Before you run one, tell the user what
  it will do and how long it takes, and name the source: S3 when the config holds
  `S3_URL` and the request names no local folder, the local tree otherwise. The progress
  lines the script prints on stderr are for the log; the user sees your announcement,
  and then the result.
- **The output folder comes from the user.** A comparison writes its snapshots and reports
  into `OUTPUT_DIR`. When the config does not hold it, ask the user for the folder, set it
  with allure-config-manage, and run the comparison again. Don't pick a folder yourself.
- **Show the output as printed.** The list of runs and the report of a comparison go to
  the user as the script prints them: don't reorder, shorten, or complete them. Your
  reading of the failures comes after the report, as allure-results-compare describes.
- **Respect the verdict.** When the report says `UNRELATED`, the testcase sets differ too
  much and the comparison is not meaningful: say so, name the similarity and the
  threshold, and don't triage. When it says `COMPARABLE`, triage the status changes from
  the facts of the report, and mark what you report beyond them as your reading.
- **The steps differ between green runs.** The step-level differences of the report are
  informational: values that differ from run to run and branches that the environment
  takes show up there. Don't report them as problems unless the user asks.
- **The results may be on S3.** When the request names a bucket, an S3 URL, or the results
  on S3, give the source to the script: `source=`, or `bucket=` with `prefix=`. Don't
  download or read Allure files from S3 yourself, and don't copy runs to a local folder for
  the scripts. When the config holds both `RESULTS_DIR` and `S3_URL` and the request names
  neither, the scripts refuse to pick: ask the user which source to read, and offer to
  empty one of the keys with allure-config-manage. The scripts hold what they download in
  a cache under the system temporary
  directory, and clear nothing on their own: when the user asks to clear the cache, delete
  the folder `<temp>/allure-results-compare/cache` and say so.
- **The config goes through its script.** Show and change `.allure-results-compare/
  config.json` with allure-config-manage, and change only what the user asked to change.
