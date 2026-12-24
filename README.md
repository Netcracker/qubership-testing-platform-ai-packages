# qubership-testing-platform-ai-packages

APM packages with skills and instructions for AI agents that work on the Qubership Testing Platform. Each package lives
in its own folder under `agent-packages/` and installs on its own.

## Packages

| Package                                                                                     | Purpose                                                                                           |
| ------------------------------------------------------------------------------------------- |---------------------------------------------------------------------------------------------------|
| [atp-tests-assistant](agent-packages/atp-tests-assistant/README.md)                         | Lists and runs the project's tests in its GitLab pipeline or locally                              |
| [allure-results-compare](agent-packages/allure-results-compare/README.md)                   | Lists the runs of Allure results, local or on S3, and compares the results of two runs            |
| [seagull-diameter-scenarios](agent-packages/seagull-diameter-scenarios/README.md)           | Turns recorded Diameter requests and responses into Seagull scenarios                             |
| [file-compare](agent-packages/file-compare/README.md)                                       | Compares two files and reports the differences by format coordinates                              |
| [agent-usage](agent-packages/agent-usage/README.md)                                         | Records the usage of the tasks of the packages that depend on it; they pull it in as a dependency |

## Install a package

Run `apm install` in the folder in which you start your agent.

### Released packages

Install a released package pinned to its release tag. A tag carries the package name as a prefix:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant#atp-tests-assistant-v0.17.3
```

### Packages from `main`

To install the state of the `main` branch instead of a release, replace the tag with `main`:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/<package>#main
```

The steps for each package are in its `README` and user guide.

## Former paired packages

`atp-tests-assistant`, `allure-results-compare`, and `file-compare` used to ship with a `-opencode` sibling that
held their slash commands for OpenCode, which does not show skills in its slash menu. They now carry their commands
in their own packages, and one installation serves every harness, including OpenCode. Remove a remaining installation
of a former sibling with `apm uninstall <sibling>` before you install the base package: both installs deploy the same
skills, and the set mixes two versions of them.
