# atp-tests-assistant-opencode user guide

Use this package for OpenCode only. For Claude Code, Codex, and Cursor, install `atp-tests-assistant` itself: the
commands of this package would appear next to the skills with the same names.

## Install

Run `apm install` in the folder in which you start OpenCode:

```bash
apm install --target opencode Netcracker/qubership-testing-platform-ai-packages/agent-packages/atp-tests-assistant-opencode
```

The command installs from the default branch. To install a release, add `#<tag>` to the end of the command. The main
package then comes from the same tag.

APM writes the commands to `.opencode/commands/` and the skills to `.agents/skills/`. Run `apm compile` once, so that
the instruction of the main package reaches `AGENTS.md`. OpenCode reads the commands, the skills, and the config as
they are, so it needs no restart; restart it only when a command does not appear in the `/` menu.

To check the installation without GitLab, type `/atp-run-tests help`. The command prints its syntax and sends no
request.

## Use

The settings, the token, the commands, and the errors are those of the main package. Follow its
[user guide](../../atp-tests-assistant/docs/user-guide.md). A run of the pipeline shows the plan, the progress, and the
result as tables; see [Report of a run](../../atp-tests-assistant/README.md#report-of-a-run) of the main package.

To write the config from a file, copy the
[example config](../../atp-tests-assistant/docs/config.example.json) of the main package, and fill it as
[Start from the example config](../../atp-tests-assistant/docs/user-guide.md#start-from-the-example-config)
describes.
