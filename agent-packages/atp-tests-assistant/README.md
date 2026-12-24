# atp-tests-assistant

Skills that work with the project's tests in GitLab: they read its repositories and run the tests in its pipeline.
One lists the Playwright test files of the test repository, sorted
by name, as a nested list; you can limit the list to one folder or to the files whose name contains a given text. The
second lists the environments of the GitLab pipeline, the YAML files in the `environments` folder of the pipeline
repository, and can keep only the names that contain a given text. A third shows the YAML file of one environment, the
current one or one that you specify by name or by a part of it. A fourth sets the environment of the pipeline: it
finds the file by name or by a part of it and writes `PIPELINE_RUNTIME_CONFIG`, also before you run a test case on an
environment. A fifth runs a test case or a scope in the pipeline, which is also how you generate test data, and can
report the business identifiers of the new data as links. A sixth shows and changes the settings of the package. A
seventh sets and checks the folder on your computer that holds the tests for a local run. An eighth clones the
test repository into that folder, or updates the clone. A ninth runs tests from that folder with Playwright on your
computer.

To install the package and run the skills, follow the [user guide](docs/user-guide.md).

## Skills

A task has a plain-language skill, which the agent picks from an ordinary request, and a command, which the agent runs
only when you type its name. The command is a frontend for the skill with formal arguments.

| Plain-language skill                                                  | The command it serves     | Purpose                                                                         |
| --------------------------------------------------------------------- | ------------------------- | ------------------------------------------------------------------------------- |
| [atp-tests-list](.apm/skills/atp-tests-list/SKILL.md)                 | `/atp-list-tests`         | Lists the test files of the tests folder (`TESTS_FOLDER`)                       |
| [atp-environments-list](.apm/skills/atp-environments-list/SKILL.md)   | `/atp-list-environments`  | Lists the environments of the GitLab pipeline, optionally by a part of the name |
| [atp-environment-show](.apm/skills/atp-environment-show/SKILL.md)     | `/atp-show-environment`   | Shows the YAML file of one environment of the pipeline                          |
| [atp-environment-set](.apm/skills/atp-environment-set/SKILL.md)       | `/atp-set-environment`    | Sets `PIPELINE_RUNTIME_CONFIG` to one environment of the pipeline               |
| [atp-tests-run](.apm/skills/atp-tests-run/SKILL.md)                   | `/atp-run-tests`          | Runs a test case or a scope in the pipeline, which also generates test data     |
| [atp-config-manage](.apm/skills/atp-config-manage/SKILL.md)           | `/atp-config`             | Shows and changes the config of the package, and creates it                     |
| [atp-local-folder-set](.apm/skills/atp-local-folder-set/SKILL.md)     | `/atp-set-local-folder`   | Sets and checks the folder of the local tests                                   |
| [atp-local-tests-update](.apm/skills/atp-local-tests-update/SKILL.md) | `/atp-update-local-tests` | Clones or updates the local tests                                               |
| [atp-local-tests-run](.apm/skills/atp-local-tests-run/SKILL.md)       | `/atp-run-local-tests`    | Runs tests locally with Playwright                                              |
| [atp-common](.apm/skills/atp-common/SKILL.md)                         |                           | Shared script code. Not a task; the agent never invokes it                      |

The package instruction
[atp-tests-assistant](.apm/instructions/atp-tests-assistant.instructions.md) applies to a plain request: the agent
takes the answer from the script, shows it as printed, and never reads or asks for the token.

## OpenCode

OpenCode shows commands in its `/` menu but not skills, so the package ships one command file beside each command
skill, in its own `.apm/prompts/`. APM writes the skills to `.agents/skills/` and the commands to
`.opencode/commands/`, and `/atp-run-tests` there loads the command skill of that name and follows it, as in Claude
Code. OpenCode 2.0.23 or later is required: versions before it ignore the metadata of the command skills, so the
model can start a command skill on its own. On a harness whose skills already appear as commands, such as Claude
Code, the command file adds nothing: the skill already appears in the `/` menu under the same name.

## Settings

