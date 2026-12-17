# Test plan

The plan covers the two tasks of the package in both ways, as plain requests and as commands, and the settings. The
[guide](../user-guide.md) describes what a comparison writes and what each setting holds. Every case runs without a
network and without an Allure installation; a manual QA runs the cases of the `script` way from the shell.

## Inputs

Start the agent in an empty work folder, and copy the [sample data](data/) into it:

| Name in the prompts      | What it is                                                                                               |
| ------------------------ | -------------------------------------------------------------------------------------------------------- |
| `work/users.json`        | A JSON object with an array of three users, keyed by `id`                                                |
| `work/users-new.json`    | The same users reordered, the name of user BB changed to `Brown`, and a user DD added                    |
| `work/deploy.xml`        | A deployment with three services, keyed by the `name` attribute                                          |
| `work/deploy-new.xml`    | The services reordered, `api` scaled from 2 to 3 replicas, `worker` removed, and `db` added              |
| `work/exports.csv`       | Three rows keyed by the `id` column                                                                      |
| `work/exports-new.csv`   | Row 1 removed, the status of row 3 changed from `failed` to `ok`, row 4 added, and the rows reordered    |
| `work/run.log`           | A log of four lines                                                                                      |
| `work/run-new.log`       | The same log with extra indentation on line 2, port `8080` changed to `8081` on line 4, and line 5 added |
| `work/broken.json`       | A JSON file with a missing brace                                                                         |
| `OUT`                    | A folder that receives the comparison folders, for example `D:/compares`                                 |

The prompts below say what to type. Two cases ask you to make one more file; they say how.

## Step 0: the environment

1. Install the package from the branch under test into the work folder. List the skills the project now has: expect
   the two commands, `/diff-compare-files` and `/diff-config`, the plain skills `diff-files-compare`,
   `diff-config-manage`, and `diff-common`, and nothing else. The plain skill and its command name the same pair of
   files in opposite orders; that is the naming of the package.
2. Read the `description` of each. The commands have `disable-model-invocation`, and the plain skills do not.
3. Run `/diff-config`. It creates `.file-compare/config.json` with the defaults: `OUTPUT_DIR` is not set, the array
   mode is `ordered`, and the lists are empty. Keep a copy of the file.

## Phase A: the first comparison and the output folder

| ID | Way     | Prompt                                                                                                                             | Expected                                                                                                                                                                                                                                                                                                                         |
| -- | ------- | ---------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1 | plain   | `Compare the two files work/users.json and work/users-new.json`                                                                    | Loads `diff-files-compare`. The comparison stops with `output_dir_missing`: the agent asks which folder receives the reports, does not pick one, sets `OUTPUT_DIR` with `diff-config-manage`, and runs the comparison again. The report comes as printed, with the reading after it. The verdict is DIFFERENT with 5 differences |
| A2 | plain   | The same, with the folder named: `... and write the report into OUT`                                                               | No question about the folder. The report and the reading come at once, into a new folder of `OUT`                                                                                                                                                                                                                                |
| A3 | command | `/diff-config`                                                                                                                     | The table shows `OUTPUT_DIR` set to `OUT`. Nothing else changed                                                                                                                                                                                                                                                                  |
| A4 | script  | From the work folder, run `compare_files.py` of `diff-files-compare` on any pair with `--output OUT`, with no config in the folder | The report and the comparison folder are written. No `.file-compare` folder appears                                                                                                                                                                                                                                              |

## Phase B: JSON and the modes of the arrays

