"""Run test files, or the tests of a tag, with Playwright from the local copy of the tests.

  run_local_tests.py (--test NAME ... | --scope TAG) [--env NAME] [--var NAME=value ...]
                     [--ui] [--repeat N] [--timeout SECONDS]          show the plan only
  run_local_tests.py ... --yes                                        run

The folder is LOCAL_ROOT_FOLDER of the config. --test names a *.ts file of TESTS_FOLDER,
and --scope is a tag, passed to Playwright as -g "@TAG". --env names a *.json file of
ENV_CONFIGURATION_FOLDER. Without it, the file is the one that
ENV_CONFIGURATION_TEMPLATE_FILENAME in "variables.EXTRA_VARS" of the config names, or
else the only file of the folder. The content of that file goes to the tests unchanged,
in the variable ATP_ENVGENE_CONFIGURATION; the variable exists only in the process of
Playwright, and the content is never printed. --var sets one more variable of that
process. The variable that holds the GitLab token is removed from it.

Playwright is started with node and node_modules/@playwright/test/cli.js, without a
shell, in the nearest folder from the tests folder up that holds a Playwright config.
Nothing is installed.

The plan reports "confirm": the agent asks the user before --yes only when it is true.
RUN_TESTS_CONFIRM false switches it off, and so does a run that repeats the last one
started with --yes: the same folder, tests, environment file and content, variables,
--ui, and --repeat. Only a hash of these is kept, in .atp-assistant/local-run.json.

The output of Playwright goes to a file in .atp-assistant/logs. Progress lines go to
stderr, and the result is one JSON object on stdout, also for an error. When
BUSINESS_ID_PATTERNS of the config is filled, each identifier in the output is reported as
"FOUND <name>=<value>", and with BUSINESS_IDS_AS_LINKS true also as
"LINK <name>=<value> <url>", from the same environment file. With --ui the output stays in
the window of Playwright, so nothing is searched and there is no time limit.

Without --yes:
  {"ok": true, "started": false, "confirm": true, "same_as_last": false,
   "folder": "...", "tests": ["a.spec.ts"], "scope": null, "environment": "dev.json",
   "environment_source": "EXTRA_VARS", "variables": {}, "ui": false, "repeat": 1,
   "discovery": {"enabled": true, "searches": ["customerId"]}}
"environment_source" is "--env", "EXTRA_VARS", or "only file".
With --yes:
  {"ok": true, "started": true, "succeeded": false, "exit_code": 1, "duration_seconds": 12,
   "log_file": "...", "summary": ["1 failed"], "found": {"customerId": []},
   "discovery": {...}, "tail": ["..."], "hint": "..."}
"tail" is there for a failed run only, "found" when the search is on, "links" when the
links are, and "hint" when a browser of Playwright is not installed.

Error codes: config_missing, config_unreadable, local_root_missing, local_root_invalid
(with "problems"), test_not_found, test_ambiguous, environment_missing,
environment_not_found, environment_ambiguous, environment_unreadable,
playwright_config_missing, playwright_missing, node_missing, bad_argument, invalid_value,
invalid_pattern, invalid_link_template, env_config_unresolved, run_failed, timeout (with
"log_file", and "found" when the search is on). A wrong command line exits with 2. Python
3.9+, standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import NamedTuple

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "atp-common" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the script folder out
common = importlib.import_module("atp_common")
common.record_usage("atp-local-tests-run", "run_local_tests.py")
business_ids = importlib.import_module("business_ids")
id_links = importlib.import_module("id_links")
selection = importlib.import_module("local_selection")
playwright = importlib.import_module("playwright_process")

# The variable in which the tests expect the content of the environment configuration.
ENV_VARIABLE = "ATP_ENVGENE_CONFIGURATION"
VARIABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
STATE_FILE = "local-run.json"
LOGS_FOLDER = "logs"
LOGS_KEPT = 20
JS_SPECIAL = re.compile(r"[.*+?^${}()|\[\]\\]")
# An HTML report that opens by itself serves it until someone stops it.
FIXED_VARIABLES = {"PLAYWRIGHT_HTML_OPEN": "never", "PW_TEST_HTML_REPORT_OPEN": "never", "FORCE_COLOR": "0"}


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="Run tests with Playwright from the local copy of the tests.")
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--test", dest="tests", action="append", help="name of a test file; repeat for more")
    what.add_argument("--scope", help="tag of the tests, with or without @")
    parser.add_argument("--env", help="name of the environment configuration")
    parser.add_argument("--var", dest="variables", action="append", default=[], help="NAME=value; repeat for more")
    parser.add_argument("--ui", action="store_true", help="open the UI mode of Playwright")
    parser.add_argument("--repeat", type=int, default=1, help="how many times to run each test")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds to wait for the run to end")
    parser.add_argument("--yes", action="store_true", help="run; without it only show the plan")
    args = parser.parse_args(argv)
    if args.repeat < 1 or args.timeout <= 0:
        parser.error("--repeat and --timeout must be positive")
    if args.scope is not None and not args.scope.strip().strip("@"):
        parser.error("--scope must not be empty")
    return args


def read_given_variables(items):
    """Return {name: value} of the NAME=value strings, or fail."""
    variables = {}
    for item in items:
        name, separator, value = item.partition("=")
        if not separator or not VARIABLE_NAME.fullmatch(name):
            common.fail("bad_argument", f"--var '{item}' is not NAME=value.")
        if name.upper() == ENV_VARIABLE:
            common.fail("bad_argument", f"{name} gets the environment configuration. Choose it with --env.")
        variables[name] = value
    return variables


class Request(NamedTuple):
    """What one run executes, and with what.

    working is the folder in which Playwright starts, and cli its command-line script.
    tests are paths in the tests folder, and empty for a run of the tag scope.
    environment is the path of the environment configuration, source what chose it, and
    text its content.
    """

    working: Path
    cli: Path
    tests: list
    scope: str
    environment: Path
    source: str
    text: str
    variables: dict


def read_environment(path):
    """Return the content of the environment configuration, or fail; the message does not quote it."""
    try:
        text = path.read_bytes().decode("utf-8-sig")
        json.loads(text)
    except OSError as exc:
        return common.fail("environment_unreadable", f"Cannot read {path}: {exc.strerror}.")
    except ValueError:
        return common.fail("environment_unreadable", f"{path} is not a JSON file in UTF-8.")
    return text


def build_request(args, config):
    """Return the Request of the command line, or fail."""
    root = common.local_root(config).resolve()
    contents = common.read_local_root(root, config)
    if contents.problems:
        message = " ".join([f"The folder {root} cannot run the tests.", *contents.problems])
        common.fail("local_root_invalid", message, problems=contents.problems)
    tests = selection.find_tests(args.tests, contents.tests) if args.tests else []
    extra_vars = common.read_variables(config).get(id_links.EXTRA_VARS_KEY)
    filename, source = selection.choose_environment(args.env, extra_vars, contents.configurations)
    environment = root / common.read_folder(config, common.CONFIGURATION_FOLDER_KEY) / filename
    working = selection.find_working_folder(root, common.read_folder(config, common.TESTS_FOLDER_KEY))
    return Request(
        working=working,
        cli=selection.find_cli(root, working),
        tests=tests,
        scope="@" + args.scope.strip().lstrip("@") if args.scope else "",
        environment=environment,
        source=source,
        text=read_environment(environment),
        variables=read_given_variables(args.variables),
    )


def file_pattern(path):
    """Return the regular expression with which Playwright selects the file at path and no other.

    path is relative to the folder in which Playwright starts. Playwright matches the
    expression against the absolute path, whose separators depend on the system.
    """
    parts = (JS_SPECIAL.sub(lambda match: "\\" + match.group(0), part) for part in path.parts)
    return "".join(r"[\\/]" + part for part in parts) + "$"


def playwright_arguments(args, config, request):
    """Return the arguments of Playwright for the run."""
    folder = common.local_root(config).resolve() / common.read_folder(config, common.TESTS_FOLDER_KEY)
    arguments = ["test", *(file_pattern((folder / name).relative_to(request.working)) for name in request.tests)]
    if request.scope:
        arguments += ["-g", request.scope]
    if args.repeat > 1:
        arguments.append(f"--repeat-each={args.repeat}")
    return [*arguments, "--ui"] if args.ui else arguments


class Search(NamedTuple):
    """The search for business identifiers of a run.

    patterns maps a name to its compiled pattern, and is empty when nothing is searched,
    which off then explains. links is id_links.Links, or None.
    """

    patterns: dict
    links: object
    off: str = ""

    def plan(self):
        """Return the "discovery" object of a result."""
        if not self.patterns:
            return {"enabled": False, "message": self.off}
        links = {"links": self.links.plan()} if self.links else {}
        return {"enabled": True, "searches": list(self.patterns), **links}


def read_search(args, config, request):
    """Return the Search of the run, or fail for a wrong pattern or a link that cannot be built."""
    value = config.get(business_ids.PATTERNS_KEY)
    if not value:
        off = f"No search for business identifiers: {business_ids.PATTERNS_KEY} is not set."
        return Search({}, None, off)
    if args.ui:
        return Search({}, None, "No search for business identifiers: in UI mode the output stays in the window.")
    try:
        patterns = business_ids.compile_patterns(value)
    except business_ids.SettingsError as exc:
        return common.fail(exc.code, str(exc))
    if not common.read_links_switch(config):
        return Search(patterns, None)
    templates = config.get(common.LINK_TEMPLATES_KEY, common.DEFAULT_LINK_TEMPLATES)
    try:
        checked = id_links.check_templates(templates)
        outcomes = id_links.resolve(checked, request.text, str(request.environment))
    except id_links.LinkError as exc:
        remedy = f"Nothing was started. To run without links, set {common.LINKS_KEY} to false."
        extra = {"templates": exc.templates} if exc.templates else {}
        return common.fail(exc.code, f"{exc}. {remedy}".replace("..", "."), **extra)
    return Search(patterns, id_links.Links(str(request.environment), outcomes))


def signature(args, request):
    """Return a hash of everything that makes two runs the same one."""
    described = [
        str(request.working),
        request.tests,
        request.scope,
        str(request.environment),
        request.text,
        sorted(request.variables.items()),
        args.ui,
        args.repeat,
    ]
    return hashlib.sha256(json.dumps(described).encode("utf-8")).hexdigest()


def last_signature(config):
    """Return the hash of the last run started with --yes, or ""."""
    try:
        state = json.loads((Path(config["CONFIG_DIR"]) / STATE_FILE).read_text(encoding="utf-8"))
        return str(state.get("last", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def save_signature(config, value):
    """Remember the hash of a run; without it, the next run asks again."""
    try:
        (Path(config["CONFIG_DIR"]) / STATE_FILE).write_text(json.dumps({"last": value}) + "\n", encoding="utf-8")
    except OSError as exc:
        progress(f"Cannot remember this run, so the next one asks again: {exc}")


def progress(line):
    """Print a progress line to stderr."""
    print(line, file=sys.stderr, flush=True)


def describe_request(args, request, search):
    """Return the fields of the plan that describe the run."""
    return {
        "folder": str(request.working),
        "tests": request.tests,
        "scope": request.scope or None,
        "environment": request.environment.name,
        "environment_source": request.source,
        "variables": {
            name: "hidden" if common.SECRET_NAME.search(name) else value for name, value in request.variables.items()
        },
        "ui": args.ui,
        "repeat": args.repeat,
        "discovery": search.plan(),
    }


def child_environment(config, request):
    """Return the variables of the process of Playwright."""
    token_variable = str(config.get("GITLAB_TOKEN_ENV") or common.DEFAULT_TOKEN_ENV).upper()
    env = {name: value for name, value in os.environ.items() if name.upper() != token_variable}
    return {**env, **FIXED_VARIABLES, **request.variables, ENV_VARIABLE: request.text}


class Reporter:
    """Report the progress and the new business identifiers of the output, line by line."""

    def __init__(self, search):
        """Create a reporter for a Search."""
        self.search = search
        self.found = {name: [] for name in search.patterns}

    def __call__(self, line):
        """Report what one line of the output holds."""
        if playwright.PROGRESS.match(line) or playwright.SUMMARY.match(line):
            progress(line.strip())
        for name, pattern in self.search.patterns.items():
            for value in business_ids.find_values(pattern, line):
                if value not in self.found[name]:
                    self.found[name].append(value)
                    self.announce(name, value)

    def announce(self, name, value):
        """Print a new identifier, and one line for each link to it."""
        progress(f"{business_ids.FOUND_PREFIX} {name}={value}")
        for link in self.search.links.make(value) if self.search.links else []:
            progress(f"{business_ids.LINK_PREFIX} {name}={value} {link}")

    def report(self):
        """Return the result fields of the search: none when nothing is searched."""
        if not self.found:
            return {}
        if not self.search.links:
            return {"found": self.found}
        make = self.search.links.make
        links = {name: {value: make(value) for value in values} for name, values in self.found.items()}
        return {"found": self.found, "links": links}


def new_log_file(config):
    """Return the path of a new log file; keep the last LOGS_KEPT, and keep all of them out of Git."""
    folder = Path(config["CONFIG_DIR"]) / LOGS_FOLDER
    try:
        folder.mkdir(exist_ok=True)
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")
        for old in sorted(folder.glob("local-run-*.log"))[: 1 - LOGS_KEPT]:
            old.unlink()
    except OSError as exc:
        common.fail("run_failed", f"Cannot prepare the folder of the logs {folder}: {exc}")
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**9:09d}"
    return folder / f"local-run-{stamp}.log"


def run_tests(args, config, request, search):
    """Run Playwright and exit with the result."""
    node = shutil.which("node")
    command = [node, str(request.cli), *playwright_arguments(args, config, request)]
    log_file = new_log_file(config)
    reporter = Reporter(search)
    progress(f"Running Playwright in {request.working}. Log: {log_file}")
    started = time.monotonic()
    try:
        limit = 0 if args.ui else args.timeout
        launch = playwright.Launch(request.working, child_environment(config, request), limit)
        outcome = playwright.run(command, launch, log_file, reporter)
    except OSError as exc:
        common.fail("run_failed", f"Cannot run Playwright: {exc}", log_file=str(log_file))
    if outcome.timed_out:
        message = f"The run did not end in {int(args.timeout)} s and was stopped."
        common.fail("timeout", message, log_file=str(log_file), summary=outcome.summary, **reporter.report())
    result = {
        "started": True,
        "succeeded": outcome.exit_code == 0,
        "exit_code": outcome.exit_code,
        "duration_seconds": int(time.monotonic() - started),
        "log_file": str(log_file),
        "summary": outcome.summary,
        "discovery": search.plan(),
        **reporter.report(),
    }
    if outcome.exit_code:
        result["tail"] = outcome.tail
    if outcome.no_browser:
        result["hint"] = f"A browser of Playwright is missing. Run 'npx playwright install' in {request.working}."
    common.succeed(**result)


def main():
    """Show the plan of a local run, or run it."""
    args = parse_arguments()
    common.use_utf8_output()
    common.report_errors_on_stdout()
    config = common.load_config()
    if not config:
        common.fail("config_missing", "No .atp-assistant/config.json. Create it with /atp-config.")
    confirm = common.read_confirm(config)
    request = build_request(args, config)
    if not shutil.which("node"):
        common.fail("node_missing", "Node.js is not installed or not in PATH.")
    search = read_search(args, config, request)
    current = signature(args, request)

    if not args.yes:
        repeated = current == last_signature(config)
        common.succeed(
            started=False,
            confirm=confirm and not repeated,
            same_as_last=repeated,
            **describe_request(args, request, search),
        )

    save_signature(config, current)
    run_tests(args, config, request, search)


if __name__ == "__main__":
    main()