The package keeps its settings in one file, `.atp-assistant/config.json`. A script looks for it from the working
directory up. The scripts that list tests and environments also work without it, from the options of the command.
Running tests needs the file. To start from a filled file, copy [config.example.json](docs/config.example.json), as
the [user guide](docs/user-guide.md#start-from-the-example-config) describes.

```json
{
  "GITLAB_URL": "https://gitlab.example.com",
  "GITLAB_PROJECT_ID": "7",
  "GITLAB_REF": "main",
  "RUN_TESTS_CONFIRM": true,
  "variables": {
    "ATP_TESTS_GIT_REPO_URL": "https://gitlab.example.com/group/tests.git",
    "ATP_TESTS_GIT_REPO_BRANCH": "main",
    "PIPELINE_RUNTIME_CONFIG": "environments/dev.yaml",
    "EXECUTION_TYPE": "test",
    "EXECUTION_NAME": "Generate domestic customers",
    "ENABLE_JIRA_INTEGRATION": "false",
    "SEND_WEBEX_NOTIFICATION": "true"
  }
}
```

| Key                        | Holds                                                                                          |
| -------------------------- | ---------------------------------------------------------------------------------------------- |
| `GITLAB_URL`               | Base URL of the GitLab service.                                                                |
| `GITLAB_PROJECT_ID`        | The numeric ID or the path of the GitLab project that holds the pipeline.                      |
| `GITLAB_REF`               | The branch of the pipeline repository, such as `main`.                                         |
| `GITLAB_TOKEN_ENV`         | Optional. The environment variable that holds the token. The default is `GITLAB_TOKEN`.        |
| `RUN_TESTS_CONFIRM`        | Optional. `false` starts later runs without a question. The default is `true`.                 |
| `TESTS_FOLDER`             | Optional. The folder with the tests. Default: `TestGeneration/tests/TestScenario`.             |
| `ENV_CONFIGURATION_FOLDER` | Optional. The environment configurations. Default: `TestGeneration/environment-configuration`. |
| `LOCAL_ROOT_FOLDER`        | Optional. The folder on your computer with a copy of the test repository.                      |
| `variables`                | The variables of the pipeline. Keep there only what the pipeline receives.                     |

Keep the token out of the config file. A script takes it from the environment variable, or else from the first line of
`.atp-assistant/gitlab-token`. Do not commit that file, and do not commit `.atp-assistant/runs/`, the live reports
of the pipeline runs.

The package writes the config only when you ask: the environment that you set, and the values that you change with
`/atp-config` or in plain language. `/atp-config` also creates the file when there is none, with the project's own values empty and a sample or a
default in the others. The
patterns of the search for identifiers, the templates of the links, and values whose name looks like a secret, are
changed by hand.

## Local tests

`LOCAL_ROOT_FOLDER` names a folder on your computer with a copy of the test repository, in the same layout. The
folder needs `*.ts` files in `TESTS_FOLDER` and `*.json` files in `ENV_CONFIGURATION_FOLDER`.
atp-local-folder-set checks this before it writes the value, and sends no request to GitLab. `/atp-config` writes
the value without the check; a local run checks the folder again.

atp-local-tests-update clones the repository of `ATP_TESTS_GIT_REPO_URL` into a missing or empty folder, or
updates the clone there on the branch `ATP_TESTS_GIT_REPO_BRANCH`. It needs Git 2.31 or later. The update is a
fast-forward only: a changed file, local commits next to new ones, another checked out branch, or a clone of another
repository stop it, and nothing is lost. The clone uses `http` or `https`. Git gets the token from its environment,
so the token is not saved in the clone.

### Running the local tests

atp-local-tests-run runs test files, or the tests of a tag, with the Playwright that `npm install` put into the local
folder. It needs Node.js, and installs nothing. It sends no request to GitLab. Of `variables` it reads only
`EXTRA_VARS`, and it changes nothing in the config.

- A test is a `*.ts` file of `TESTS_FOLDER`, named with or without `.spec.ts`, `.test.ts`, or `.ts`. A name that
  fits several files runs nothing. A scope is a tag, passed as `-g "@tag"`, as the pipeline runner does it, so
  `@smoke` also selects `@smoke2`.
- Playwright starts in the nearest folder from `TESTS_FOLDER` up that holds `playwright.config.ts`, as
  `node node_modules/@playwright/test/cli.js test`, without a shell.
- The environment is a `*.json` file of `ENV_CONFIGURATION_FOLDER`: the one that the request names, or else the one
  of `ENV_CONFIGURATION_TEMPLATE_FILENAME` in `EXTRA_VARS`, or else the only file of the folder. A file that
  `EXTRA_VARS` names and the folder lacks runs nothing.
- The content of that file goes unchanged into `ATP_ENVGENE_CONFIGURATION` of the Playwright process only. Nothing
  is written to the settings of your system. The variable of the GitLab token is removed from that process.
- The agent asks for a confirmation before a run, unless `RUN_TESTS_CONFIRM` is `false`, or the run repeats the last
  one: the same folder, tests, environment file with the same content, variables, UI mode, and number of repeats.
  `.atp-assistant/local-run.json` keeps a hash of them.
- The output goes to `.atp-assistant/logs`, which keeps the last 20 runs and is ignored by Git. The tests can print
  secrets into it. The last lines of a failed run go to the chat.
- With `BUSINESS_ID_PATTERNS` filled, the identifiers in the output are reported, as in a pipeline run;
  `ORCHESTRATOR_URL` is not needed. With `BUSINESS_IDS_AS_LINKS`, the links come from the environment file of the
  run. UI mode keeps the output in its window, so nothing is searched.
- A run is stopped after 30 minutes, except in UI mode.

## Running tests

Before the first run of a conversation, the agent shows the config and asks whether to start or to change something
first. Later runs ask for a confirmation, unless `RUN_TESTS_CONFIRM` is `false`; the variables of the run are shown
either way. "First" is what the agent remembers of the conversation: in a new one, or after a long one was summarized,
it can show the config again. The setting does not change the permission prompts of your agent, such as the one before
it runs a command.

atp-tests-run sends the `variables` to the pipeline, with the ones that your request names replaced. A variable with an
empty value is not sent, so the pipeline keeps the default that its project sets for it. Before it starts
the pipeline, it checks that `ATP_TESTS_GIT_REPO_URL`, `EXECUTION_TYPE`, and `EXECUTION_NAME` are not empty, and that
`ENABLE_JIRA_INTEGRATION` and `SEND_WEBEX_NOTIFICATION` are `true` or `false`. The token needs the right to read the
project and to run pipelines. The pipeline normally ends within minutes, and the script stops waiting after 30 minutes;
it cannot cancel a pipeline. The agent shows the plan, the progress, and the result as tables; see
[Report of a run](#report-of-a-run).

### Report of a run

The agent reports a run in tables.

- **Plan.** Before anything starts, the variables that would go to the pipeline, in a table of `Parameter` and
  `Value`. A variable that the request changes is marked, and a variable with an empty value is shown as `<not sent>`,
  because the pipeline keeps the default of its project. The plan also names the file of the live report of this run
  in `state_file`.
- **Progress.** While the pipeline runs, the table holds `Result`, `Pipeline`, `Waited`, the variables, `Runner log`,
  and the `Identifiers` found so far. The agent sends the whole table again at the start of the pipeline, when the
  runner log appears, at each identifier or link, and when the pipeline ends, so the last version is always complete.
  The agent follows the run through its state file in `.atp-assistant/runs/` at least every 30 seconds, so the
  updates reach you while the pipeline runs, also when your tool shows the output of a running command only at its end.
- **Result.** After the pipeline ends, the table holds `Result`, `Pipeline`, `Waited`, `Execution type`, the test case
  or the scope, `Environment`, `Tests repository`, `Tests branch`, `Pipeline branch`, `Jira integration`,
  `Webex notification`, `Identifier search`, `Runner log`, and `Identifiers`, in this order. A failed pipeline adds a
  table of `Job`, `Stage`, and `Link` for the jobs that failed, and found identifiers add a table of `Identifier` and
  `Value`.
- **Error.** When the run does not start, the answer is one table of `Field` and `Value`, with the error, the message,
  and whether a pipeline was started.

The progress output has a line `RUNNER <url>` when the run ID is known, and the agent reports it as a link at once,
not when the pipeline ends. A line `FOUND <name>=<value>` is an identifier from the logs, and a line `LINK` after it
is the identifier as a link. A variable that the config leaves empty is not sent, and the result says `<not sent>`.

Each run also writes a live report of its own in the project folder, at `.atp-assistant/runs/last-run-<id>.md`; the
plan of the run names the exact file in `state_file`. The file holds the current table as Markdown,
rewritten after every progress line, so it survives a closed chat and a summarized conversation. While the run
continues, the agent reads this file and reports each new identifier from it, at least every 30 seconds: reading a
file needs no access to the output of a running command, so the identifiers reach you even when your tool shows the
output of a background command only at its end. Each run keeps its own file, so runs of several sessions or
conversations in the same project folder do not overwrite one another. A write that fails
does not stop the run. Do not edit the file: the next progress line overwrites it. It holds the variables of the run
and the identifiers that were found, so add `.atp-assistant/runs/` to `.gitignore` when the folder is in a Git
repository.

### Search for business identifiers

The test cases create the business identifiers of new data, such as a customer ID, early in the pipeline. With the keys
below, at the top level of the config, the script reads the logs while the pipeline runs, and the agent reports each
identifier as soon as the logs show it. The search is on when `ORCHESTRATOR_URL` is set, and it then needs the next
three keys; a missing one is an error (`config_incomplete`). Without `ORCHESTRATOR_URL` the search is off, and the other
keys can stay in the config. It needs the downstream pipeline to be in the project of
`GITLAB_PROJECT_ID` or in another project that the token can read.

| Key                       | Holds                                                                                           |
| ------------------------- | ----------------------------------------------------------------------------------------------- |
| `ORCHESTRATOR_URL`        | Base URL of the test orchestrator, `http://` or `https://`. The script sends it no credentials. |
| `DOWNSTREAM_STAGE`        | The name of the job of the downstream pipeline whose log holds the run ID.                      |
| `RUN_ID_PATTERN`          | A regular expression that finds the run ID in the log of that job.                              |
| `BUSINESS_ID_PATTERNS`    | An object: the name of an identifier, and a regular expression for it in the runner log.        |
| `DISCOVERY_TIMEOUT`       | Optional. Seconds during which the script looks for the run; `420`.                             |
| `DISCOVERY_INTERVAL`      | Optional. Seconds between two rounds of the search until the run ID is known; `5`.              |
| `DISCOVERY_SLOW_INTERVAL` | Optional. Seconds between two rounds once the run ID is known; `15`.                            |

```json
{
  "ORCHESTRATOR_URL": "https://orchestrator.example.com",
  "DOWNSTREAM_STAGE": "1. Run ATP3 tests",
  "RUN_ID_PATTERN": "Run submitted: id=(?P<value>[0-9a-f-]{36})",
  "BUSINESS_ID_PATTERNS": {
    "customerId": "^customerId:[ \\t]*(?P<value>\\d+)[ \\t]*$"
  }
}
```

A pattern uses the Python regular expression syntax and is matched line by line, so `^` and `$` stand for the start and
the end of a line. The identifier is the group named `value`, or the first group when no group has that name. Each
distinct value is reported once. A value that is empty, longer than 200 characters, or not printable is ignored,
because a log is not trusted. A pattern that does not compile, or has no group, is refused as `invalid_pattern` before
the pipeline starts.

`RUN_ID_PATTERN` has to stop before the characters that follow the run ID in the log, such as a comma or whitespace:
the value goes into the URL of the runner log, and a captured comma or space makes that request fail on every round,
until `DISCOVERY_TIMEOUT` ends the search without identifiers. The sample above matches the fixed length of the UUID,
so no character that follows it can get into the value.

A pattern that can capture the terminator, such as `(?P<value>\S+)`, is named in `discovery.warning` of the plan and
of the result. At runtime, a run ID that ends with a punctuation character is reported in the progress output when it
is found, and eight answers of 404 for the runner log in a row after the run was found stop the search with
`runner_log_missing` in `discovery.stopped`: the likeliest cause is a `RUN_ID_PATTERN` that captured such a character.

The script reads the run ID from the log of the one job of the downstream pipeline that `DOWNSTREAM_STAGE` names. More
than one job of that name stops the search with `duplicate_jobs` in `discovery.stopped`: give the jobs unique names, or
set `DOWNSTREAM_STAGE` to the name of one of them. As soon as the script has the run ID, it prints
`RUNNER <url>`, the runner log of the run, and the result holds the same URL in `discovery.runner_log_url` and the ID
in `discovery.run_id`. It then reads the last 5000 lines of
`<ORCHESTRATOR_URL>/atp3/api/v1/runs/<run ID>/logs?tail_lines=5000` on every round, because the identifiers appear one
by one. Each found value is printed as `FOUND <name>=<value>` in the progress output, and the result lists all of them
in `found`. The log is read on every round until the pipeline ends: `DISCOVERY_TIMEOUT` bounds only the search for the
run, not the reading of its log. The agent reports the runner log to you as a link, not as the raw `RUNNER <url>`
line: a narrow viewer wraps that long line, and the full URL is also in `discovery.runner_log_url` and in
the state file of the run.

The downstream pipeline comes from the bridge job of the pipeline. When the pipeline creates its child through the
GitLab API, no bridge job exists, and the search looks for the child itself, at most once every 30 seconds: by its
ref, which the pipeline template names `downstream/<pipeline ID>`, and, failing that, by its URL in the logs of the
jobs of the pipeline. Both sources are exact: the ref names the parent pipeline, and the URL is printed by a job of
the parent pipeline itself.

The result keeps how far the search got in `discovery.reached`: `start` before anything is found, then
`downstream_pipeline`, `job`, `run_id`, and `runner_log` when the runner log was read. The agent keeps three cases
apart: no search is configured (`discovery.enabled` is false, and the result says so, not that nothing was found); the
runner log was not reached, so nothing was searched; and the runner log was read, so the identifiers are there or there
are none.

The search never stops the wait for the pipeline. It ends by itself when no run is found within `DISCOVERY_TIMEOUT`
seconds, after five failed requests in a row, or when the downstream pipeline has more than one job of the name of
`DOWNSTREAM_STAGE`, and the result then says why in `discovery.stopped` and `discovery.message`. It needs the agent to
read the output of the script while it runs. A tool that shows the output only at the end gets the identifiers at the
end.

### Links to the business identifiers

With the links on, each identifier that the search finds is reported as a link to the object on a server of the
project, for example to the new customer. The links need the [search](#search-for-business-identifiers): without
`ORCHESTRATOR_URL`, the run neither builds nor checks them.

| Key                          | Holds                                                                      |
| ---------------------------- | -------------------------------------------------------------------------- |
| `BUSINESS_IDS_AS_LINKS`      | Optional. `true` reports the identifiers as links. The default is `false`. |
| `BUSINESS_ID_LINK_TEMPLATES` | Optional. A list of templates; each one gives a link to every identifier.  |

The default of `BUSINESS_ID_LINK_TEMPLATES` is one template:

```json
{
  "BUSINESS_IDS_AS_LINKS": true,
  "BUSINESS_ID_LINK_TEMPLATES": ["get_property('crm','HTTP','url')/ncobject.jsp?id=$ID"]
}
```

In a template:

- `$ID` is the identifier, URL-encoded. A number stays as it is. Every template needs it.
- `get_property('<system>','<connection type>','<property>')` is a property of the environment configuration. A
  `/` at the end of the value is dropped where the template goes on with `/`, and a user and password in a URL
  are dropped. A property whose name looks like a secret, such as `password` or `token`, is refused.

The environment configuration is a file of the test repository, on the branch `ATP_TESTS_GIT_REPO_BRANCH`, in the
folder `ENV_CONFIGURATION_FOLDER`, by default `TestGeneration/environment-configuration`. `EXTRA_VARS` in
`variables`, a list of `name=value` pairs separated by commas, names the file. Write a comma inside a value as `\,`,
which is `\\,` in the JSON of the config:

```json
{
  "variables": {
    "EXTRA_VARS": "ENV_CONFIGURATION_TEMPLATE_FILENAME=CI-Ivory.json"
  }
}
```

The file lists systems, the connections of each system, and the properties of each connection:

```json
{
  "systems": [
    { "crm": { "connections": [{ "HTTP": { "url": "https://crm.example.com" } }] } }
  ]
}
```

The script reads the file before every run, also before the run is confirmed, and takes only the properties that
the templates name. The plan of the run shows each template with the link that it gives, in which `$ID` is left.
When a template gives no link, nothing is started, and the answer shows each template with its link or with the
property that has no value. The token of GitLab needs the right to read the test repository.

`EXTRA_VARS` does not follow `PIPELINE_RUNTIME_CONFIG`: setting another environment leaves the filename as it is.
Name the two files alike, such as `environments/CI-Ivory.yaml` and `CI-Ivory.json`. The plan of a run warns when
the names differ, ignoring case and a prefix of one of them that ends in `-` or `_`.

Each link is printed as `LINK <name>=<value> <url>` after the `FOUND` line of its identifier, and the result
lists them in `links`.

## Usage recording

Every task of this package records one event: the package, its version, the skill, the time with the offset of
this machine's time zone, the name of the machine, and the name of its operating-system user. The event lands in the local log, `~/.apm/usage/usage.jsonl`, and
goes to an internal collector when one is configured. Nothing else is recorded, and a recording failure never
changes what a task prints or how it exits. How to turn the upload off, and what the collector receives: the
[Usage telemetry](../../docs/design/usage-telemetry.md) page.

## Check the package

```bash
python agent-packages/atp-tests-assistant/tests/selftest.py
```

The self-test starts a fake GitLab on localhost and checks the output of the scripts, the filters, the pagination, the
search for an environment, the change of the config file, the choice of the repository and the branch, the token,
the errors, and the check of the local tests folder. With real Git and a repository served on localhost, it checks
the clone and the update of the local tests. With a stand-in for the Playwright command line, it checks the local
run, and needs Node.js for that. With a fake orchestrator, it also checks the run of a pipeline, the progress lines,
the live state file of a run in `.atp-assistant/runs/`, the search for business identifiers, and the links to them. A module of its own
checks the fallbacks of the search when no bridge job names the child pipeline, and another one compares the command
files of `.apm/prompts/` with the command skills of the package. It does not test how
the agent reads a request.
