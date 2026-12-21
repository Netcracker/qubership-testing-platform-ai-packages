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

Run `apm install` in the folder in which you start your agent.

### Released packages

Install a released package pinned to its release tag. A tag carries the package name as a prefix, and paired
packages keep their version numbers independent:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant#atp-tests-assistant-v0.17.3
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant-opencode#atp-tests-assistant-opencode-v1.4.0
```

### Packages from `main`

To install the state of the `main` branch instead of a release, replace the tag with `main`:

```bash
apm install --target claude Netcracker/qubership-testing-platform-ai-packages/agent-packages/<package>#main
```

The steps for each package are in its `README` and user guide.

## Paired packages

Three packages ship in pairs. A `-opencode` package holds the slash commands of its base package for OpenCode,
which does not show skills in its slash menu:

| Base package             | OpenCode sibling                  |
| ------------------------ | --------------------------------- |
| `atp-tests-assistant`    | `atp-tests-assistant-opencode`    |
| `allure-results-compare` | `allure-results-compare-opencode` |
| `file-compare`           | `file-compare-opencode`           |

Each `-opencode` package declares its base package as a dependency with `git: parent`. APM resolves that dependency
to the same ref (tag, branch, or commit) from which the `-opencode` package itself was installed, so the base
package always arrives from the same commit as the sibling. From this follow the install rules:

- Install exactly one package of a pair: the `-opencode` package on OpenCode, the base package on every other
  harness. One install line deploys both sides of the pair, because the `-opencode` package pulls the base
  package from the same ref.
- Never install the two packages of a pair from different refs. If you pin the base package to one tag and the
  `-opencode` package to a tag on a different commit, APM deploys the base package twice, and the installed set
  mixes two versions of the same skills. If you do install both lines, both must name the same ref.
- Do not align the version numbers of a pair. The numbers are independent, and the pairing is carried by the
  ref, not by the numbers.
