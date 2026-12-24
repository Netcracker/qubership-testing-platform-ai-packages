"""Run a test case or a scope in the project's GitLab pipeline, and wait until it ends.

The pipeline checks out the test cases and runs them. Test cases that generate test data
are run the same way. The script takes the pipeline variables from "variables" of
.atp-assistant/config.json, replaces the ones given with --set, and starts the pipeline
with POST /api/v4/projects/<id>/pipeline. It then polls the pipeline until it ends.
Progress lines go to stderr, and the result is one JSON object on stdout, also for an
error.

  run_tests.py [--set VARIABLE=value ...]        show the variables only
  run_tests.py [--set VARIABLE=value ...] --yes  start and wait

The plan of a preflight names the file of the live report in state_file, a fresh
.atp-assistant/runs/last-run-<id>.md per preflight. The agent passes it back with
--state-file on --yes; the run keeps the report in that file and prints
"STATE_FILE <path>" when the file is created. --yes without --state-file writes
the shared .atp-assistant/runs/last-run.md.

Config keys: GITLAB_URL, GITLAB_PROJECT_ID, and GITLAB_REF (the branch to run the pipeline
from), and RUN_TESTS_CONFIRM: true, the default, or false. The result without --yes
reports it as "confirm", which tells the agent whether to ask the user before it runs the
script with --yes; the script itself asks nothing.
The token comes from the environment variable named by GITLAB_TOKEN_ENV (default
GITLAB_TOKEN) or, when that variable is empty, from the first line of
.atp-assistant/gitlab-token. The token is never printed.

The variables are checked before anything is sent: --set names an existing variable;
ATP_TESTS_GIT_REPO_URL, EXECUTION_TYPE, and EXECUTION_NAME are not empty;
ENABLE_JIRA_INTEGRATION and SEND_WEBEX_NOTIFICATION are true or false. The values of
EXECUTION_TYPE and EXECUTION_NAME are not checked. A variable with an empty value is not
sent, so the pipeline keeps the default that its project sets for it.

While it waits, the script can also search the logs for business identifiers and report
each one as soon as it appears, with a progress line "FOUND <name>=<value>". The search is
described in downstream_ids.py: ORCHESTRATOR_URL switches it on, and it then needs
DOWNSTREAM_STAGE, RUN_ID_PATTERN, and BUSINESS_ID_PATTERNS. A search that cannot go on
never stops the wait for the pipeline.

With the search on and BUSINESS_IDS_AS_LINKS true, each identifier also gets the links
that id_links.py describes, as progress lines "LINK <name>=<value> <url>". Their
properties are read from the test repository before the pipeline starts, also without
--yes, and a link that cannot be built starts nothing.

Without --yes:
  {"ok": true, "started": false, "confirm": true, "ref": "main", "variables": {...},
   "changed": ["EXECUTION_NAME"], "state_file": ".atp-assistant/runs/last-run-<id>.md",
   "discovery": {"enabled": true, "searches": ["customerId"], "timeout_seconds": 420}}
With --yes, when the pipeline ends:
  {"ok": true, "started": true, "succeeded": false,
   "pipeline": {"id": 7, "status": "failed", "web_url": "..."},
   "variables": {...}, "waited_seconds": 190,
   "failed_jobs": [{"name": "...", "stage": "...", "web_url": "..."}],
   "found": {"customerId": ["9177834604613948718"]},
   "discovery": {"reached": "runner_log", "downstream_pipeline_id": 8,
                 "run_id": "bed125d0-..."}}
With the links on, "discovery" of the plan also has "links": {"file": "...",
"templates": [{"template": "...", "link": "..."}]}, with "warning" when the names of
the environment and the file differ, and the result has "links":
{"customerId": {"<value>": ["<url>"]}}. When a template gives no link, the error
env_config_unresolved has "templates" too, each with "link", "missing", or "problem".
"found" is there only when the search is on. "reached" is the last step that worked:
start, downstream_pipeline, job, run_id, or runner_log; the identifiers are searched in
the runner log only. A search that stopped adds "stopped" (timeout, errors, duplicate_jobs, or
runner_log_missing) and "message" to "discovery". When the value group of RUN_ID_PATTERN can capture
the characters that follow the run ID, "discovery" carries "warning" in the plan and in every result.
When the search is off, "discovery" is
{"enabled": false, "message": "..."} in every result, so that a result without "found"
does not read as "nothing was found".

Error codes: config_missing, config_unreadable, config_incomplete, invalid_pattern,
gitlab_settings_missing, bad_argument, invalid_value, invalid_variables (with "problems"), token_missing,
invalid_link_template, env_config_unresolved, repo_url_invalid,
http_error (with "status"), server_unreachable, timeout and poll_failed (both with
"pipeline", and with "found" and "discovery" when the search is on; the pipeline keeps
running). A wrong command line exits with 2. Python 3.9+, standard library only.
"""

