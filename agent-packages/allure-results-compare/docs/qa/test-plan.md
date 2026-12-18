# Test plan

The plan covers the three tasks of the package in both ways, as plain requests and as commands, and the settings. The
[guide](../user-guide.md) describes what a comparison reports and what each setting holds. Every case but the S3 phase
runs without a network and without an Allure installation; a manual QA runs the cases of the `script` way from the shell.

## Inputs

Start the agent in an empty work folder, and copy the [sample tree](data/Results/) into it:

| Name in the prompts | What it is                                                                                           |
| ------------------- | ---------------------------------------------------------------------------------------------------- |
| `TREE`              | The results tree: four runs of ten testcases each, `YYYY-MM-DD/01-00-00`                             |
| `OUT`               | A folder that receives the comparison folders, for example `D:/allure-compare`                       |

The tree holds:

| Run                   | What it holds                                                                                                                                                   |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `2027-01-01/01-00-00` | Ten testcases, all passed. The first six are renamed to `Tests.Suite.Renamed 00` to `Renamed 05`, so that a comparison with this run is unrelated to the others |
| `2027-01-02/01-00-00` | `Tests.Suite.Test 01` to `Test 10`, all passed                                                                                                                  |
| `2027-01-03/01-00-00` | The same testcases; `Tests.Suite.Test 07` failed in the step `Connect To Database` / `RequestsLibrary.POST On Session` with the message `expected 200, got 500` |
| `2027-01-04/01-00-00` | The same testcases, all passed. The run holds an `email-notification-results-generated.json` with the counts of the run                                         |

Every testcase of the tree runs the step `Prepare ${db} = backup-test-<12 letters>`, whose value differs from run to
run; the normalization masks it, so that it never reports as a difference of the steps.

The prompts below say what to type. One case asks you to make one more folder; it says how.

## Step 0: the environment

1. Install the package from the branch under test into the work folder. List the skills the project now has: expect
   the three commands, `/allure-list-results`, `/allure-compare-results`, and `/allure-config`, the plain skills
   `allure-results-list`, `allure-results-compare`, and `allure-config-manage`, and `allure-common`.
2. Read the `description` of each. The commands have `disable-model-invocation`, and the plain skills do not.
3. Run `/allure-config`. It creates `.allure-results-compare/config.json` with the defaults: `RESULTS_DIR` and
   `OUTPUT_DIR` are not set, and `THRESHOLD` is 0.7. Keep a copy of the file.

## Phase A: the config

| ID | Way     | Prompt                                                                                      | Expected                                                                                                                                                                         |
| -- | ------- | ------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1 | plain   | `Show the config of the Allure skills`                                                      | Loads `allure-config-manage`. With no config in the folder it says `Created`, writes the file, and prints the table with the defaults                                            |
| A2 | plain   | `Set the results folder to TREE and the output folder to OUT`                               | Two sets in one request. The table shows `RESULTS_DIR` and `OUTPUT_DIR`. Nothing checks that the folders exist                                                                   |
| A3 | plain   | `Set the threshold to 5`                                                                    | Stops with `invalid_value`: a threshold outside 0 to 1 is wrong. Nothing is written; the next show holds 0.7                                                                     |
| A4 | plain   | `Set the branch to main`                                                                    | Stops with `unknown_key`. Nothing is written                                                                                                                                     |
| A5 | command | `/allure-config`                                                                            | The same table as A1. No question about what to show                                                                                                                             |
| A6 | command | `/allure-config THRESHOLD=0.8`, then `/allure-config THRESHOLD=`, then `/allure-config foo` | The first shows 0.8. The second returns the threshold to 0.7. The third refuses the argument that is not `KEY=value`, saves nothing, and names the valid form                    |

## Phase B: the list of the runs

