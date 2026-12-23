# allure-results-compare user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/allure-results-compare
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

For OpenCode, use `--target opencode`:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/allure-results-compare
```

OpenCode 2.0.23 or later is required. APM writes the skills to `.agents/skills/` and the commands to
`.opencode/commands/`. Run `apm compile` once, so that the instruction of the package reaches `AGENTS.md`. OpenCode
reads the commands, the skills, and the config as they are, so it needs no restart; restart it only when a command
does not appear in the `/` menu.

You need Python 3.9 or later on the machine. The scripts use only its standard library.

## Set up the config

The skills need to know where the Allure results are and where a comparison writes its
folder.

1. Create `.allure-results-compare/config.json` in the folder in which you start your agent: type `/allure-config`,
   which writes the file, and fill in your values, or copy the example below.
2. Without the file, give the values in the request or the command, for example
   `/allure-list-results dir="C:/allure/Opensearch/Results"`. A comparison needs the config: it writes `OUTPUT_DIR`
   into it once you name the folder.

```json
{
  "RESULTS_DIR": "C:/allure/Opensearch/Results",
  "OUTPUT_DIR": "D:/allure-compare",
  "THRESHOLD": 0.7,
  "S3_URL": "s3://allure-results/Opensearch/"
}
```

| Key           | Holds                                                                                   | When it can stay empty                                     |
| ------------- | --------------------------------------------------------------------------------------- | --------------------------------------------------------   |
| `RESULTS_DIR` | The results tree, the folder with the runs `YYYY-MM-DD/HH-MM-SS`.                       | When every request gives `dir=`, or the tree is on S3.     |
| `OUTPUT_DIR`  | The folder that receives the snapshots and the reports of a comparison.                 | Until the first comparison; the agent asks.                |
| `THRESHOLD`   | The Jaccard similarity below which two testcase sets count as unrelated.                | It returns to 0.7.                                         |
| `S3_URL`      | The results tree on S3: `s3://bucket/prefix/` or `https://host/bucket/prefix/`.         | When every request gives `source=`, or the tree is local.  |
| `S3_ENDPOINT` | The endpoint of an S3-compatible store, such as MinIO.                                  | For AWS S3.                                                |
| `S3_REGION`   | The region of the bucket.                                                               | For `us-east-1`, or when the environment names the region. |
| `SOURCE`      | The current source of the runs: `local` or `s3`.                                        | When the config holds one source, or the request names it. |
| `PAGE_SIZE`   | The runs of one page of the list; 0 shows every run.                                    | It returns to 25.                                          |

The results tree holds one folder per run, `YYYY-MM-DD/HH-MM-SS`, and each run holds its
Allure results in `allure-results`, the `*-result.json` files. The email JSON of a run,
`email-notification-results-generated.json`, is read when it is there, and gives the
counts of the list faster; without it the script counts the result files.

The tree may also live on S3, in the same layout: the key prefix holds the run folders,
and each run holds its results in `allure-results/` under it. Name the source with
`S3_URL` in the config, or with `source=` in a request, or with `bucket=` and `prefix=`;
`endpoint=` and `region=` fill in the store that is not AWS S3. Both sources may sit in
the config at once, and `SOURCE` says which one is current: `local` or `s3`. When
`SOURCE` is empty, the one source the config holds is the current one; with both sources
and an empty `SOURCE` a script stops with `source_ambiguous`: name the source in the
request, or set `SOURCE` with `/allure-config`. An explicit `dir=` reads a
local tree even when the config names S3, and a source together with `dir=` is an error.

To set one key from the command, give it as `KEY=value`, with the value in double quotes
when it holds spaces:

```text
/allure-config RESULTS_DIR="C:/allure/Opensearch/Results"
/allure-config OUTPUT_DIR="D:/allure-compare"
```

