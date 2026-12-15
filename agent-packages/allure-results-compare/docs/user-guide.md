# allure-results-compare user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/allure-results-compare
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

For OpenCode, install
[allure-results-compare-opencode](../../allure-results-compare-opencode/docs/user-guide.md) instead: it brings this
package and the commands for the `/` menu of OpenCode.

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
  "THRESHOLD": 0.7
}
```

| Key           | Holds                                                                                  | When it can stay empty                        |
| ------------- | --------------------------------------------------------------------------------------- | --------------------------------------------- |
| `RESULTS_DIR` | The results tree, the folder with the runs `YYYY-MM-DD/HH-MM-SS`.                        | When every request gives `dir=`.              |
| `OUTPUT_DIR`  | The folder that receives the snapshots and the reports of a comparison.                  | Until the first comparison; the agent asks.   |
| `THRESHOLD`   | The Jaccard similarity below which two testcase sets count as unrelated.                 | It returns to 0.7.                            |

The results tree holds one folder per run, `YYYY-MM-DD/HH-MM-SS`, and each run holds its
Allure results in `allure-results`, the `*-result.json` files. The email JSON of a run,
`email-notification-results-generated.json`, is read when it is there, and gives the
counts of the list faster; without it the script counts the result files.

## List the runs

```text
/allure-list-results
/allure-list-results date=2026-12
```

The table holds one row per run: the id, the testcase counts, and the pass rate. The runs
come sorted from the oldest to the newest. The two newest ones are the pair that a
comparison takes by default.

## Compare two runs

```text
/allure-compare-results
/allure-compare-results run=2026-12-15
/allure-compare-results run=2026-12-14/01-30-28 vs=2026-12-15/01-27-18
```

Without arguments the command compares the two newest runs. With `run=` only, it compares
that run with the one before it. With `run=` and `vs=`, it compares the two, whichever
order you name them in: the earlier one becomes run A.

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
never writes into the results tree, and reads no Allure report.

## Errors

The scripts report an error as one JSON object on stderr, with exit status 1. The agent
reports the `message` and the remedy.

| Error                    | When                                                                            | Remedy                                                                        |
| ------------------------ | -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `config_missing`         | There is no `.allure-results-compare/config.json` from the working directory up.  | Run `/allure-config`, or give `dir=`.                                          |
| `config_unreadable`      | The config holds no JSON object, or cannot be read.                               | Fix or recreate the config with `/allure-config`.                              |
| `config_unwritable`      | The config cannot be written.                                                    | Check the permissions of the folder.                                           |
| `results_dir_missing`    | `RESULTS_DIR` is empty, or the folder does not exist.                             | Set it with `/allure-config`, or give `dir=`.                                  |
| `output_dir_missing`     | `OUTPUT_DIR` is empty and no `output=` was given.                                 | Name the folder to the agent; it sets it with `/allure-config`.                 |
| `output_dir_unwritable`  | The output folder cannot be created or written.                                   | Check the permissions, or set another folder.                                  |
| `run_not_found`          | No run matches the id or the part of an id.                                       | List the runs with `/allure-list-results`, and give the full id.                |
| `ambiguous_run`          | The text matches several runs.                                                   | Give the full id, `YYYY-MM-DD/HH-MM-SS`.                                       |
| `no_previous_run`        | `run=` names the oldest run, and there is none before it.                         | Give `vs=` with another run.                                                   |
| `run_results_missing`    | The run holds no `*-result.json` files.                                           | Check that the run finished and the results are in `allure-results`.            |
| `same_run`               | `run=` and `vs=` name the same run.                                              | Give two different runs.                                                       |
| `bad_argument`           | The command line is wrong, for example `vs=` without `run=`.                      | Correct the command.                                                           |
| `unknown_key`            | `/allure-config` was given a key that the config doesn't hold.                    | Use `RESULTS_DIR`, `OUTPUT_DIR`, or `THRESHOLD`.                                |
| `invalid_value`          | A value is wrong, for example a `THRESHOLD` outside 0 to 1.                       | Correct the value. Nothing was changed.                                        |

## Check the package

```bash
python agent-packages/allure-results-compare/tests/selftest.py
```

The self-test writes a synthetic results tree into a temporary folder and runs the scripts
against it. It does not touch your results and does not need Allure.