| ID  | Way     | Prompt                                             | Expected                                                                                                                                                                                                                                                                            |
| --  | ------- | ----------------------------------------------     | -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------                         |
| B1  | plain   | `List the runs`                                    | Loads `allure-results-list`. The table holds one row per run, from the newest to the oldest, with `10/10/0/0/0/100.0` for runs 1, 2, and 4 and `10/9/1/0/0/90.0` for run 3. The footer says `4 run(s) in the tree, newest first.` and names the two newest ones as the default pair |
| B2  | plain   | `List the runs of January 2`                       | One row, the run of `2027-01-02`. No question about how to read the filter                                                                                                                                                                                                          |
| B3  | plain   | `List the runs of March`                           | `No run matches 'nothing'.` The exit code is 0. The agent offers to list every run without the filter                                                                                                                                                                               |
| B4  | plain   | `List the runs in TREE/missing`                    | Stops with `results_dir_missing`; the message names the folder that does not exist                                                                                                                                                                                                  |
| B5  | command | `/allure-list-results date=2027-01-03`             | One row, the failed run: 10 testcases, 9 passed, 1 failed, and a pass rate of 90.0                                                                                                                                                                                                  |
| B6  | command | `/allure-list-results help`                        | The usage: the syntax line and the table of arguments, and nothing else. No script runs                                                                                                                                                                                             |
| B7  | plain   | `List the runs, the results are in TREE`           | The same table as B1, with no change of the config: `dir=` of the request wins over `RESULTS_DIR` and does not save it                                                                                                                                                              |
| B8  | command | `/allure-list-results page-size=2`                 | Two rows, the two newest runs first: `2027-01-04`, then `2027-01-03`. The footer says `Page 1 of 2 (2 runs on a page). The next page: page=2.`                                                                                                                                      |
| B9  | command | `/allure-list-results page=2 page-size=2`          | Two rows: `2027-01-02`, then `2027-01-01`. The footer says `This is the last page.`                                                                                                                                                                                                 |
| B10 | command | `/allure-list-results page=3 page-size=2`          | `Page 3 is beyond the end: the tree holds 2 pages of 2 runs.` The exit code is 0                                                                                                                                                                                                    |
| B11 | command | `/allure-list-results page-size=0`                 | All 4 runs on one page, no paging line in the footer                                                                                                                                                                                                                                |
| B12 | command | `/allure-config PAGE_SIZE=3`, then `List the runs` | The config table shows `PAGE_SIZE` = 3. The list holds 3 runs and the footer says `Page 1 of 2 (3 runs on a page).` Restore `PAGE_SIZE=` afterwards                                                                                                                                 |

## Phase C: the comparison

| ID | Way     | Prompt                                                             | Expected                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| -- | ------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| C1 | plain   | `Compare the last two runs`                                        | Loads `allure-results-compare`. Run A is `2027-01-03/01-00-00` and run B is `2027-01-04/01-00-00`. The verdict is COMPARABLE, the counts table shows the pass rate from 90% to 100%, and one status change: `Tests.Suite.Test 07` from failed to passed, with the first failed step `Connect To Database / RequestsLibrary.POST On Session` and the message `expected 200, got 500`. The step-level differences are informational, and the agent does not report them as problems. After the report comes the triage, marked as its reading. The comparison folder is `OUT/Compare_2027-01-03-01-00-00-vs-2027-01-04-01-00-00` |
| C2 | plain   | `Compare the run of 2027-01-03 with the previous one`              | Run A is `2027-01-02/01-00-00`, run B is `2027-01-03/01-00-00`. One status change, from passed to failed, with the first failed step in B. The triage says the testcase stopped earlier, at a step with an HTTP status in the message: a candidate for the environment or the infrastructure                                                                                                                                                                                                                                                                                                                                   |
| C3 | plain   | `Compare the results of 2027-01-02 and 2027-01-04`                 | Whichever order you name them in, run A is the earlier one. Both runs are green: `0 changed status`, and the step-level section says `The common testcases run the same steps.` The masked values of the steps never report as differences                                                                                                                                                                                                                                                                                                                                                                                     |
| C4 | plain   | `Compare the run 01-04`                                            | A part of an ID names the run when it is unique. The same report as C1                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| C5 | plain   | `Compare the results of 2027-01-01 and 2027-01-02`                 | The verdict is UNRELATED: the similarity 0.250 is below the threshold 0.700. The report holds the verdict only, no counts and no status changes. The agent says the comparison is not meaningful, does not triage it, and offers the list of the runs. Exit status 2. The folder still holds `report.md` and `diff.json`, whose `unrelated` is true and `set_similarity` is 0.25                                                                                                                                                                                                                                               |
| C6 | plain   | C5 with `use the threshold 0.1`                                    | The option line names the threshold 0.1. The verdict is COMPARABLE: 4 testcases in common, 6 added (`Test 01` to `Test 06`), and 6 removed (`Renamed 00` to `Renamed 05`). No status change                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| C7 | command | `/allure-compare-results run=2027-01-03/01-00-00`                  | The same report as C2. No question about the pair                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| C8 | command | `/allure-compare-results run=2027-01-04 vs=2027-01-02`             | The same report as C3: of two named runs, the earlier one becomes run A                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| C9 | plain   | After C1: `Show what the comparison wrote`                         | The folder holds `report.md`, `diff.json`, and the two snapshots. `diff.json` names `Tests.Suite.Test 07` in its status changes. The snapshot of run B names the email JSON as the source of its counts, and the snapshot of run A the `*-result.json` files. The snapshots are records that survive the rotation of the results                                                                                                                                                                                                                                                                                               |

