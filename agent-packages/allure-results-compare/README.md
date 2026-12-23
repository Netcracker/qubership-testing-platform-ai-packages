# allure-results-compare

Skills that work with the Allure results of test runs: they list the runs of a results
tree and compare the results of two runs. The results tree is a local folder, or a prefix
on S3. One skill lists the runs of the tree, newest first, one page at a time, with its
testcase counts and pass rate. A second compares the results of two
runs — by default the two newest ones — and reports what changed: the testcases added and
removed, the testcases that changed their status with their first failed step and its
message, the deltas of the counts, and the step-level differences. A third shows and
changes the settings of the package. After a comparison, the agent reads the failures and
groups them by their cause, as its skill describes.

To install the package and run the skills, follow the [user guide](docs/user-guide.md).

## Skills

A task has a plain-language skill, which the agent picks from an ordinary request, and a
command, which the agent runs only when you type its name. The command is a frontend for
the skill with formal arguments.

| Plain-language skill                                                     | The command it serves      | Purpose                                                                  |
| ------------------------------------------------------------------------ | -------------------------- | ------------------------------------------------------------------------ |
| [allure-results-list](.apm/skills/allure-results-list/SKILL.md)          | `/allure-list-results`     | Lists the runs of the results tree, with their counts and pass rate      |
| [allure-results-compare](.apm/skills/allure-results-compare/SKILL.md)    | `/allure-compare-results`  | Compares the results of two runs and reports the differences             |
| [allure-config-manage](.apm/skills/allure-config-manage/SKILL.md)        | `/allure-config`           | Shows and changes the config of the package, and creates it              |
| [allure-common](.apm/skills/allure-common/SKILL.md)                      |                            | Shared script code. Not a task; the agent never invokes it               |

The package instruction
[allure-results-compare](.apm/instructions/allure-results-compare.instructions.md) applies
to a plain request: the agent takes the answer from the script, shows it as printed, and
does not parse Allure files itself.

## OpenCode

OpenCode shows commands in its `/` menu but not skills, so the package ships one command file beside each command
skill, in its own `.apm/prompts/`. APM writes the skills to `.agents/skills/` and the commands to
`.opencode/commands/`, and `/allure-list-results` there loads the command skill of that name and follows it, as in
Claude Code. OpenCode 2.0.23 or later is required: versions before it ignore the metadata of the command skills, so
the model can start a command skill on its own. On a harness whose skills already appear as commands, such as Claude
Code, the command file adds nothing: the skill already appears in the `/` menu under the same name.

## What a comparison holds

The comparison measures the similarity of the two testcase sets with the Jaccard index.
Below `THRESHOLD` the sets are too different: the report says `UNRELATED`, the comparison
is not meaningful, and the script exits with status 2. Above it, the report says
`COMPARABLE` and holds the differences. The step names of the report are normalized:
values that differ from run to run are masked, so a comparison of two green runs shows
only what the test itself changed.

Each comparison writes its folder into `OUTPUT_DIR`, named after the two runs, the earlier
one first:

```text
<OUTPUT_DIR>/Compare_2026-12-14-01-30-28-vs-2026-12-15-01-27-18/
├── report.md                            the report, as the script prints it
├── diff.json                            the differences, for the agent and for scripts
├── snapshot_2026-12-14-01-30-28.json    the snapshot of run A
└── snapshot_2026-12-15-01-27-18.json    the snapshot of run B
```

A snapshot holds the testcase set of the run, keyed by the `fullName` of each testcase,
with its status, duration, and normalized steps, and the first failed step of a testcase
with its message. On S3 a snapshot also names its source. A comparison reads no Allure
report and needs no Allure installation. The format of a snapshot is a contract for the
tools that publish it, with a golden vector to check an implementation against:
[the snapshot format](docs/snapshot-format.md).

## Settings

The package keeps its settings in one file, `.allure-results-compare/config.json`, in the
folder in which the package is installed. A script looks for it from the working directory
up. `/allure-config` creates the file when there is none.

```json
{
  "RESULTS_DIR": "C:/allure/Opensearch/Results",
  "OUTPUT_DIR": "D:/allure-compare",
  "THRESHOLD": 0.7,
  "S3_URL": "s3://allure-results/Opensearch/"
}
```

| Key           | Holds                                                                                    |
| ------------- | ---------------------------------------------------------------------------------------- |
| `RESULTS_DIR` | The results tree: the folder with the runs `YYYY-MM-DD/HH-MM-SS`.                        |
| `OUTPUT_DIR`  | The folder that receives the snapshots and the reports of a comparison.                  |
| `THRESHOLD`   | The Jaccard similarity below which two testcase sets count as unrelated. Default: 0.7.   |
| `S3_URL`      | The results tree on S3: `s3://bucket/prefix/` or `https://host/bucket/prefix/`.          |
| `S3_ENDPOINT` | The endpoint of an S3-compatible store. Default: AWS S3.                                 |
| `S3_REGION`   | The region of the bucket. Default: the environment, else `us-east-1`.                    |
| `SOURCE`      | The current source of the runs: `local` or `s3`. Empty: the one source the config holds. |
| `PAGE_SIZE`   | The runs of one page of the list; 0 shows every run. Default: 25.                        |
| `PAGE_SIZE`   | The runs of one page of the list; 0 shows every run. Default: 25.                        |

The scripts read the results tree from `RESULTS_DIR`, or from `--dir` of the command, or
from S3: the `S3_` keys of the config, or the `source=`, `bucket=`, `prefix=`, `endpoint=`,
and `region=` of a command. An explicit `--dir` reads a local tree even when the config
names S3. When `OUTPUT_DIR` is not set, a comparison fails with `output_dir_missing`: the
agent asks you for the folder, sets it with `/allure-config`, and runs the comparison
again. The output stays apart from the source either way, because the results are most
often on a remote service and the folder of a comparison travels with neither.

The scripts need the credentials of the bucket: from the environment, from
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` with the optional `AWS_SESSION_TOKEN`, or
from `.allure-results-compare/s3-credentials.json` next to the config; without any, the
requests go unsigned, which suits a public bucket. On S3 the list command counts each run
from its published snapshot or its email JSON alone, and downloads no raw result file for
it. The compare command takes the published `snapshot.json` of a run when it passes the
check, else the raw files of that run, and deletes them once the snapshot is built. The
downloads land in a cache under the system temporary directory, one folder per source;
the raw files of a run live there seconds, and the user clears the cache on request.

## Check the package

```bash
python agent-packages/allure-results-compare/tests/selftest.py
```

The self-test writes a synthetic results tree into a temporary folder, runs the scripts
against it, and checks the list of the runs, the creation and the change of the config,
the comparison of identical runs, the report of one failed testcase with its failed step,
the rejection of unrelated testcase sets, the contents of the comparison folder, and the
errors: a missing output folder, an unknown run, and a run that matches several. The self-test checks
the S3 source against a fake S3 endpoint: the signing, the paging of the listing, the
cache, and the published snapshot. A module of its own compares the command files of
`.apm/prompts/` with the command skills of the package. The self-test does not test how the
agent reads a request.
