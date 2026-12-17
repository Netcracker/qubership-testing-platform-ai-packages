"""Find business identifiers while the GitLab pipeline of run_tests.py runs.

The pipeline starts a downstream pipeline, whose job named DOWNSTREAM_STAGE runs the
test cases. That job logs the ID of a run in the test orchestrator, and the orchestrator
serves the log of the runner, which holds the identifiers of the data the test cases
create. The identifiers appear long before the pipeline ends, so a Scout follows the
chain while the caller waits, and reports each identifier the moment it is found:

1. the bridge job of the pipeline names the downstream pipeline; when the pipeline
   creates its child through the API, no bridge job exists and /bridges stays empty —
   the child is then looked up by its ref, which the template names
   downstream/<pipeline ID>, and, failing that, by its URL in the logs of the parent
   jobs;
2. the one job of the downstream pipeline named DOWNSTREAM_STAGE has a log; more than one
   job of that name stops the search, so the identifiers never depend on which of the
   same-named jobs is read;
3. RUN_ID_PATTERN finds the run ID in that log;
4. GET <ORCHESTRATOR_URL>/atp3/api/v1/runs/<run ID>/logs returns the runner log, and
   every pattern of BUSINESS_ID_PATTERNS is searched in it.

Each step waits for the data of the step before it, so a Scout does one round of
requests per call to advance() and goes as far down the chain as the data allows.

A wrong RUN_ID_PATTERN shows itself instead of ending in a silent timeout: a pattern whose
value group can capture the characters that follow the run ID adds a "warning" to the plan
and to every result, a run ID that ends with a separator is reported when it is found, and
eight answers of 404 for the runner log in a row after the run was found stop the search
with runner_log_missing.

Config keys, all in .atp-assistant/config.json. ORCHESTRATOR_URL switches the search on,
and the search then needs the three keys after it:

  ORCHESTRATOR_URL       base URL of the orchestrator, http or https
  DOWNSTREAM_STAGE       name of the job whose log holds the run ID
  RUN_ID_PATTERN         regular expression for the run ID in that log
  BUSINESS_ID_PATTERNS   object: identifier name -> regular expression
  DISCOVERY_TIMEOUT      seconds to look for the run; default 420. Once the run is
                         found, its log is read until the pipeline ends
  DISCOVERY_INTERVAL     seconds between rounds until the run ID is known; default 5
  DISCOVERY_SLOW_INTERVAL  seconds between rounds after that; default 15

A pattern is matched line by line (re.MULTILINE) and takes the identifier from the
group named "value", or from the first group when it has no such name. Python 3.9+,
standard library only.
"""

from __future__ import annotations

import importlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "atp-common" / "scripts"))
business_ids = importlib.import_module("business_ids")
SettingsError = business_ids.SettingsError

REQUIRED_KEYS = (
    "ORCHESTRATOR_URL",
    "DOWNSTREAM_STAGE",
    "RUN_ID_PATTERN",
    "BUSINESS_ID_PATTERNS",
)
DEFAULT_TIMEOUT = 420
DEFAULT_INTERVAL = 5
DEFAULT_SLOW_INTERVAL = 15
FAILURES_ALLOWED = 5
REQUEST_TIMEOUT = 30
RUNS_PATH = "/atp3/api/v1/runs"
TAIL_LINES = 5000
FALLBACK_INTERVAL = 30.0  # seconds between two attempts of the no-bridge search
MAX_TRACE_JOBS = 20  # how many job logs of the parent pipeline are read for a child URL
CHILD_PIPELINE_PATTERN = re.compile(r"/-/pipelines/(\d+)")
RUNNER_LOG_404_ROUNDS = 8  # consecutive 404 answers for the runner log that stop the search
SEPARATORS = ",.;:!?)]}\"'<>|="  # characters a log puts after a value, such as a run ID


class SourceError(Exception):
    """A failed request to GitLab or to the orchestrator.

    status is the HTTP status, or None when no answer came.
    """

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


@dataclass
class Settings:  # pylint: disable=too-many-instance-attributes
    """The validated discovery settings."""

    orchestrator_url: str
    job_name: str
    run_id: re.Pattern
    business: dict
    timeout: float
    interval: float
    slow_interval: float
    warning: str = ""  # about a RUN_ID_PATTERN that can capture what follows the run ID


