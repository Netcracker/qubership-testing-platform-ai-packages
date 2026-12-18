# qubership-testing-platform-ai-packages

APM packages with skills and instructions for AI agents that work on the Qubership Testing Platform. Each package lives
in its own folder under `agent-packages/` and installs on its own.

## Packages

| Package                                                                                     | Purpose                                                                                |
| ------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------                  |
| [atp-tests-assistant](agent-packages/atp-tests-assistant/README.md)                         | Lists and runs the project's tests in its GitLab pipeline or locally                   |
| [atp-tests-assistant-opencode](agent-packages/atp-tests-assistant-opencode/README.md)       | The commands of atp-tests-assistant for OpenCode                                       |
| [allure-results-compare](agent-packages/allure-results-compare/README.md)                   | Lists the runs of Allure results, local or on S3, and compares the results of two runs |
| [allure-results-compare-opencode](agent-packages/allure-results-compare-opencode/README.md) | The commands of allure-results-compare for OpenCode                                    |
| [seagull-diameter-scenarios](agent-packages/seagull-diameter-scenarios/README.md)           | Turns recorded Diameter requests and responses into Seagull scenarios                  |
| [file-compare](agent-packages/file-compare/README.md)                                       | Compares two files and reports the differences by format coordinates                   |
| [file-compare-opencode](agent-packages/file-compare-opencode/README.md)                     | The commands of file-compare for OpenCode                                              |

## Install a package

Run `apm install` in the folder in which you start your agent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/<package>#main
```

The steps for each package are in its `README` and user guide.