import argparse
import functools
import importlib
import json
import os
import re
import sys
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "atp-common" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves the script folder out
common = importlib.import_module("atp_common")
common.record_usage("atp-tests-run", "run_tests.py")
ids = importlib.import_module("downstream_ids")
id_links = importlib.import_module("id_links")

SETTINGS = ("GITLAB_URL", "GITLAB_PROJECT_ID", "GITLAB_REF")
NOT_EMPTY = ("ATP_TESTS_GIT_REPO_URL", "EXECUTION_TYPE", "EXECUTION_NAME")
BOOLEANS = ("ENABLE_JIRA_INTEGRATION", "SEND_WEBEX_NOTIFICATION")
FINISHED = ("success", "failed", "canceled", "skipped", "manual")
SEARCH_OFF = {
    "enabled": False,
    "message": "No search for business identifiers: ORCHESTRATOR_URL is not set in .atp-assistant/config.json.",
}
POLL_FAILURES_ALLOWED = 3
STATE_FOLDER = ".atp-assistant/runs"
DEFAULT_STATE_FILE = "last-run.md"
STATE_FILE_PATTERN = re.compile(r"last-run[A-Za-z0-9._-]*\.md\Z")


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="Run a test case or a scope in the GitLab pipeline.")
    parser.add_argument("--set", dest="sets", action="append", default=[], help="VARIABLE=value; repeat for more")
    parser.add_argument("--yes", action="store_true", help="start the pipeline; without it only show the variables")
    parser.add_argument("--interval", type=float, default=30, help="seconds between two status requests")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds to wait for the pipeline to end")
    parser.add_argument(
        "--state-file",
        dest="state_file",
        default=None,
        help="file of the live report relative to the project folder, as the plan names it in state_file",
    )
    return parser.parse_args(argv)


def progress(line):
    """Print a progress line to stderr."""
    print(line, file=sys.stderr, flush=True)


def parse_overrides(items):
    """Split VARIABLE=value strings at the first '=' into (name, value) pairs, or fail."""
    overrides = []
    for item in items:
        name, separator, value = item.partition("=")
        if not separator or not name:
            common.fail("bad_argument", f"--set '{item}' is not VARIABLE=value.")
        overrides.append((name, value))
    return overrides


def read_state_file(config, value, fresh):
    """Return (relative, path) of the live report file, or fail with bad_argument.

    The value is the path of the file relative to the project folder, exactly as the plan names it
    in state_file: .atp-assistant/runs/last-run-<id>.md. A preflight without a value takes a fresh
    name, and --yes without a value writes the shared .atp-assistant/runs/last-run.md.
    """
    relative = value or (
        f"{STATE_FOLDER}/last-run-{uuid.uuid4()}.md" if fresh else f"{STATE_FOLDER}/{DEFAULT_STATE_FILE}"
    )
    parts = PurePosixPath(relative).parts
    problems = []
    if "\\" in relative or len(parts) != 3 or parts[0] != ".atp-assistant" or parts[1] != "runs":
        problems.append("the path must be .atp-assistant/runs/<file>, relative to the project folder")
    elif not STATE_FILE_PATTERN.fullmatch(parts[2]):
        problems.append("the file name must be last-run.md or last-run-<id>.md")
    if problems:
        common.fail("bad_argument", f"--state-file '{relative}': {'; '.join(problems)}.")
    return relative, Path(config["CONFIG_DIR"]) / parts[1] / parts[2]