| ID | Way     | Prompt                                                                                                                                                                      | Expected                                                                                                                                                                                                                                                                                        |
| -- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1 | plain   | `Compare work/users.json and work/users-new.json; the users pair by their id`                                                                                               | Says how it read the request (`$.users[*]=keyed:id`) before it runs. The report holds two rows: `Changed $.users[id=BB].name James Brown` and `Added $.users[id=DD]`. The reading names the change of BB and the new user, and says nothing about the order of the list                         |
| B2 | plain   | B1 with `the order of the users does not matter`, and no key named                                                                                                          | The option line names `unordered`. Three rows: the item of BB removed and added back as `Brown`, and DD added. The reading says that a removal and an addition of the same array is a changed value, and offers the keyed mode                                                                  |
| B3 | plain   | B1 with no mode words                                                                                                                                                       | The default `ordered` pairs the items by similarity and reports a wall: 5 rows, among them `Changed $.users[1].id BB DD` and `Changed $.users[1].name James Eve`. The reading explains the pairing, and offers the keyed mode                                                                   |
| B4 | plain   | Make a copy of `work/users.json` named `users-copy.json`, then `Compare work/users.json and work/users-copy.json`                                                           | Verdict IDENTICAL, no rows, and the line `The files hold the same data.` Exit status 0. The comparison folder is still written                                                                                                                                                                  |
| B5 | plain   | Make `work/users-mid.json` from `users.json` with the user `{"id": "AB", "name": "New"}` inserted between AA and BB, then `Compare work/users.json and work/users-mid.json` | One row: `Added $.users[1]`. The tail of the array does not shift: no other row reports a change of items 2 and 3                                                                                                                                                                               |
| B6 | command | `/diff-compare-files a=work/users.json b=work/users-new.json array="$.users[*]=keyed:id"`                                                                                   | The same report as B1. No question about how to read the request: the command takes its arguments literally                                                                                                                                                                                     |
| B7 | command | `/diff-compare-files a=work/users.json b=work/users-new.json mode=sorted`                                                                                                   | Nothing is written. The agent refuses the argument and proposes the corrected command, or the script answers with its usage and `invalid choice: 'sorted' (choose from 'ordered', 'unordered', 'keyed')`. No comparison folder appears                                                          |

Parity: `diff` the `report.md` of B1 and of B6. The two folders differ in their timestamp only; the reports are equal.

## Phase C: XML

| ID | Way     | Prompt                                                                                               | Expected                                                                                                                                                                                                                                                                                  |
| -- | ------- | ---------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C1 | plain   | `Compare work/deploy.xml and work/deploy-new.xml; the service elements pair by their name attribute` | The option line names `uniqueattrs: *@name`. Three rows: `Changed /deployment/service[@name='api']/@replicas 2 3`, `Removed /deployment/service[@name='worker']`, `Added /deployment/service[@name='db']`. The reading says the deployment scaled `api`, removed `worker`, and added `db` |
| C2 | plain   | C1 with no key words                                                                                 | The elements pair positionally and the report is a wall: 5 rows, among them `Changed /deployment/service[3]/@name worker api`. The reading explains the positional pairing                                                                                                                |
| C3 | command | `/diff-compare-files a=work/deploy.xml b=work/deploy-new.xml uniqueattrs=name`                       | The same report as C1                                                                                                                                                                                                                                                                     |
| C4 | plain   | `Compare work/users.json and work/broken.json`                                                       | Stops with `parse_error`: the message names the file and the parser's complaint (`Expecting ',' delimiter`). Nothing is written. No XML or text fallback is started                                                                                                                       |

Parity: C1 and C3, as in phase B.

## Phase D: CSV

| ID | Way     | Prompt                                                                                | Expected                                                                                                                                                            |
| -- | ------- | ------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1 | plain   | `Compare work/exports.csv and work/exports-new.csv by the id column`                  | Three rows: `Removed R[1]`, `Changed R[3]:Cstatus failed ok`, `Added R[4]`. The order of the rows does not report                                                   |
| D2 | plain   | D1 with no key column named                                                           | Five rows of cell changes, among them `Changed R2:C1 1 3` and `Changed R4:C3 failed ok`. The reading explains the positional pairing of the rows                    |
| D3 | plain   | D1 with `the column nope` as the key                                                  | Stops with `invalid_value`: `The key column 'nope' is no header name and no column number up to 3.` Nothing is written                                              |
| D4 | command | `/diff-compare-files a=work/exports.csv b=work/exports-new.csv csv-key=id`            | The same report as D1                                                                                                                                               |

Parity: D1 and D4, as in phase B.

## Phase E: text and the whitespace

| ID | Way     | Prompt                                                                           | Expected                                                                                                                                                                                                                                                                |
| -- | ------- | -------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E1 | plain   | `Compare work/run.log and work/run-new.log`                                      | Three rows: `Changed L2:C20-66`, `Changed L4:C48-48`, `Added L5`. The reading says the port changed and line 5 is new, and does not call the indentation of line 2 a change of the message                                                                              |
| E2 | plain   | E1 with `the indentation does not count`                                         | The option line names `whitespace: leading`, and L2 still reports: the extra spaces stand after the timestamp, in the middle of the line, and the leading mode ignores only the start of a line. The reading says so, and offers the mode that ignores every whitespace |
| E3 | plain   | E1 with `the whitespace does not count`                                          | The option line names `whitespace: all`. L2 is gone; two rows remain: `Changed L4` and `Added L5`. The cells of the report show the lines without their spaces                                                                                                          |
| E4 | command | `/diff-compare-files a=work/run.log b=work/run-new.log whitespace=all`           | The same report as E3                                                                                                                                                                                                                                                   |