@dataclass
class State:  # pylint: disable=too-many-instance-attributes
    """What a Scout has learned so far."""

    downstream: dict | None = None
    job_id: int | None = None
    run_id: str | None = None
    runner_url: str | None = None
    found: dict = field(default_factory=dict)
    reached: str = "start"
    stopped: str = ""
    message: str = ""


def read_number(config, key, default):
    """Return the positive number at key, or the default when the key is absent."""
    raw = config.get(key, default)
    try:
        number = float(raw)
    except (TypeError, ValueError):
        number = 0
    if number <= 0:
        raise SettingsError("config_incomplete", f"{key} must be a positive number")
    return number


def read_settings(config):
    """Return the Settings of the config, None when the search is off, or raise.

    The search is off without ORCHESTRATOR_URL, whatever the other keys hold, so a config
    can keep its patterns while the search is not used. With the URL, a missing key of
    REQUIRED_KEYS raises SettingsError.
    """
    if not config.get("ORCHESTRATOR_URL"):
        return None
    missing = [key for key in REQUIRED_KEYS if not config.get(key)]
    if missing:
        raise SettingsError(
            "config_incomplete",
            "The search for identifiers needs all of "
            f"{', '.join(REQUIRED_KEYS)}. Missing in config: {', '.join(missing)}",
        )
    url = str(config["ORCHESTRATOR_URL"])
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise SettingsError(
            "config_incomplete",
            "ORCHESTRATOR_URL must start with http:// or https://",
        )
    business = business_ids.compile_patterns(config["BUSINESS_ID_PATTERNS"])
    run_id = business_ids.compile_pattern("RUN_ID_PATTERN", config["RUN_ID_PATTERN"])
    return Settings(
        orchestrator_url=url,
        job_name=str(config["DOWNSTREAM_STAGE"]),
        run_id=run_id,
        business=business,
        timeout=read_number(config, "DISCOVERY_TIMEOUT", DEFAULT_TIMEOUT),
        interval=read_number(config, "DISCOVERY_INTERVAL", DEFAULT_INTERVAL),
        slow_interval=read_number(
            config,
            "DISCOVERY_SLOW_INTERVAL",
            DEFAULT_SLOW_INTERVAL,
        ),
        warning=run_id_pattern_warning(config["RUN_ID_PATTERN"]) or "",
    )


def runner_log_url(base_url, run_id):
    """Return the runner-log URL for a run ID, quoting it as one path segment."""
    quoted = urllib.parse.quote(run_id, safe="")
    return f"{base_url.rstrip('/')}{RUNS_PATH}/{quoted}/logs?tail_lines={TAIL_LINES}"