def read_config():
    """Return the config with the GitLab settings, or fail naming what is missing."""
    config = common.load_config()
    if not config:
        common.fail("config_missing", "No .atp-assistant/config.json. Create it in the project folder.")
    missing = [key for key in SETTINGS if not str(config.get(key) or "").strip()]
    if missing:
        common.fail("gitlab_settings_missing", f"Missing in .atp-assistant/config.json: {', '.join(missing)}.")
    return config


def as_text(value):
    """Return a JSON value as the string that GitLab receives."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return value if isinstance(value, str) else str(value)


def check_variables(variables):
    """Normalize the booleans in place and return the problems found."""
    problems = []
    for name in BOOLEANS:
        if name in variables:
            lowered = variables[name].strip().lower()
            if lowered in ("true", "false"):
                variables[name] = lowered
            else:
                problems.append(f"'{name}' must be true or false, not '{variables[name]}'")
    for name in NOT_EMPTY:
        if not variables.get(name, "").strip():
            problems.append(f"'{name}' must not be empty")
    return problems


def load_variables(config, overrides):
    """Return (variables, changed names) with the overrides applied, or fail.

    A variable with an empty value is left out of the result. GitLab takes an empty value
    as a value, and it would replace the default that the pipeline project sets.
    """
    variables = {str(name): as_text(value) for name, value in common.read_variables(config).items()}
    problems, changed = [], []
    for name, value in overrides:
        if name not in variables:
            known = ", ".join(sorted(variables))
            problems.append(f"'{name}' is not a variable of the config. Known: {known}")
            continue
        if variables[name] != value:
            changed.append(name)
        variables[name] = value
    problems += check_variables(variables)
    if problems:
        common.fail("invalid_variables", "; ".join(problems), problems=problems)
    return {name: value for name, value in variables.items() if value.strip()}, changed


@dataclass
class GitLab:
    """The pipeline project of the config and the token that reads and starts its pipelines."""

    config: dict
    token: str

    def send(self, path, body=None, project=None):
        """Request a path of the project and return the bytes of the answer; raise GitLabError.

        The request is a POST of body when body is given. project replaces the configured one.
        """
        base = self.config["GITLAB_URL"].rstrip("/")
        quoted = urllib.parse.quote(str(project or self.config["GITLAB_PROJECT_ID"]), safe="")
        try:
            return common.send(f"{base}/api/v4/projects/{quoted}{path}", self.token, body)[0]
        except common.GitLabError as exc:
            method = "GET" if body is None else "POST"
            message = f"{exc.message} for {method} {path}"
            raise common.GitLabError(exc.code, message, status=exc.status, body=exc.body) from exc

    def json(self, path, body=None, project=None):
        """Request a path of the project and return the decoded JSON; raise GitLabError."""
        answer = self.send(path, body, project)
        try:
            return json.loads(answer.decode("utf-8"))
        except ValueError as exc:
            raise common.GitLabError("http_error", f"The GitLab response is not JSON: {exc}") from exc

    def read(self, path, project=None, text=False):
        """Read a path for the search of downstream_ids; raise its SourceError.

        Return the text of the answer when text is true, and the decoded JSON otherwise.
        """
        try:
            if text:
                return self.send(path, project=project).decode("utf-8", "replace")
            return self.json(path, project=project)
        except common.GitLabError as exc:
            raise ids.SourceError(exc.message, exc.status) from exc


def error_fields(exc):
    """Return the extra fields of the error object for a failed GitLab request."""
    return {} if exc.status is None else {"status": exc.status, "body": exc.body}


def start_pipeline(gitlab, variables):
    """Start the pipeline and return {"id", "status", "web_url"}, or fail."""
    payload = {
        "ref": gitlab.config["GITLAB_REF"],
        "variables": [{"key": name, "value": value} for name, value in variables.items()],
    }
    try:
        created = gitlab.json("/pipeline", payload)
    except common.GitLabError as exc:
        common.fail(exc.code, exc.message, **error_fields(exc))
        raise RuntimeError("unreachable: common.fail() exits the process") from exc
    return {"id": created.get("id"), "status": created.get("status", "unknown"), "web_url": created.get("web_url", "")}


def failed_jobs(gitlab, pipeline_id):
    """Return the failed jobs of the pipeline, or [] when GitLab does not answer."""
    try:
        jobs = gitlab.json(f"/pipelines/{pipeline_id}/jobs?scope[]=failed&per_page=20")
    except common.GitLabError:
        return []
    return [{field: job.get(field) for field in ("name", "stage", "web_url")} for job in jobs]


@dataclass
class Run:
    """The pipeline that is running, and what is needed to follow it."""

    gitlab: GitLab
    pipeline: dict
    variables: dict
    scout: Any = None  # downstream_ids.Scout when the search is on

    def found(self):
        """Return the result fields of the search for identifiers; say so when it is off."""
        return self.scout.report() if self.scout else {"discovery": SEARCH_OFF}


@dataclass
class Reporter:  # pylint: disable=too-many-instance-attributes
    """Print progress and atomically keep a Markdown snapshot of the run up to date."""

    path: Path
    variables: dict
    ref: str
    run: Any = None
    started: float = 0.0
    failed: list = field(default_factory=list)
    available: bool = False
    relative: str = f"{STATE_FOLDER}/{DEFAULT_STATE_FILE}"

    def attach(self, run, started):
        """Bind the pipeline and the start time to this report."""
        self.run, self.started = run, started

    def __call__(self, line):
        """Print a progress line and refresh the snapshot after it."""
        progress(line)
        was_available = self.available
        self.refresh()
        if not was_available and self.available:
            progress(f"STATE_FILE {self.relative}")
            self.refresh()

    def refresh(self):
        """Replace the snapshot; a write failure must never stop the pipeline."""
        if self.run is None:
            return
        temporary = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(self.table(), encoding="utf-8")
            temporary.replace(self.path)
            self.available = True
        except OSError:
            self.available = False
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    def table(self):
        """Return the live result table, including any details known so far."""
        fields = self.run.found()
        rows = self._summary_rows(fields)
        rows.extend(self._variable_rows())
        lines = ["| Parameter | Value |", "| --- | --- |"]
        lines.extend(f"| `{self.cell(name)}` | {self.cell(value)} |" for name, value in rows)
        return "\n".join(lines + self._detail_rows(fields)) + "\n"

    def _summary_rows(self, fields):
        """Build the fixed rows that summarize the pipeline and discovery."""
        pipeline = self.run.pipeline
        discovery = fields.get("discovery") or {}
        execution_type = self.variables.get("EXECUTION_TYPE", "")
        execution_label = {"test": "Test case", "scope": "Scope"}.get(
            str(execution_type).lower(), str(execution_type or "Execution name")
        )
        return [
            ("Result", pipeline.get("status", "unknown")),
            ("Pipeline", self._pipeline_value(pipeline)),
            ("Waited", f"{self._waited_seconds()} s"),
            ("Execution type", self.variables.get("EXECUTION_TYPE", "<not sent>")),
            (execution_label, self.variables.get("EXECUTION_NAME", "<not sent>")),
            ("Environment", self.variables.get("PIPELINE_RUNTIME_CONFIG", "<not sent>")),
            ("Tests repository", self.variables.get("ATP_TESTS_GIT_REPO_URL", "<not sent>")),
            ("Tests branch", self.variables.get("ATP_TESTS_GIT_REPO_BRANCH", "<not sent>")),
            ("Pipeline branch", self.ref),
            ("Jira integration", self.variables.get("ENABLE_JIRA_INTEGRATION", "<not sent>")),
            ("Webex notification", self.variables.get("SEND_WEBEX_NOTIFICATION", "<not sent>")),
            ("Identifier search", self._search_state(fields, discovery)),
            ("Runner log", self._runner_value(discovery)),
            ("Identifiers", self._identifier_summary(fields, discovery)),
        ]

    def _pipeline_value(self, pipeline):
        """Format the pipeline ID as a link when GitLab supplied its URL."""
        pipeline_id = pipeline.get("id")
        url = pipeline.get("web_url")
        return f"[{pipeline_id}](<{self.cell(url)}>)" if url else pipeline_id

    def _waited_seconds(self):
        """Return elapsed run time in seconds."""
        return int(time.monotonic() - self.started) if self.started else 0

    def _search_state(self, fields, discovery):
        """Describe how far the identifier search has progressed."""
        if "found" not in fields:
            return f"not configured: {discovery.get('message', 'search is off')}"
        if discovery.get("reached") != "runner_log":
            reached = discovery.get("reached") or "start"
            state = f"runner log not reached (reached: {reached})"
            if discovery.get("stopped"):
                state += f"; stopped: {discovery['stopped']}"
            if discovery.get("message"):
                state += f"; {discovery['message']}"
        else:
            state = "searched"
            if discovery.get("stopped"):
                state += f"; stopped: {discovery['stopped']}; results may be incomplete"
                if discovery.get("message"):
                    state += f" ({discovery['message']})"
        if discovery.get("warning"):
            state += f"; {discovery['warning']}"
        return state

    def _runner_value(self, discovery):
        """Format the runner log link and the discovered Run ID."""
        url = discovery.get("runner_log_url")
        value = f"[Runner log](<{url}>)" if url else "—"
        run_id = discovery.get("run_id")
        return f"{value} (Run ID: {run_id})" if run_id else value

    @staticmethod
    def _identifier_summary(fields, discovery):
        """Summarize identifiers without duplicating their detailed linked table."""
        if "found" not in fields or discovery.get("reached") != "runner_log":
            return "<not searched>"
        values = [f"{name}={value}" for name, items in fields["found"].items() for value in items]
        return ", ".join(values) if values else "<none>"

    def _variable_rows(self):
        """Append variables not already represented by named summary rows."""
        represented = {
            "EXECUTION_TYPE",
            "EXECUTION_NAME",
            "PIPELINE_RUNTIME_CONFIG",
            "ATP_TESTS_GIT_REPO_URL",
            "ATP_TESTS_GIT_REPO_BRANCH",
            "ENABLE_JIRA_INTEGRATION",
            "SEND_WEBEX_NOTIFICATION",
        }
        return [(name, value) for name, value in self.variables.items() if name not in represented]

    def _detail_rows(self, fields):
        """Build optional identifier and failed-job tables."""
        details = self._identifier_rows(fields)
        if self.failed:
            details.extend(self._failed_job_rows())
        return details

    def _identifier_rows(self, fields):
        """Build the detailed identifier table, including available links."""
        found = fields.get("found") or {}
        if not any(found.values()):
            return []
        links = fields.get("links") or {}
        details = ["", "| Identifier | Value |", "| --- | --- |"]
        for name, values in found.items():
            for value in values:
                urls = links.get(name, {}).get(value, [])
                details.append(self._identifier_row(name, value, urls))
        return details

    def _identifier_row(self, name, value, urls):
        """Format one identifier and zero or more links."""
        shown = self.cell(value)
        if len(urls) == 1:
            shown = f"[{shown}](<{self.cell(urls[0])}>)"
        elif urls:
            numbered = [f"[{index}](<{self.cell(url)}>)" for index, url in enumerate(urls, 1)]
            shown += " " + " ".join(numbered)
        return f"| `{self.cell(name)}` | {shown} |"

    def _failed_job_rows(self):
        """Build the optional table of failed jobs."""
        details = ["", "| Job | Stage | Link |", "| --- | --- | --- |"]
        for job in self.failed:
            url = job.get("web_url")
            link = f"<{self.cell(url)}>" if url else "—"
            details.append(f"| {self.cell(job.get('name'))} | {self.cell(job.get('stage'))} | {link} |")
        return details

    @staticmethod
    def cell(value):
        """Keep untrusted values on one line and inside their Markdown table cell."""
        text = "—" if value is None else str(value)
        return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def read_status(run, failures, started, say=progress):
    """Ask GitLab for the status of the pipeline; return the count of failed asks.

    The count is reset by an answer. It fails with poll_failed when it reaches
    POLL_FAILURES_ALLOWED.
    """
    pipeline = run.pipeline
    try:
        pipeline["status"] = run.gitlab.json(f"/pipelines/{pipeline['id']}").get("status", "unknown")
        failures = 0
    except common.GitLabError as exc:
        failures += 1
        say(f"Status request failed ({exc.message}), attempt {failures}")
        if failures >= POLL_FAILURES_ALLOWED:
            message = f"{exc.message}. The pipeline may still be running."
            common.fail("poll_failed", message, pipeline=pipeline, variables=run.variables, **run.found())
    elapsed = int(time.monotonic() - started)
    say(f"Pipeline {pipeline['id']}: {pipeline['status']} after {elapsed} s")
    return failures


def poll_status(run, args, say=progress):
    """Poll until the pipeline ends; return the seconds waited, or fail.

    The status is read every args.interval seconds. The scout, when there is one, is called
    at its own shorter rate, so that an identifier is reported soon after it appears in a
    log.
    """
    started = time.monotonic()
    next_status, failures = started + args.interval, 0
    while run.pipeline["status"] not in FINISHED:
        now = time.monotonic()
        if now - started >= args.timeout:
            message = f"The pipeline did not end in {int(args.timeout)} s. It keeps running."
            if hasattr(say, "refresh"):
                say.refresh()
            common.fail("timeout", message, pipeline=run.pipeline, variables=run.variables, **run.found())
        wake = next_status
        if run.scout and run.scout.active():
            wake = min(wake, now + run.scout.wait_seconds())
        time.sleep(max(min(wake, started + args.timeout) - now, 0))
        if run.scout and run.scout.active():
            run.scout.advance()
        if time.monotonic() >= next_status:
            failures = read_status(run, failures, started, say)
            next_status = time.monotonic() + args.interval
    if run.scout:
        run.scout.finish()
    return int(time.monotonic() - started)


def read_discovery(config):
    """Return the settings of the search for identifiers, None when it is off, or fail."""
    try:
        return ids.read_settings(config)
    except ids.SettingsError as exc:
        return common.fail(exc.code, str(exc))


def read_repo_file(config, token, repo, branch, path):
    """Return the text of a file of the test repository; raise id_links.LinkError."""
    base, project = common.split_repo_url(repo, config.get("GITLAB_URL"))
    try:
        return common.get_file(base, project, path, branch or "HEAD", token)
    except common.GitLabError as exc:
        where = f"{path} of {base}/{project}, branch {branch or '(default)'}"
        if exc.status in (401, 403, 404):
            message = f"GitLab answered HTTP {exc.status} for {where}. Check the file, the branch, and the token."
            raise id_links.LinkError("env_config_unresolved", message) from exc
        raise id_links.LinkError(exc.code, f"{exc.message} for {where}") from exc


def read_links(config, variables, token):
    """Return the links of the run, None when BUSINESS_IDS_AS_LINKS is false, or fail."""
    if not common.read_links_switch(config):
        return None
    templates = config.get(common.LINK_TEMPLATES_KEY, common.DEFAULT_LINK_TEMPLATES)
    folder = common.read_folder(config, common.CONFIGURATION_FOLDER_KEY)
    read_file = functools.partial(read_repo_file, config, token)
    try:
        return id_links.load_links(templates, variables, read_file, folder)
    except id_links.LinkError as exc:
        message = str(exc)
        if exc.code == "invalid_link_template":
            message = f"{common.LINK_TEMPLATES_KEY} in the config: {message}."
        remedy = f"Nothing was started. To run without links, set {common.LINKS_KEY} to false."
        extra = {"templates": exc.templates} if exc.templates else {}
        return common.fail(exc.code, f"{message} {remedy}", **extra)


def describe_discovery(settings, links):
    """Return the plan of the search for the result without --yes."""
    if settings is None:
        return SEARCH_OFF
    plan = {"enabled": True, "searches": list(settings.business), "timeout_seconds": settings.timeout}
    if settings.warning:
        plan["warning"] = settings.warning
    return {**plan, "links": links.plan()} if links else plan


def make_scout(settings, links, pipeline_id, gitlab, say=progress):
    """Return the search of a started pipeline, which reports links when there are any."""
    arguments = (settings, pipeline_id, gitlab.read, say)
    return ids.LinkingScout(links, *arguments) if links else ids.Scout(*arguments)


def require_token(config):
    """Return the GitLab token, or fail saying where it goes."""
    token = common.read_token(config)
    if not token:
        env_name = config.get("GITLAB_TOKEN_ENV") or common.DEFAULT_TOKEN_ENV
        token_path = Path(config["CONFIG_DIR"]) / common.TOKEN_FILE
        common.fail(
            "token_missing",
            f"No GitLab token. Set the environment variable {env_name}, or put the token on the first line of "
            f"{token_path}. Don't give it to the agent.",
        )
    return token


def load_run_context(args):
    """Load configuration and credentials needed to start a pipeline."""
    overrides = parse_overrides(args.sets)
    config = read_config()
    variables, changed = load_variables(config, overrides)
    settings = read_discovery(config)
    confirm = common.read_confirm(config)
    token = require_token(config) if args.yes else common.read_token(config)
    links = read_links(config, variables, token) if settings else None
    state = read_state_file(config, args.state_file, fresh=not args.yes)
    return config, variables, changed, settings, confirm, token, links, state


# pylint: disable=too-many-arguments, too-many-positional-arguments
def execute_run(args, config, variables, settings, links, token, state):
    """Start the configured pipeline, report progress, and return its result."""
    gitlab = GitLab(config, token)
    pipeline = start_pipeline(gitlab, variables)
    run = Run(gitlab, pipeline, variables)
    reporter = Reporter(state[1], variables, config["GITLAB_REF"], relative=state[0])
    if settings:
        run.scout = make_scout(settings, links, pipeline["id"], gitlab, reporter)
    started = time.monotonic()
    reporter.attach(run, started)
    reporter(f"Pipeline {pipeline['id']} started: {pipeline['web_url']}")
    waited = poll_status(run, args, reporter)
    result: dict[str, Any] = {
        "started": True,
        "succeeded": pipeline["status"] == "success",
        "pipeline": pipeline,
        "variables": variables,
        "waited_seconds": waited,
        **run.found(),
    }
    if pipeline["status"] == "failed":
        result["failed_jobs"] = failed_jobs(gitlab, pipeline["id"])
    reporter.failed = result.get("failed_jobs", [])
    reporter.refresh()
    common.succeed(**result)


def main():
    """Show the variables, or start the pipeline and wait for it."""
    args = parse_arguments()
    common.use_utf8_output()
    common.report_errors_on_stdout()
    context = load_run_context(args)
    config, variables, changed, settings, confirm, token, links, state = context
    if not args.yes:
        common.succeed(
            started=False,
            confirm=confirm,
            ref=config["GITLAB_REF"],
            variables=variables,
            changed=changed,
            state_file=state[0],
            discovery=describe_discovery(settings, links),
        )
    execute_run(args, config, variables, settings, links, token, state)


if __name__ == "__main__":
    main()