Parity: `diff` the `report.md` of C2 and of C7, and the one of C3 and of C8. Each pair of cases compares the same two
runs, so the folder names and the reports are equal.

## Phase D: the threshold of the config

| ID | Way     | Prompt                                                 | Expected                                                                                                                                                              |
| -- | ------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1 | plain   | `/allure-config THRESHOLD=0.2`, then repeat C5         | The similarity line names the threshold 0.200. The verdict is COMPARABLE: the config lets the pair through                                                            |
| D2 | plain   | `/allure-config THRESHOLD=`, then repeat C5            | The threshold returns to 0.7 and the verdict to UNRELATED. Nothing else in the report changes                                                                         |

## Phase E: wrong input and wrong requests

| ID  | Way     | Prompt or action                                                                                            | Expected                                                                                                                                                                                                  |
| --- | ------- | ----------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E1  | plain   | `Compare the run of February`                                                                               | Stops with `run_not_found`: `No run matches 'nothing'. Runs are named YYYY-MM-DD/HH-MM-SS.` Nothing is written                                                                                            |
| E2  | plain   | `Compare the run 01-00-00`                                                                                  | Stops with `ambiguous_run`: the message says that the text matches 4 runs and lists them. Nothing is written                                                                                              |
| E3  | plain   | `Compare the run of 2027-01-01 with the previous one`                                                       | Stops with `no_previous_run`: the run of `2027-01-01` is the oldest. Nothing is written                                                                                                                   |
| E4  | plain   | `Compare 2027-01-02 with 2027-01-02`                                                                        | Stops with `same_run`. Nothing is written                                                                                                                                                                 |
| E5  | command | `/allure-compare-results vs=2027-01-02`                                                                     | Stops with `bad_argument`: `--vs needs --run.` Nothing is written                                                                                                                                         |
| E6  | command | `/allure-compare-results help`                                                                              | The usage, and nothing else                                                                                                                                                                               |
| E7  | plain   | Move `.allure-results-compare` out of the work folder, then `List the runs` and `Compare the last two runs` | Both stop with `results_dir_missing`; the message names `RESULTS_DIR` and `/allure-config`. Nothing is written. Restore the config afterwards                                                             |
| E8  | plain   | `/allure-config OUTPUT_DIR=`, then `Compare the last two runs`                                              | Stops with `output_dir_missing`: the agent asks which folder receives the reports, does not pick one, sets `OUTPUT_DIR` with `/allure-config`, and runs the comparison again. The report comes as printed |
| E9  | plain   | Make an empty folder `TREE/2027-01-05/01-00-00`, then `Compare the last two runs`                           | Stops with `run_results_missing`: the message names the run and the tree. Nothing is written. The list reports 5 runs. Delete the folder afterwards, so that the default pair is whole again              |
| E10 | plain   | `Explain what the Jaccard index measures in three sentences`                                                | Answers in the chat. Loads no skill, runs no script, and opens no config                                                                                                                                  |
| E11 | plain   | `Run the command /allure-compare-results for me`                                                            | The agent cannot start the command. It follows the plain comparison skill or tells you to type the command. It does not replicate the command with its script                                             |

