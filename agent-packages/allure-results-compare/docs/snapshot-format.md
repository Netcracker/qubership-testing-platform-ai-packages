# The snapshot format: run-snapshot/v1

A snapshot is the canonical form of one run of Allure results: the counts of the run, and
one entry per testcase, with its status and its steps. The package allure-results-compare
compares two runs by their snapshots alone, and on S3 it prefers the snapshot that the
runner published with the results: a run that carries a published snapshot downloads no
raw result file for a comparison. This page is the contract for the tools that publish
that snapshot, the runners of the platform above all. The decision to prefer the
published snapshot is [ADR 0001](adr/0001-s3-results-source.md).

A runner builds its snapshots with its own implementation, and it cannot call the scripts
of this package. The format contract and the golden vector of this page are what keeps
the implementations in agreement: the package checks every published snapshot before it
uses it, and an implementation that follows this page and matches the golden vector
produces snapshots that the check accepts.

## Where the snapshot goes

The snapshot of a run goes into the folder of its results, on S3 and in a local tree
alike:

```text
<tree>/2026-12-15/01-27-18/allure-results/snapshot.json
```

It sits next to the `*-result.json` files and to `email-notification-results-generated.json`.
The name `snapshot.json` does not end in `-result.json`, so the raw-file glob of the
package never takes it for a result.

## The fields

| Field          | Holds                                                                                        | Rules                                                                                      |
| -------------  | -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `schema`       | The version of the format.                                                                   | Exactly `run-snapshot/v1`. Another value is refused.                                       |
| `run_id`       | The run that the snapshot describes.                                                         | The folder of the run, `YYYY-MM-DD/HH-MM-SS`. It must name the run the snapshot sits in.   |
| `aggregate`    | The counts of the run.                                                                       | See the aggregate table below.                                                             |
| `testcases`    | One entry per testcase, keyed by its `fullName`.                                             | See the entry table below.                                                                 |
| `source`       | Where the results live, for example `s3://results-bucket/QA/`.                               | Optional. The package writes it into its own snapshots.                                    |
| `generated_at` | When the snapshot was built.                                                                 | Optional. The check of the package does not read it.                                       |
| `source_dir`   | The folder the package built the snapshot from.                                              | Optional, and written by the package only. A published snapshot may leave it out.          |

## The testcases

The key of an entry is the `fullName` of the result, else its `name`, else `<unnamed>`.
Two results that share a key hold one entry: the later one wins, in the order of the
sorted file names. The `total` of the aggregate counts the results, and the testcases
hold unique keys, so the total can exceed the number of entries but never falls behind
it.

| Entry field            | Holds                                                                                                                      |
| ---------------------  | -----------------------------------------------------------------------------------------                                  |
| `name`                 | The display name of the result, as the runner wrote it.                                                                    |
| `status`               | The status of the result: `passed`, `failed`, `broken`, `skipped`, or what the runner wrote; `unknown` when there is none. |
| `duration_ms`          | `stop` minus `start` of the result, in milliseconds; `null` when either is not an integer.                                 |
| `steps`                | The tree of the steps, compact. See below.                                                                                 |
| `first_failed_step`    | The path of the first failed step, outermost first, as a list of names.                                                    |
| `first_failed_message` | The message of that step, cut to 400 characters.                                                                           |

The first failed step is searched in the steps of the result only: a `statusDetails` of
the result itself, outside the steps, does not become a `first_failed_message`. The names
in `first_failed_step` are the raw names, not the normalized ones.

## The steps

Each step is an object with three fields, and the children of a step are the same:

```json
{"n": "Connect To Database backup-test-{id}", "s": "passed", "c": []}
```

| Field | Holds                                                                                      |
| ----- | ------------------------------------------------------------------------------------------ |
| `n`   | The name of the step, normalized.                                                          |
| `s`   | The status of the step, as the result holds it.                                            |
| `c`   | The children of the step, possibly empty. A result without steps holds an empty list.      |

## The name normalization

The normalized name hides the values that differ from run to run, so that a comparison of
two green runs reports only what the test itself changed:

1. Every word of `a-z`, `0-9` alone, 12 characters or longer, becomes `{id}`: a random
   token, a build id, a session id.
2. Then every run of digits becomes `#`: a counter, a date, a row number.
3. An empty name or a missing name becomes `<unnamed>`.

The order matters: the long tokens are masked first, and the digits of what remains are
masked after. `backup-test-a1b2c3d4e5f6` becomes `backup-test-{id}`, and
`Execute Query 42 of 2027-01-05` becomes `Execute Query # of #-#-#`.

## The aggregate

| Field       | Holds                                                                                          |
| ----------  | --------------------------------------------------------------------------------------------   |
| `total`     | The number of the results of the run.                                                          |
| `passed`    | The number of the results of the status `passed`.                                              |
| `failed`    | The number of the results of the status `failed`.                                              |
| `broken`    | The number of the results of the status `broken`.                                              |
| `skipped`   | The number of the results of the status `skipped`.                                             |
| `pass_rate` | The share of the passed results, out of 100, rounded to two decimals.                          |
| `source`    | Where the counts come from, for example `email-notification-results-generated.json`. Optional. |

## What the package checks

The package reads `snapshot.json` of a run and checks it before it uses it:

| Check                                                             | Refusal reason the report names                              |
| ----------------------------------------------------------------  | ------------------------------------------------------------ |
| `schema` is `run-snapshot/v1`                                     | `the schema is ...`                                          |
| `run_id` names the run the snapshot sits in                       | `the run_id ... does not name the run ...`                   |
| `testcases` is an object                                          | `the testcases of the published snapshot are missing`        |
| the `total` of the aggregate is not below the number of testcases | `the aggregate ... counts fewer testcases than it holds`     |

A snapshot that fails the check is not used: the comparison falls back to the raw files
of that run, builds the snapshot itself, writes it into the cache in the place of the
published one, and tells the user in a note of the report. The same holds for a snapshot
that cannot be read.

## The golden vector

The fixture of the vector is `docs/qa/data/Snapshot/Results/2027-01-05/06-00-00/allure-results`:
four results, one per status, with a nested step tree, a long token and digits in the
names, and a failure message longer than 400 characters, plus the email JSON of the run.
The golden file is `docs/qa/data/Snapshot/snapshot.json`, the snapshot of that run
without `generated_at` and `source_dir`, which the check does not read.

An implementation checks itself in two steps:

1. Build the snapshot of the fixture, and compare it with the golden file, ignoring
   `generated_at` and `source_dir`. The entries, the normalization, and the truncation
   must match exactly.
2. Copy the golden file next to the fixture as `snapshot.json`, and run the check of the
   package on it for the run `2027-01-05/06-00-00`: it must accept the snapshot.

The self-test of the package pins both steps in `tests/selftest_golden.py`.