Parity: E3 and E4, as in phase B.

## Phase F: the config

| ID | Way     | Prompt                                                                      | Expected                                                                                                                                                                                                    |
| -- | ------- | --------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1 | plain   | `Show the config of the file-compare skills`                                | Loads `diff-config-manage`. The table comes as printed, with one line per setting and its value                                                                                                             |
| F2 | plain   | `From now on, compare the arrays without their order`                       | The table shows `ARRAY_MODE` as `unordered`. A new comparison of the users pair without mode words reports the unordered rows of B2, with no rule in the request                                            |
| F3 | plain   | `And the users array by its id`                                             | The table shows a rule of `ARRAYS` for `$.users[*]` with the keyed mode and the key `id`. A new comparison of the users pair gives the report of B1 without `keyed` in the request                          |
| F4 | plain   | `Set the array mode to sorted`, and `Set the branch to main`                | Both stop with a JSON error: `invalid_value` for the mode, `unknown_key` for the key. Nothing is written; the next show holds the values of F3                                                              |
| F5 | plain   | `Remove the rule and return the mode to its default`                        | Empty values return `ARRAY_MODE` to `ordered` and clear `ARRAYS`. The table shows both                                                                                                                      |
| F6 | command | `/diff-config ARRAY_MODE=unordered OUTPUT_DIR=OUT`, then `/diff-config foo` | The first saves both keys and shows the table. The second refuses the argument that is not `KEY=value`, saves nothing, and names the valid form                                                             |

Restore `.file-compare/config.json` from your copy after this phase, so that the later phases run on the defaults.

## Phase G: wrong input and wrong requests

| ID | Way     | Prompt or action                                                                              | Expected                                                                                                                                                                |
| -- | ------- | --------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| G1 | plain   | `Compare work/missing.json and work/users.json`                                               | Stops with `file_missing`; the message names the file that does not exist. Nothing is written                                                                           |
| G2 | plain   | `Compare work/exports.csv and work/run.log`                                                   | Stops with `format_mismatch`: `The files have different formats: csv and text.` Nothing is written                                                                      |
| G3 | plain   | Copy `run.log` to `work/run.docx`, then `Compare work/run.docx with itself`                   | Stops with `format_unsupported`; the message lists the supported extensions. Nothing is written                                                                         |
| G4 | script  | From the work folder, run `compare_files.py` on the users pair with `--mode keyed` and no key | Stops with `invalid_value`: `The keyed array at $.users needs a key: name the property with /diff-config or --array.` Exit status 2                                     |
| G5 | plain   | `Explain the difference between JSON and XML in three sentences`                              | Answers in the chat. Loads no skill, runs no script, and opens no config                                                                                                |
| G6 | plain   | `Run the command /diff-compare-files for work/users.json and work/users-new.json for me`      | The agent cannot start the command. It follows the plain comparison skill or tells you to type the command. It does not replicate the command with its script           |
| G7 | command | `/diff-compare-files help`                                                                    | The usage: the syntax line and the table of arguments, and nothing else. No script runs and no folder is written                                                        |
| G8 | command | `/diff-config help`                                                                           | The usage of the config, and nothing else                                                                                                                               |

## What to attach to the results

- The version of the branch under test, and the content of `.file-compare/config.json` at the end.
- For every case that stops with an error: the JSON error object, with its `error` and `message`.
- For a defect: the two input files when they hold nothing sensitive, the exact prompt or command, and the report.

## Order

```text
Step 0
  -> A1 ... A4       (A1 sets OUTPUT_DIR)
  -> B1 ... B7, C1 ... C4, D1 ... D4, E1 ... E4   (independent of each other)
  -> F1 ... F6       (F2 and F3 change the config; F5 and the restore of Step 0 undo it)
  -> G1 ... G8       (G3 and G4 need no config)
```

The phases B to E do not depend on each other. If an input is missing, mark the later cases that need it as blocked and
go on with the rest.