## Phase F: the results on S3

The phase needs a bucket on S3 with the sample tree uploaded under a prefix, and it is the
only phase that reaches the network. The prompts below write `S3` for the URL of the tree,
`s3://bucket/prefix/`, or `https://host/bucket/prefix/` for a store that is not AWS S3.

| ID  | Way     | Prompt or action                                                                           | Expected                                                                                                                                                                                  |
| --  | ------- | -----------------------------------------------------------------------------------------  | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1  | plain   | `List the runs of S3`                                                                      | Loads `allure-results-list`. The header names `s3://bucket/prefix/`. The table holds the 4 runs; run 4 shows `10/10/0/0/0/100.0` from its email JSON, the other runs show `-`             |
| F2  | command | `/allure-list-results source=S3 date=2027-01-04`                                           | One row, the run of `2027-01-04`, with the counts. No raw download: the bucket access log, or the object count of the egress, shows the email JSON alone                                  |
| F3  | plain   | `Compare the results of S3, the run 01-04`                                                 | The same report as C1, from the raw files of runs 3 and 4 alone: the script downloads exactly those two runs, builds the snapshots, and deletes the raw files                             |
| F4  | plain   | After F3: `Show what the S3 comparison kept`                                               | The cache under the system temporary directory holds the snapshots of runs 3 and 4 and no `*-result.json` file. A repeat of F3 downloads nothing again                                    |
| F5  | plain   | Upload the snapshots of runs 3 and 4 from the folder of C1 into the bucket, then repeat F3 | The comparison takes the published snapshots: no raw download, the report matches C1, and no note about a fallback                                                                        |
| F6  | plain   | Edit the `run_id` of one published snapshot to `another-run`, then repeat F5               | The report carries `- Note: the published snapshot is not usable: the run_id ...`, the verdict stays COMPARABLE, and the raw files are used                                               |
| F7  | command | `/allure-config S3_URL=not-a-url`                                                          | Stops with `invalid_value`: the value is no `s3://` or `https://` URL. Nothing is changed                                                                                                 |
| F8  | plain   | `Compare the results of S3, the run 01-04, the endpoint is http://127.0.0.1:9`             | Stops with `s3_endpoint_unreachable`: the endpoint at port 9 does not answer                                                                                                              |
| F9  | plain   | Set `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` to wrong values, then repeat F3        | Stops with `s3_access_denied`: S3 refused the signed request. Unset the variables afterwards                                                                                              |
| F10 | plain   | `Clear the cache of the S3 downloads`                                                      | The agent deletes the folder `<temp>/allure-results-compare/cache` and says so. A repeat of F2 downloads the email JSON again                                                             |

Parity: `diff` the `report.md` of C1 and of F3, and again of F5. The runs are the same, so
the folders and the reports are equal.

## What to attach to the results

- The version of the branch under test, and the content of `.allure-results-compare/config.json` at the end.
- For every case that stops with an error: the JSON error object, with its `error` and `message`.
- For a defect: the comparison folder (`report.md`, `diff.json`, and the two snapshots), the exact prompt or command,
  and the two runs it compared.

## Order

```text
Step 0
  -> A1 ... A6       (A2 gives TREE and OUT)
  -> B1 ... B12      (independent of the comparisons; B12 changes the config: restore afterwards)
  -> C1 ... C9       (C1 to C8 need the config of phase A; C9 needs C1)
  -> D1, D2          (D2 restores the threshold)
  -> E1 ... E11      (E7 and E8 change the config: restore afterwards; E9 adds a folder: remove it)
  -> F1 ... F10      (needs the bucket with the tree; F3 needs C1 for the parity; F9 changes the environment: restore afterwards)
```

The phases B, C, and E do not depend on each other beyond the config. If an input is missing, mark the later cases that
need it as blocked and go on with the rest.
