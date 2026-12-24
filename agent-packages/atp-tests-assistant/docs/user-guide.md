# atp-tests-assistant user guide

## Install

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command.

For OpenCode, use `--target opencode`:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant
```

OpenCode 2.0.23 or later is required. APM writes the skills to `.agents/skills/` and the commands to
`.opencode/commands/`. Run `apm compile` once, so that the instruction of the package reaches `AGENTS.md`. OpenCode
reads the commands, the skills, and the config as they are, so it needs no restart; restart it only when a command
does not appear in the `/` menu.

You need Python 3.9 or later on the machine. The scripts use only its standard library.

## Set up the repository and the token

The skills need the settings of the pipeline repository, the URL and the branch of the test repository, and, for a
private repository, a GitLab token that can read them.

1. Create `.atp-assistant/config.json` in the folder in which you start your agent: type `/atp-config`, which writes
   the file, and [fill in your values](#show-and-change-the-config), or
   [copy the example config](#start-from-the-example-config). The keys are under
   [Settings](../README.md#settings) in the `README`.
2. Without the file, give the values in the request or the command, for example
   `/atp-list-tests repo=<url> branch=<branch>`. With `repo=` and no `branch=`, the script reads the default
   branch of that repository.
3. Set the token in the environment variable `GITLAB_TOKEN`, or put it on the first line of
   `.atp-assistant/gitlab-token`. The token needs the right to read the repositories. Never paste it into the chat: the
   script reads it, and the agent never does. If the folder is in a Git repository, add
   `.atp-assistant/gitlab-token` and `.atp-assistant/runs/` to `.gitignore`. The folder holds the live report of each
   pipeline run, and a report holds the variables of the run and the identifiers that were found.

Without a token the script asks GitLab anonymously, which works for a public repository only.

### Start from the example config

Copy [config.example.json](config.example.json) to `.atp-assistant/config.json` in the folder in which you start your
agent. It holds the settings of the package and the variables of the pipeline, with a default or a sample where there
is one. The other values are empty: fill the ones that you need.

Do not write a note or a placeholder into a value that you don't fill: the scripts and the pipeline take any text as
the value. Every entry of `variables` goes to the pipeline, except an empty one: the pipeline keeps the default that its
project sets for that variable. A request can change a variable for one run only when the config holds it.

| Empty in the example      | What to write                          | When it can stay empty                                          |
| ------------------------- | -------------------------------------- | --------------------------------------------------------------- |
| `GITLAB_URL`              | Base URL of GitLab.                    | Listing tests by a repository URL, or environments with `url=`. |
| `GITLAB_PROJECT_ID`       | ID or path of the pipeline project.    | Listing tests, or environments with `project=`.                 |
| `LOCAL_ROOT_FOLDER`       | Folder with a local copy of the tests. | No local tests. `/atp-set-local-folder` fills it.               |
| `ORCHESTRATOR_URL`        | Base URL of the test orchestrator.     | No search for business identifiers.                             |
| `ATP_TESTS_GIT_REPO_URL`  | URL of the test repository.            | Listing or updating tests with `repo=`.                         |
| `PIPELINE_RUNTIME_CONFIG` | `environments/<filename>.yaml`.        | Until you set the environment.                                  |
| `EXECUTION_NAME`          | Test case or scope to run.             | Every request names it. Keep the line.                          |
| `EXTRA_VARS`              | `name=value` pairs, comma-separated.   | No links. See the note on this variable.                        |

The last four are in `variables`. A run needs `GITLAB_URL`, `GITLAB_PROJECT_ID`, `GITLAB_REF`, and
`ATP_TESTS_GIT_REPO_URL`. Set `PIPELINE_RUNTIME_CONFIG` as
[Set the environment of the pipeline](#set-the-environment-of-the-pipeline) describes.

An empty `EXTRA_VARS` is not sent, so the value that `.gitlab-ci.yml` of the pipeline gives stays in force. The
[links to the business identifiers](../README.md#links-to-the-business-identifiers) need it filled.

Check these samples against your project: `GITLAB_REF`, `ATP_TESTS_GIT_REPO_BRANCH`, `EXECUTION_TYPE`,
`DOWNSTREAM_STAGE`, `RUN_ID_PATTERN`, `BUSINESS_ID_PATTERNS`, and `BUSINESS_ID_LINK_TEMPLATES`.

### Move the settings from `.tdm-assistant`

Versions before 0.7.0 read the files of the tdm-test-data-assistant package. The scripts do not read them anymore, so
move the settings by hand:

1. Copy `GITLAB_URL`, `GITLAB_PROJECT_ID`, `GITLAB_REF`, and `GITLAB_TOKEN_ENV` from `.tdm-assistant/config.json` to
   `.atp-assistant/config.json`.
2. Copy the object `variables` from the file that `GENERATE_VARIABLES_FILE` names into the same file.
3. Move `.tdm-assistant/gitlab-token`, if you have it, to `.atp-assistant/gitlab-token`.

If you generated test data with tdm-test-data-assistant, move the keys of the search for business identifiers too:
`ORCHESTRATOR_URL`, `DOWNSTREAM_STAGE`, `RUN_ID_PATTERN`, `BUSINESS_ID_PATTERNS`, and `DISCOVERY_*`.

## Show and change the config

Ask in plain language, or type the command:

| You write                       | Command                                     |
| ------------------------------- | ------------------------------------------- |
| Show the ATP config             | `/atp-config`                               |
| Set `GITLAB_REF` to `develop`   | `/atp-config GITLAB_REF=develop`            |
| Turn the Webex notification off | `/atp-config SEND_WEBEX_NOTIFICATION=false` |
| Take the tests from `e2e/tests` | `/atp-config TESTS_FOLDER=e2e/tests`        |

The answer lists the settings and the variables, and says whether a token is found, without showing it. A value whose
name looks like a secret is hidden. A change is checked before it is written, so a wrong value changes nothing. When
there is no config, the file is created in the current folder first. It holds samples of the patterns of the search for
business identifiers and the template of the links to them: check them against your project. The search stays off
until you set `ORCHESTRATOR_URL`, and the links until you set `BUSINESS_IDS_AS_LINKS` to `true`.

The patterns of the search for business identifiers, the templates of the links, values that look like secrets, and
new variables of your own, such as `EXTRA_VARS`, are changed in the file by hand.

## Set the folder of the local tests

A local run takes the tests from a folder on your computer, such as a clone of the test repository. Ask in plain
language, or type the command:

| You write                              | Command                                    |
| -------------------------------------- | ------------------------------------------ |
| The local tests are in `D:\work\tests` | `/atp-set-local-folder path=D:\work\tests` |
| Check the local tests folder           | `/atp-set-local-folder`                    |

The folder has the layout of the test repository. It needs `*.ts` files in `TestGeneration/tests/TestScenario` and
`*.json` files in `TestGeneration/environment-configuration`, or in the folders that `TESTS_FOLDER` and
`ENV_CONFIGURATION_FOLDER` name. When it passes, its path is saved as `LOCAL_ROOT_FOLDER` in the config, and the
answer shows the number of tests and the names of the environment configurations. When it does not, the answer
says what is missing, and the config stays as it is. The config file has to exist: `/atp-config` creates it.

### Clone or update the local tests

| You write                            | Command                                      |
| ------------------------------------ | -------------------------------------------- |
| Clone the tests into `D:\work\tests` | `/atp-update-local-tests path=D:\work\tests` |
| Update the local tests               | `/atp-update-local-tests`                    |
| Update the local tests from develop  | `/atp-update-local-tests branch=develop`     |

The repository, the branch, and the token are those of the list of tests, and Git 2.31 or later has to be installed.
A missing or empty folder gets a clone, and the folder is saved in the config. A clone that is there is updated by
a fast-forward. Your work is never overwritten: with changes that are not committed, with local commits next to
new ones in the repository, or with another branch checked out, nothing is updated, and the answer says why. Name
the branch to have it checked out.

### Run the local tests

| You write                                             | Command                                                  |
| ----------------------------------------------------- | -------------------------------------------------------- |
| Run the test `create` locally, environment `CI-Ivory` | `/atp-run-local-tests test=create env=CI-Ivory`          |
| Run the scope `smoke` locally 3 times                 | `/atp-run-local-tests scope=smoke env=CI-Ivory repeat=3` |
| Debug the test `create` in UI mode                    | `/atp-run-local-tests test=create env=CI-Ivory ui=true`  |

Before the first local run, install Node.js, and run `npm install` and `npx playwright install` in the folder of
the local tests that holds `package.json`, usually `TestGeneration`.

The environment is the name of a JSON file in `TestGeneration/environment-configuration`, or a part of it. Without
`env=`, the run takes the file that `ENV_CONFIGURATION_TEMPLATE_FILENAME` in `EXTRA_VARS` of the config names, as the
pipeline does, or else the only file of the folder. `env=` is for that run only. The tests get the content of the file
in `ATP_ENVGENE_CONFIGURATION`. Give a variable that your tests need with `var=NAME=value`.

The agent shows what it is about to run and asks you to confirm. When you repeat the last run with the same
parameters, and the environment file did not change, it runs at once. The answer says whether the tests passed,
why they failed, and where the full log is. How the run works is described under
[Running the local tests](../README.md#running-the-local-tests) in the `README`.

## List the tests

Ask in plain language, or type the command:

| You write                                        | Command                                       |
| ------------------------------------------------ | --------------------------------------------- |
| Show all tests                                   | `/atp-list-tests`                             |
| Show the tests in the folder Billing             | `/atp-list-tests folder=Billing`              |
| Show the tests in the folder /Billing            | `/atp-list-tests folder=/Billing`             |
| Show the tests with `create` in the name         | `/atp-list-tests name=create`                 |
| Show the tests in the folder Billing, as a table | `/atp-list-tests folder=Billing format=table` |

All tests are `*.ts` files in the tests folder of the test repository, `TestGeneration/tests/TestScenario` unless
`TESTS_FOLDER` of the config names another one. The examples below use the default. The answer shows the tests sorted
by name, ignoring case, at every level. A folder lists its own files first and its subfolders after them. A folder with no matching
files is left out.

```text
Found 4 test files in 3 folders of https://gitlab.example.com/group/tests, branch main, under TestGeneration/tests/TestScenario.