def fetch_runner_log(base_url, run_id):
    """Return the log of the run as text; raise SourceError when it cannot be read."""
    url = runner_log_url(base_url, run_id)
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise SourceError(f"the orchestrator answered HTTP {exc.code}", exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SourceError(f"cannot reach the orchestrator: {exc}") from exc


def optional(call):
    """Return what call returns, or None when it fails with HTTP 404.

    A 404 means that the job or the run has no log yet, which is not an error.
    """
    try:
        return call()
    except SourceError as exc:
        if exc.status == 404:
            return None
        raise


def _close_of_group(source, start):
    """Return the index of the ')' that closes the group that opens at start, or None."""
    depth = 1
    i = start + 1
    while i < len(source):
        char = source[i]
        if char == "\\":
            i += 2
            continue
        if char == "[":
            i += 1
            if i < len(source) and source[i] == "^":
                i += 1
            if i < len(source) and source[i] == "]":
                i += 1
            while i < len(source) and source[i] != "]":
                i += 2 if source[i] == "\\" else 1
            i += 1
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _open_of_group(source, close):
    """Return the index of the '(' that opens the group closed at close, or None."""
    depth = 0
    i = close
    while i >= 0:
        char = source[i]
        if char == "(":
            depth -= 1
            if depth == 0:
                return i
        elif char == ")":
            depth += 1
        i -= 1
    return None


def _group_body(source):
    """Return the body of the group that captures the value, or None when it cannot be found."""
    start = source.find("(?P<value>")
    prefix = len("(?P<value>")
    if start < 0:  # the group has no name: take the first capturing group
        i, start = 0, -1
        while i < len(source) - 1:
            char = source[i]
            if char == "\\":
                i += 2
                continue
            if char == "[":
                i += 1
                if i < len(source) and source[i] == "^":
                    i += 1
                if i < len(source) and source[i] == "]":
                    i += 1
                while i < len(source) and source[i] != "]":
                    i += 2 if source[i] == "\\" else 1
                i += 1
                continue
            if char == "(" and source[i + 1] != "?":
                start = i
                break
            i += 1
        if start < 0:
            return None
    close = _close_of_group(source, start)
    if close is None:
        return None
    first = start + prefix
    return source[first:close]


def _class_takes_terminator(class_text):
    """Return True when a character class can match a character that follows a value.

    A negated class is safe only when it leaves out a whitespace character and a
    separator: `[^,]` still captures a space, and `[^ ]` still captures a comma. A
    positive class is safe when it cannot match a separator at all, as `\\w` cannot.
    """
    negated = class_text.startswith("[^")
    inner = class_text[2:-1] if negated else class_text[1:-1]
    whitespace = "\\s" in inner or any(char.isspace() for char in inner)
    separators = (
        "\\D" in inner or "\\S" in inner or "\\W" in inner or "." in inner or any(char in SEPARATORS for char in inner)
    )
    if negated:
        return not (whitespace and separators)
    return separators


def _takes_terminator(body):
    """Return True when a group body can capture the characters that follow the value.

    A group that a quantifier bounds to a fixed length cannot, and a group that ends in
    the characters that follow the value cannot either, as `(?P<value>[^,]+),` cannot.
    The heuristic reads the source of the pattern; a shape it cannot name is left alone.
    """
    quantifier = re.search(r"(?:\{(\d+)(?:,(\d*))?\}|[+*])\??$", body)
    if not quantifier:
        return False
    low, high = quantifier.group(1), quantifier.group(2)
    if (low is not None and high) or quantifier.start() == 0:  # {m,n} bounds the length; there is no atom
        return False
    end = quantifier.start()
    char = body[end - 1]
    if char == ")":
        opening = _open_of_group(body, end - 1)
        # the slice reads only when opening is not None, so the fallback values never reach it
        first, last = (opening + 1, end - 1) if opening is not None else (0, 0)
        return opening is not None and _takes_terminator(body[first:last])
    if char == "]":
        opening = body.rfind("[", 0, end)
        escaped = opening > 0 and body[opening - 1] == "\\"
        return opening >= 0 and not escaped and _class_takes_terminator(body[opening:end])
    first = end - 2
    return body[first:end] in ("\\S", "\\W", "\\D") or char == "."


def run_id_pattern_warning(source):
    """Return the warning about a value group that can capture what follows the run ID, or None.

    The warning is heuristic: it reads the source of the pattern, and a pattern whose
    group it cannot name gets no warning.
    """
    body = _group_body(source)
    if body is None or not _takes_terminator(body):
        return None
    return (
        f"The value group of RUN_ID_PATTERN ('{body}') is not bounded and can capture the characters "
        "that follow the run ID in the log, such as a comma or whitespace: the request for the runner log "
        "would then fail on every round. Bound the group: match a fixed length, or put the characters "
        "that follow the run ID into the pattern after the group."
    )


class Scout:  # pylint: disable=too-many-instance-attributes
    """Follow the chain from a pipeline to the runner log, one round per advance()."""

    def __init__(self, settings, pipeline_id, gitlab_get, say):
        """Create a scout for a pipeline that has just started.

        gitlab_get(path, project=None, text=False) reads a path of the GitLab project
        and returns the decoded JSON, or the text when text is true; it raises
        SourceError. say(line) prints a progress line.
        """
        self.settings, self.pipeline_id = settings, pipeline_id
        self.gitlab_get, self.say = gitlab_get, say
        self.started, self.failures = time.monotonic(), 0
        self._next_fallback = 0.0
        self._runner_404 = 0
        self.state = State(found={name: [] for name in settings.business})

    def active(self):
        """Return True while the search is on and within DISCOVERY_TIMEOUT.

        The timeout bounds only the search for the run: once the run ID is known,
        its log is read on every round until the pipeline ends.
        """
        if self.state.stopped:
            return False
        if self.state.run_id is None and time.monotonic() - self.started >= self.settings.timeout:
            seconds = int(self.settings.timeout)
            self.stop("timeout", f"No run was found within {seconds} s from the start")
            return False
        return True

    def wait_seconds(self):
        """Return the seconds to wait before the next round."""
        if self.state.run_id is None:
            return self.settings.interval
        return self.settings.slow_interval

    def stop(self, reason, message):
        """Stop the search and say why."""
        self.state.stopped, self.state.message = reason, message
        self.say(f"Search for identifiers stopped: {message}")

    def advance(self):
        """Do one round: go down the chain as far as the data allows."""
        if self.state.stopped:
            return  # a stopped search stays stopped, also in the round after the pipeline ends
        try:
            self.follow_chain()
            self.failures = 0
        except SourceError as exc:
            self.failures += 1
            attempt = f"attempt {self.failures} of {FAILURES_ALLOWED}"
            self.say(f"Search for identifiers: {exc} ({attempt})")
            if self.failures >= FAILURES_ALLOWED:
                self.stop("errors", str(exc))

    def finish(self):
        """Do the last round after the pipeline ends, unless the search failed."""
        if self.state.stopped != "errors":
            self.advance()

    def report(self):
        """Return the fields for the result: the values found and how far it got."""
        state = self.state
        discovery = {
            "reached": state.reached,
            "downstream_pipeline_id": (state.downstream or {}).get("id"),
            "run_id": state.run_id,
            "runner_log_url": state.runner_url,
        }
        if self.settings.warning:
            discovery["warning"] = self.settings.warning
        if state.stopped:
            discovery["stopped"] = state.stopped
            discovery["message"] = state.message
        return {"found": state.found, "discovery": discovery}

    def follow_chain(self):
        """Run each step whose input is known and whose output is not."""
        state = self.state
        if state.run_id is not None:
            self.read_runner_log()
            return
        if state.downstream is None and not self.find_downstream():
            return
        if state.job_id is None and not self.find_job():
            return
        if state.run_id is None and not self.find_run_id():
            return
        self.read_runner_log()

    def find_downstream(self):
        """Take the downstream pipeline from the bridge jobs; return True if found.

        When no bridge job names a downstream pipeline — the pipeline created its child
        through the API, which leaves no bridge job — look for the child itself.
        """
        bridges = self.gitlab_get(f"/pipelines/{self.pipeline_id}/bridges?per_page=100")
        if not isinstance(bridges, list):
            raise SourceError("GitLab returned no list of bridge jobs")
        for bridge in bridges:
            downstream = bridge.get("downstream_pipeline") or {}
            if downstream.get("id"):
                self.state.downstream = downstream
                self.state.reached = "downstream_pipeline"
                self.say(f"Downstream pipeline {downstream['id']} found")
                return True
        return self.find_downstream_without_bridge()

    def find_downstream_without_bridge(self):
        """Find the child pipeline of a pipeline that has no bridge job.

        Two strategies try, at most once per FALLBACK_INTERVAL seconds: the ref that
        the template names downstream/<pipeline ID>, and the URL of the child printed
        in the log of one of the parent jobs. Adopt a child and return True when one
        of them names it.
        """
        now = time.monotonic()
        if now < self._next_fallback:
            return False
        self._next_fallback = now + FALLBACK_INTERVAL
        for strategy in (self.child_from_ref, self.child_from_job_logs):
            downstream = strategy()
            if downstream:
                via = downstream.pop("via")
                self.state.downstream = downstream
                self.state.reached = "downstream_pipeline"
                self.say(f"Downstream pipeline {downstream['id']} found ({via}, no bridge job)")
                return True
        return False

    def child_from_ref(self):
        """Return the child pipeline that the template created on the ref of this pipeline.

        The template runs the child on the ref downstream/<pipeline ID>, so the ref of
        the child names its parent exactly; no parallel run of another pipeline can
        match it. The newest pipeline of the ref is returned, so a retried child
        creation takes the child that was created last.
        """
        ref = f"downstream/{self.pipeline_id}"
        pipelines = self.gitlab_get(f"/pipelines?ref={ref}&per_page=100")
        if not isinstance(pipelines, list):
            raise SourceError("GitLab returned no list of pipelines")
        candidates = [each for each in pipelines if isinstance(each, dict) and each.get("id")]
        if not candidates:
            return None
        child = max(candidates, key=lambda each: each["id"])
        return {"id": child["id"], "project_id": child.get("project_id"), "via": f"ref {ref}"}

    def child_from_job_logs(self):
        """Return the child whose URL one of the parent jobs printed in its log."""
        jobs = self.gitlab_get(f"/pipelines/{self.pipeline_id}/jobs?per_page=100")
        if not isinstance(jobs, list):
            return None
        for job in jobs[:MAX_TRACE_JOBS]:
            job_id = job.get("id")
            if not job_id:
                continue
            text = optional(lambda jid=job_id: self.gitlab_get(f"/jobs/{jid}/trace", None, True))
            if not text:
                continue
            for match in CHILD_PIPELINE_PATTERN.finditer(text):
                child_id = int(match.group(1))
                if child_id == int(self.pipeline_id):
                    continue
                child = optional(lambda cid=child_id: self.gitlab_get(f"/pipelines/{cid}"))
                if isinstance(child, dict) and child.get("id"):
                    return {
                        "id": child["id"],
                        "project_id": child.get("project_id"),
                        "via": "URL in the log of a job",
                    }
        return None

    def find_job(self):
        """Take the one job of the given name in the downstream pipeline.

        The name is compared exactly as DOWNSTREAM_STAGE holds it. More than one job of
        that name stops the search: which of them logs the run ID would be a guess, and
        the identifiers must not depend on it.
        """
        state = self.state
        path = f"/pipelines/{state.downstream['id']}/jobs?per_page=100"
        jobs = self.gitlab_get(path, state.downstream.get("project_id"))
        if not isinstance(jobs, list):
            raise SourceError("GitLab returned no list of jobs")
        named = [job for job in jobs if job.get("name") == self.settings.job_name]
        if not named:
            return False
        if len(named) > 1:
            message = (
                f"The downstream pipeline {state.downstream['id']} has {len(named)} jobs named "
                f"'{self.settings.job_name}'. The job that logs the run ID has to be the only one of "
                "its name: give the jobs unique names, or set DOWNSTREAM_STAGE to the name of one job."
            )
            self.stop("duplicate_jobs", message)
            return False
        job = named[0]
        state.job_id, state.reached = job["id"], "job"
        self.say(f"Job '{job.get('name')}' of the downstream pipeline found")
        return True

    def find_run_id(self):
        """Read the log of the job and take the first run ID in it."""
        state = self.state
        path = f"/jobs/{state.job_id}/trace"
        project = state.downstream.get("project_id")
        text = optional(lambda: self.gitlab_get(path, project, True))
        values = business_ids.find_values(self.settings.run_id, text) if text else []
        if not values:
            return False
        state.run_id, state.reached = values[0], "run_id"
        state.runner_url = runner_log_url(self.settings.orchestrator_url, state.run_id)
        self.say(f"Run {values[0]} found in the job log")
        if not state.run_id[-1].isalnum():
            self.say(
                f"The run ID ends with '{state.run_id[-1]}': RUN_ID_PATTERN may capture the characters that "
                "follow the run ID in the log."
            )
        self.say(f"RUNNER {state.runner_url}")
        return True

    def read_runner_log(self):
        """Read the runner log and report each identifier that is new.

        A 404 means that the runner has not logged yet. Eight of them in a row after the
        run was found stop the search with a message about the run ID, because the likeliest
        cause is a RUN_ID_PATTERN that captured a character that follows the run ID.
        """
        state, settings = self.state, self.settings
        url, run_id = settings.orchestrator_url, state.run_id
        text = optional(lambda: fetch_runner_log(url, run_id))
        if text is None:
            self._runner_404 += 1
            if self._runner_404 >= RUNNER_LOG_404_ROUNDS:
                self.stop(
                    "runner_log_missing",
                    f"The orchestrator answered 404 for {state.runner_url} on {self._runner_404} rounds in a row "
                    f"after the run {run_id} was found. The runner log may not exist yet, or the run ID may hold a "
                    "character that does not belong to it: check RUN_ID_PATTERN.",
                )
            return
        self._runner_404 = 0
        state.reached = "runner_log"
        for name, pattern in settings.business.items():
            known = state.found[name]
            for value in business_ids.find_values(pattern, text):
                if value not in known:
                    known.append(value)
                    self.announce(name, value)

    def announce(self, name, value):
        """Print the progress line of a new identifier."""
        self.say(f"{business_ids.FOUND_PREFIX} {name}={value}")


class LinkingScout(Scout):
    """A Scout that also reports the links to each identifier."""

    def __init__(self, links, settings, pipeline_id, gitlab_get, say):
        """Create a Scout; links.make(value) returns the links to one identifier."""
        super().__init__(settings, pipeline_id, gitlab_get, say)
        self.links = links

    def announce(self, name, value):
        """Print the identifier, and then one line for each link to it."""
        super().announce(name, value)
        for link in self.links.make(value):
            self.say(f"{business_ids.LINK_PREFIX} {name}={value} {link}")

    def report(self):
        """Return the fields of Scout.report() and the links by name and value."""
        links = {name: {value: self.links.make(value) for value in values} for name, values in self.state.found.items()}
        return {**super().report(), "links": links}
