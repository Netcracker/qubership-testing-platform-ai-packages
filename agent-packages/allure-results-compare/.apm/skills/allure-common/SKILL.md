---
name: allure-common
description: Shared script code of the allure-results-compare skills: the config, the runs, and the snapshot of a run. Not a task; the agent never invokes it.
user-invocable: false
---

# Shared code of the allure-results-compare skills

The scripts of the other skills of this package import `scripts/allure_common.py`,
`scripts/run_snapshot.py`, and `scripts/s3_source.py`. They have no task of their own, so
the agent doesn't run them.

## What allure_common.py holds

| Part                 | Holds                                                                                                                       |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `find_config`        | `.allure-results-compare/config.json`, found from the working directory up.                                                 |
| `find_in_config_dir` | A file of the config folder, such as the credentials file, found the same way.                                              |
| `discover_runs`      | The run IDs `YYYY-MM-DD/HH-MM-SS` of the results tree, sorted from the oldest to the newest.                                |
| `resolve_run`        | The one run that a spec names: the ID, or a text that one ID contains. Several matches are an error.                        |
| `results_of_run`     | The folder of the `*-result.json` files of a run: `YYYY-MM-DD/HH-MM-SS/allure-results`, or the run folder itself.           |
| `output_dir`         | The output folder, created when missing, or the error that says to ask the user for the folder.                             |

## What run_snapshot.py holds

`build_snapshot` turns the Allure results of one run into a snapshot: the run ID, the
counts, and one entry per testcase, keyed by its `fullName`, with the status, the duration,
the tree of the steps with normalized names, and the first failed step with its message.
`normalize_step_name` masks every long random token as `{id}` and every run of digits as
`#`, so that a value that differs from run to run does not show up as a difference of the
steps. `read_aggregate` takes the counts from the email JSON of the run when it is there,
and `compute_aggregate` counts the `*-result.json` files. `read_published_snapshot` checks
the published snapshot of a run, and `snapshot_of_s3_run` returns the snapshot of a run of
the S3 source: the published one when it passes the check, else the raw files, built,
cached, and pruned of the raw files.

## What s3_source.py holds

`s3_source.py` reads a results tree on S3. `resolve_source` and `resolved_runs` take the
source from the options of the script and the config, and give back the source and its
runs. `list_keys` and `discover_runs` list the tree page by page with ListObjectsV2,
signed with AWS Signature Version 4 (`Signer`), with the credentials from the environment
or from `s3-credentials.json`, or unsigned. `materialize_run` downloads one run into the
cache under the system temporary directory, in the layout of a local results tree: the
published snapshot and the email JSON when the run holds a snapshot, else the raw files
of that run. `write_cache_snapshot` and `prune_raw_files` keep the cache to the snapshots.

## Output

A script prints its result on stdout in Markdown. An error is one JSON object on stderr,
`{"ok": false, "error": "<code>", "message": "<text>"}`, with exit status 1. The config
holds no secret, and the scripts print no token and no credential.