- **TestScenario/**
  - `smoke.spec.ts`
  - **Billing/**
    - `invoice.spec.ts`
    - **Corporate/**
      - `create.spec.ts`
      - `delete.spec.ts`
```

### Filters

- `folder=Name` finds every folder called `Name`, at any depth under `TestScenario`, ignoring case. It lists the tests
  in that folder and its subfolders. When several folders have the name, each one appears with its path.
- `folder=/Name` takes the path from `TestScenario`, so `folder=/Billing/Corporate` lists only that folder. The agent
  passes the path to the script without the leading slash.
- `name=text` keeps the files whose name contains `text`, ignoring case. A value with `*` or `?`, such as
  `name="*login*.spec.ts"`, is a mask for the whole filename.
- The filters combine: the folder narrows the search, and the name filters the files in it.
- `format=table` prints one row for each file, with its folder and its name.

## List the environments of the pipeline

The environments of the GitLab pipeline are the YAML files in the `environments` folder of the pipeline repository. The
name of an environment is the filename without `.yaml`. They are not the environments of the TDM3 service. A project
can have hundreds of them, so you can keep only the names that contain a text.

| You write                                          | Command                            |
| -------------------------------------------------- | ---------------------------------- |
| Show the list of environments for the pipeline     | `/atp-list-environments`           |
| Show the pipeline environments that contain `prod` | `/atp-list-environments name=prod` |

The command reads `GITLAB_URL`, `GITLAB_PROJECT_ID`, and `GITLAB_REF` from `.atp-assistant/config.json`. Without the
file, give them in the command:
`/atp-list-environments url=<gitlab url> project=<id> ref=<branch>`. The token is set as described in
[Set up the repository and the token](#set-up-the-repository-and-the-token).

The answer lists the names, sorted ignoring case, without `environments/` and without `.yaml`:

```text
Found 2 of 250 environments in https://gitlab.example.com, project 7, branch main, folder environments. Filter: name contains "ivory".

- `atp3prod_dyn-CI-Ivory`
- `dev-CI-Ivory`
```

To run the pipeline on an environment, [set it](#set-the-environment-of-the-pipeline), or name it when you
[run the tests](#run-tests).

## Show the description of an environment

The description of an environment is its YAML file in the `environments` folder of the pipeline repository. The current
environment is the file that `PIPELINE_RUNTIME_CONFIG` names, such as `environments/atp3prod_dyn-CI-Ivory.yaml`, in
`variables` of `.atp-assistant/config.json`.

| You write                                          | Command                               |
| -------------------------------------------------- | ------------------------------------- |
| Show the description of the current environment    | `/atp-show-environment`               |
| Show the config of the current environment         | `/atp-show-environment`               |
| Show the description of the environment `CI-Ivory` | `/atp-show-environment name=CI-Ivory` |

Give the name without `environments/` and without `.yaml`. A part of the name is enough:

1. The command reads `environments/<name>.yaml`.
2. When there is no such file, it takes the name equal to `<name>` ignoring case, or else the names that contain it. A
   value with `*` or `?` is a mask for the whole name.
3. When one name matches, it shows that file. When several match, it lists them, and you specify one of them.

The repository, the branch, and the token are the same as for the list of environments, and the command accepts
`ref=`, `url=`, and `project=` too. The answer is a heading that names the file, and the file as it is:

````text
Current environment (PIPELINE_RUNTIME_CONFIG) `atp3prod_dyn-CI-Ivory`: file `environments/atp3prod_dyn-CI-Ivory.yaml` in https://gitlab.example.com, project 7, branch main.

```yaml
name: CI-Ivory
```
````

The file is not masked: a password or a key that it holds appears in the chat and goes to the model.

## Set the environment of the pipeline

The environment of the pipeline is the value of `PIPELINE_RUNTIME_CONFIG` in `variables` of
`.atp-assistant/config.json`: `environments/<filename>`.

| You write                                  | Command                              |
| ------------------------------------------ | ------------------------------------ |
| Set the pipeline environment to `CI-Ivory` | `/atp-set-environment name=CI-Ivory` |
| Change the pipeline config to `CI-Ivory`   | `/atp-set-environment name=CI-Ivory` |
| Run the test case `X` on `CI-Ivory`        | `/atp-run-tests test=X env=CI-Ivory` |

The name is searched as for the description of an environment:

- When one environment is found, `PIPELINE_RUNTIME_CONFIG` is set to its file. The variable is added when the config has
  none. The agent does not ask for a confirmation.
- When several match, the agent lists them and changes nothing until you choose one.
- When none matches, nothing changes.

The script writes only this one value. The file is rewritten as JSON with its indentation and line ends. The other
values stay, but a layout of your own, such as a list written on one line, is not kept.

When you ask to run a test case on an environment, the agent sets the environment first and then
[runs the test](#run-tests), which asks before the run as described there. The value stays in the config, also
when you decline it.

The repository, the branch, and the token are the same as for the list of environments, and the command accepts
`ref=`, `url=`, and `project=` too.

## Run tests

A run starts the GitLab pipeline of your project with the variables of the config. Test cases that generate test data
are run the same way. The settings are described under [Running tests](../README.md#running-tests) in the `README`.

| You write                                | Command                                             |
| ---------------------------------------- | --------------------------------------------------- |
| Run the test case `Create customer`      | `/atp-run-tests test="Create customer"`             |
| Run the scope `regression` on `CI-Ivory` | `/atp-run-tests scope=regression env=CI-Ivory`      |
| Generate domestic customers              | `/atp-run-tests test="Generate domestic customers"` |

Before the first run of a conversation, the agent shows the config and the variables of the run, and asks whether to
start or to change something first. Before a later run, it shows the variables and asks you to confirm. To start later
runs without a question, say "don't ask before running tests", or type `/atp-config RUN_TESTS_CONFIRM=false`.

The variables of the run come first as a table of `Parameter` and `Value`, with the variables that this request
changes marked, and with `<not sent>` where the config leaves a value empty. Then the agent starts the pipeline and
keeps the table up to date while it runs: the status, the pipeline link, the time waited, the variables, and the
identifiers found so far. The runner log comes as a link as soon as the run ID is known, not when the pipeline ends.
A narrow console can wrap the long `RUNNER <url>` progress line of the script; the full URL is in the result and in
the live report. With the
[search for business identifiers](../README.md#search-for-business-identifiers) configured, each identifier is
reported while the pipeline runs. Without it, the agent says that no identifiers were searched for. How the search
works, step by step, is in [the search for business identifiers, step by step](search-business-identifiers.md), and
the same walk as diagrams is in [search-business-identifiers-diagramm.md](search-business-identifiers-diagramm.md).

When the pipeline ends, the answer is a result table with the status, the pipeline link, the time waited, the test case
or the scope, the environment, the repositories and branches, the Jira and Webex settings, the identifier search, the
runner log, and the identifiers. Failed jobs come in their own table, and so do the identifiers, when there are any.
When the run does not start, the answer is one table of `Field` and `Value` with the error and the remedy.

The script keeps the current report of each run in `.atp-assistant/runs/`, in a file of its own that the plan of the
run names in `state_file`, so you can read it while the run continues and after the chat is closed. While the script
runs, the agent reads the file at least every 30 seconds and reports each new identifier from it, so the identifiers
reach you before the pipeline ends even when your tool shows the output of a running command only at its end.
The script rewrites the file after every progress line. A value that you give in a
request is used for that run only, except the environment, which is saved in the config.

To get the identifiers as links to the objects on your servers, type `/atp-config BUSINESS_IDS_AS_LINKS=true`, and
set up the templates and `EXTRA_VARS` as
[Links to the business identifiers](../README.md#links-to-the-business-identifiers) describes. Before the run, the
agent names the configuration file that gives the addresses, shows each template with its link, and warns when the
name of the file differs from the name of the environment of the pipeline. When a template has a property without
a value, the agent says which one, and the run does not start.

The command takes `test=`, `scope=`, or `type=` with `name=`, and optionally `env=`, `branch=`, `repo=`, `jira=`,
`webex=`, and any other variable as `NAME=value`. `/atp-run-tests help` prints them.

Versions before 0.8.0 did not run tests: tdm-test-data-assistant did, with `/tdm-generate`. If that package is still
installed with its generation skill, use `/atp-run-tests` to run tests with this one.

## Usage recording

Each task of this package records one usage event, locally by default. The event names the package, its version,
the skill, the machine, and the operating-system user, and carries no argument values, paths, or project names.
The upload to the internal collector turns off with the environment variable `AGENT_USAGE_UPLOAD=off`. Where the
events are, and what else they hold: [Usage telemetry](../../../docs/design/usage-telemetry.md).

## Errors

| Error                         | Meaning and remedy                                                                                                                                      |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `repo_missing`                | No repository. Give `repo=<url>`, or set `ATP_TESTS_GIT_REPO_URL` in `variables` of the config.                                                         |
| `repo_inaccessible`           | GitLab answered 401, 403, or 404: the repository doesn't exist, or the token is missing or can't read it.                                               |
| `tests_folder_missing`        | The repository or the branch has no tests folder (`TESTS_FOLDER`), or the branch doesn't exist.                                                         |
| `folder_not_found`            | No folder with the given name or path under the tests folder.                                                                                           |
| `server_unreachable`          | The script can't reach GitLab. Check the URL and the network.                                                                                           |
| `too_many_pages`              | A listing has more than 500 pages. Narrow the request, for example to one folder.                                                                       |
| `gitlab_settings_missing`     | `GITLAB_URL`, `GITLAB_PROJECT_ID`, or `GITLAB_REF` is missing. Set it in the config; the environment commands also take `url=`, `project=`, and `ref=`. |
| `environments_folder_missing` | Environments only: the pipeline repository or the branch has no `environments` folder.                                                                  |
| `runtime_config_missing`      | No current environment. Set `PIPELINE_RUNTIME_CONFIG` in `variables`, or give `name=`.                                                                  |
| `local_root_missing`          | No folder of the local tests. Set it with `/atp-set-local-folder path=<folder>`.                                                                        |
| `local_root_invalid`          | The folder of the local tests does not exist or lacks the files, as the message says.                                                                   |
| `test_not_found`              | Local run: no test file has the name. The message lists similar ones.                                                                                   |
| `test_ambiguous`              | Local run: several test files have the name. Give the path in the tests folder.                                                                         |
| `environment_missing`         | Local run: several environment configurations, and none named. Give `env=<name>`.                                                                       |
| `environment_not_found`       | Local run: no file fits the name, or the folder lacks the file that `EXTRA_VARS` names.                                                                 |
| `environment_ambiguous`       | Local run: several environment configurations fit the name. Specify one.                                                                                |
| `environment_unreadable`      | Local run: the environment configuration is not a JSON file in UTF-8.                                                                                   |
| `playwright_config_missing`   | Local run: no `playwright.config.ts` in the tests folder or above it.                                                                                   |
| `playwright_missing`          | Local run: run `npm install` and `npx playwright install` in the folder named.                                                                          |
| `node_missing`                | Local run: Node.js is not installed or not in `PATH`.                                                                                                   |
| `run_failed`                  | Local run: Playwright could not be started, or the log folder could not be written.                                                                     |
| `local_changes`               | Updating: files have changes that are not committed. Commit or put them away, then update again.                                                        |
| `local_diverged`              | Updating: the branch has local commits and new ones in the repository. Join them with Git.                                                              |
| `branch_differs`              | Updating: another branch is checked out. Name the branch with `branch=`.                                                                                |
| `branch_missing`              | Updating: the repository has no such branch.                                                                                                            |
| `local_root_not_a_clone`      | Updating: the folder holds files and is not a clone. Give an empty or a new folder.                                                                     |
| `local_root_other_repo`       | Updating: the folder is a clone of another repository.                                                                                                  |
| `git_missing`                 | Updating: Git is not installed or not in `PATH`.                                                                                                        |
| `git_failed`, `git_timeout`   | Updating: Git stopped, as the message says. Check the network, the branch, and the token.                                                               |
| `config_missing`              | Setting the environment or the local folder, and running tests in the pipeline or locally: there is no `.atp-assistant/config.json`. Create it.         |
| `config_unreadable`           | The config can't be read, or it or its `variables` is not a JSON object. Fix the file.                                                                  |
| `config_unwritable`           | The config can't be written. Check that it is not read-only or locked.                                                                                  |
| `environment_file_missing`    | The branch, or the file that `PIPELINE_RUNTIME_CONFIG` names, does not exist. Check the value and `GITLAB_REF`.                                         |
| `config_incomplete`           | Running tests: the keys of the search for identifiers are incomplete or wrong, as the message says.                                                     |
| `invalid_pattern`             | Running tests: a pattern of the search is not a usable regular expression.                                                                              |
| `bad_argument`                | Running tests or changing the config: a value was not given as `NAME=value`.                                                                            |
| `invalid_variables`           | Running tests: a variable is unknown, empty, or not `true` or `false`. Nothing was started.                                                             |
| `invalid_link_template`       | Running tests: `BUSINESS_ID_LINK_TEMPLATES` is empty or wrong, or names a secret property. Fix it in the file.                                          |
| `env_config_unresolved`       | Running tests: the links can't be built from `EXTRA_VARS` and the environment configuration, as the message says.                                       |
| `repo_url_invalid`            | A repository URL, such as `ATP_TESTS_GIT_REPO_URL`, has no host, group, and project. Correct it.                                                        |
| `token_missing`               | Running tests: no token. Set `GITLAB_TOKEN` or fill `.atp-assistant/gitlab-token`.                                                                      |
| `http_error`                  | GitLab refused the request. A 401 or 403 usually means that the token is wrong or may not run pipelines.                                                |
| `timeout`, `poll_failed`      | The pipeline was started and may still be running. Open its link; the skill cannot stop it.                                                             |
| `timeout`, local run          | The local run was stopped after 30 minutes. The log holds its output.                                                                                   |
| `unknown_key`                 | Changing the config: the key is unknown, or it is changed in the file by hand, as the message says.                                                     |
| `invalid_value`               | A value is not allowed for its key, such as `BUSINESS_IDS_AS_LINKS` other than `true` or `false`. Nothing was changed or started.                       |

A request that matches no test file or no environment is not an error: the answer says that nothing was found.