The scripts need the credentials of the bucket. They read them from the environment, from
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` with the optional `AWS_SESSION_TOKEN`, or
from `.allure-results-compare/s3-credentials.json` next to the config, which holds the
same three under the keys `access_key`, `secret_key`, and `session_token`, or under the
same names the environment uses. Without any
credentials the requests go unsigned, which suits a public bucket. The scripts never print
credentials.

Every command of the package takes `help` as its only argument and prints its usage.

## List the runs

```text
/allure-list-results
/allure-list-results date=2026-12
/allure-list-results page=2
/allure-list-results source=s3://allure-results/Opensearch/
```

The table holds one row per run: the ID, the testcase counts, and the pass rate. The runs
come sorted from the newest to the oldest, one page at a time: 25 runs on a page by
default. `page=` picks the page, `page-size=` changes the size, `page-size=0` shows every
run, and `PAGE_SIZE` of the config holds the default size. The footer names the page and
the way to the next one. The two newest runs of the tree are the pair that a comparison
takes by default.

On S3 the counts of a page come from the published snapshot or the email JSON of that
page's runs alone, and they are fetched only after the page is picked: the raw
`*-result.json` files are never downloaded for a listing, and a run without either shows
`-`. The header names the source it listed.

## Compare two runs

```text
/allure-compare-results
/allure-compare-results run=2026-12-15
/allure-compare-results run=2026-12-14/01-30-28 vs=2026-12-15/01-27-18
/allure-compare-results run=2026-12-15 source=s3://allure-results/Opensearch/
```

Without arguments the command compares the two newest runs. With `run=` only, it compares
that run with the one before it. With `run=` and `vs=`, it compares the two, whichever
order you name them in: the earlier one becomes run A. `threshold=<number>` is the Jaccard
threshold of that comparison alone: the default comes from `THRESHOLD` of the config, else
0.7.

On S3 a run with a published `snapshot.json` compares by the snapshots alone, and no raw
file leaves the bucket. A run without one takes the raw files of that run alone, and the
published snapshot must name the run and hold the counts of its testcases: when it does
not, the report says so in a note, and the raw files are used.

The first comparison asks for the output folder: give an absolute path to an existing or a
creatable folder, and the agent sets `OUTPUT_DIR` with `/allure-config` and runs the
comparison again. Every later comparison writes its folder there without asking.

The report holds the verdict, the deltas of the counts, the testcases added and removed,
the testcases that changed their status with their first failed step and its message, and
the step-level differences. After the report, the agent reads the failures: it groups the
testcases that share a cause, and separates a persistent problem from an environment
error. What the agent reports beyond the facts of the report is marked as its reading.

### The verdict

The comparison measures how much the two testcase sets overlap, as the Jaccard index: the
testcases of both runs, divided by the testcases of either. Below `THRESHOLD` the report
says `UNRELATED`: the runs hold too different testcase sets, as when the scope changed or
the wrong folder was compared, and the rest of the report would be noise. Raise the
threshold when the comparison stops a pair that you know belongs together, and lower it
when it lets a pair through that you know does not.

Above the threshold the report says `COMPARABLE`. Its step-level differences are
informational: the step names hide the values that differ from run to run, and a branch
that the state of the environment takes shows up as a difference without the test having
changed. The agent doesn't report them as problems unless you ask.

## The folders of a comparison

Each comparison writes one folder into `OUTPUT_DIR`, named after the two runs, the earlier
one first:

```text
D:/allure-compare/Compare_2026-12-14-01-30-28-vs-2026-12-15-01-27-18/
├── report.md                            the report, as the script prints it
├── diff.json                            the differences, for the agent and for scripts
├── snapshot_2026-12-14-01-30-28.json    the snapshot of run A
└── snapshot_2026-12-15-01-27-18.json    the snapshot of run B
```

The snapshots hold the testcase set of each run with its statuses and steps, so a folder
is a record of the comparison that survives the rotation of the results. A comparison
never writes into the results tree, and reads no Allure report. The format of a snapshot
is a contract for the tools that publish it:
[the snapshot format](snapshot-format.md).

## The cache of S3 runs

The files that the scripts take from S3 stay in a cache under the system temporary
directory, `<temp>/allure-results-compare/cache/`, one folder per source, with a
`source.txt` that names the source. A run in the cache holds its snapshot and its email
JSON: the raw `*-result.json` files of a run are deleted as soon as its snapshot is built,
and the snapshots stay, so a second comparison of the same runs downloads nothing. The
cache holds only small files and grows slowly. When you want it empty, ask the agent to
clear it: it deletes the cache folder and says so.

## Errors

The scripts report an error as one JSON object on stderr, with exit status 1. The
progress of a run goes to stderr as well, and the error is its last line. The agent
reports the `message` and the remedy.

| Error                     | When                                                                                                          | Remedy                                                                                                        |
| ------------------------  | --------------------------------------------------------------------------------                              | ------------------------------------------------------------------------------                                |
| `config_missing`          | There is no `.allure-results-compare/config.json` from the working directory up.                              | Run `/allure-config`, or give `dir=`.                                                                         |
| `config_unreadable`       | The config holds no JSON object, or cannot be read.                                                           | Fix or recreate the config with `/allure-config`.                                                             |
| `config_unwritable`       | The config cannot be written.                                                                                 | Check the permissions of the folder.                                                                          |
| `results_dir_missing`     | `RESULTS_DIR` is empty, or the folder does not exist.                                                         | Set it with `/allure-config`, or give `dir=`.                                                                 |
| `output_dir_missing`      | `OUTPUT_DIR` is empty and no `output=` was given.                                                             | Name the folder to the agent; it sets it with `/allure-config`.                                               |
| `output_dir_unwritable`   | The output folder cannot be created or written.                                                               | Check the permissions, or set another folder.                                                                 |
| `run_not_found`           | No run matches the ID or the part of an ID.                                                                   | List the runs with `/allure-list-results`, and give the full ID.                                              |
| `ambiguous_run`           | The text matches several runs.                                                                                | Give the full ID, `YYYY-MM-DD/HH-MM-SS`.                                                                      |
| `no_previous_run`         | `run=` names the oldest run, and there is none before it.                                                     | Give `vs=` with another run.                                                                                  |
| `run_results_missing`     | The run holds no `*-result.json` files.                                                                       | Check that the run finished and the results are in `allure-results`.                                          |
| `same_run`                | `run=` and `vs=` name the same run.                                                                           | Give two different runs.                                                                                      |
| `bad_argument`            | The command line is wrong, for example `vs=` without `run=`.                                                  | Correct the command.                                                                                          |
| `unknown_key`             | `/allure-config` was given a key that the config doesn't hold.                                                | Use `RESULTS_DIR`, `OUTPUT_DIR`, `THRESHOLD`, `S3_URL`, `S3_ENDPOINT`, `S3_REGION`, `SOURCE`, or `PAGE_SIZE`. |
| `invalid_value`           | A value is wrong, for example a `THRESHOLD` outside 0 to 1, or an `S3_URL` that is no URL.                    | Correct the value. Nothing was changed.                                                                       |
| `source_ambiguous`        | The config holds both `RESULTS_DIR` and `S3_URL`, and neither the request nor `SOURCE` names the current one. | Say which source to read, or set `SOURCE=local` or `SOURCE=s3` with `/allure-config`.                         |
| `s3_bad_source`           | The source is not a URL the scripts read, or a local folder was given together with a source.                 | Correct `source=`, or the `S3_URL` of the config.                                                             |
| `s3_endpoint_unreachable` | The endpoint did not answer, or answered without the listing of S3.                                           | Check the URL, the endpoint, and the network.                                                                 |
| `s3_access_denied`        | S3 refused the request.                                                                                       | Check the credentials of the bucket.                                                                          |
| `s3_not_found`            | S3 has no such bucket, prefix, key, or run.                                                                   | Check the source, and list the runs.                                                                          |
| `s3_too_many_pages`       | The listing of the source holds more than 500 pages of keys.                                                  | Narrow the prefix of the source.                                                                              |
| `cache_unwritable`        | The cache under the system temporary directory cannot be used.                                                | Check the free space and the permissions of the temp folder.                                                  |

## Check the package

```bash
python agent-packages/allure-results-compare/tests/selftest.py
```

The self-test writes a synthetic results tree into a temporary folder and runs the scripts
against it, checks the S3 source against a fake S3 endpoint, and compares the command files
of `.apm/prompts/` with the command skills. It does not touch your
results and does not need Allure.
