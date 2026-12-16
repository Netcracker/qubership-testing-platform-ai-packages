"""Find business identifiers while the GitLab pipeline of run_tests.py runs.

The pipeline starts a downstream pipeline, whose first job runs the test cases. That
job logs the ID of a run in the test orchestrator, and the orchestrator serves the log
of the runner, which holds the identifiers of the data the test cases create. The
identifiers appear long before the pipeline ends, so a Scout follows the chain while
the caller waits, and reports each identifier the moment it is found:

1. the bridge job of the pipeline names the downstream pipeline; when the pipeline
   creates its child through the API, no bridge job exists and /bridges stays empty —
   the child is then looked for by its URL in the logs of the parent jobs, and, failing
   that, as the most recent pipeline of the project that has a job in DOWNSTREAM_STAGE;
2. the job of the downstream pipeline in the stage DOWNSTREAM_STAGE has a log;
3. RUN_ID_PATTERN finds the run ID in that log;
4. GET <ORCHESTRATOR_URL>/atp3/api/v1/runs/<run ID>/logs returns the runner log, and
   every pattern of BUSINESS_ID_PATTERNS is searched in it.

When the caller passes a version hint (the ATP_APPLICATION_VERSION of the run), the run
is looked for in the orchestrator first, with no GitLab step: GET
<ORCHESTRATOR_URL>/atp3/api/v1/runs lists the runs with their image and start time, and
the newest run that started after the pipeline and whose image holds the version is
adopted, its log being read as in step 4. The GitLab chain above then stays a fallback.

Each step waits for the data of the step before it, so a Scout does one round of
requests per call to advance() and goes as far down the chain as the data allows.

Config keys, all in .atp-assistant/config.json. ORCHESTRATOR_URL switches the search on,
and the search then needs the three keys after it:

  ORCHESTRATOR_URL       base URL of the orchestrator, http or https
  DOWNSTREAM_STAGE       stage of the job whose log holds the run ID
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
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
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
MAX_STAGE_CANDIDATES = 5  # how many recent pipelines are checked for the stage
CHILD_PIPELINE_PATTERN = re.compile(r"/-/pipelines/(\d+)")
START_MARGIN_SECONDS = 300.0  # a run may start a little before the pipeline is seen
SEMVER_PATTERN = re.compile(r"(\d+\.\d+\.\d+)")


class SourceError(Exception):
    """A failed request to GitLab or to the orchestrator.

    status is the HTTP status, or None when no answer came.
    """

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


@dataclass
class Settings:
    """The validated discovery settings."""

    orchestrator_url: str
    stage: str
    run_id: re.Pattern
    business: dict
    timeout: float
    interval: float
    slow_interval: float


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
    return Settings(
        orchestrator_url=url,
        stage=str(config["DOWNSTREAM_STAGE"]),
        run_id=business_ids.compile_pattern("RUN_ID_PATTERN", config["RUN_ID_PATTERN"]),
        business=business,
        timeout=read_number(config, "DISCOVERY_TIMEOUT", DEFAULT_TIMEOUT),
        interval=read_number(config, "DISCOVERY_INTERVAL", DEFAULT_INTERVAL),
        slow_interval=read_number(
            config,
            "DISCOVERY_SLOW_INTERVAL",
            DEFAULT_SLOW_INTERVAL,
        ),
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


def fetch_runs(base_url):
    """Return the list of runs of the orchestrator; raise SourceError when it fails."""
    url = f"{base_url.rstrip('/')}{RUNS_PATH}"
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raise SourceError(f"the orchestrator answered HTTP {exc.code} for the run list", exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise SourceError(f"cannot read the run list of the orchestrator: {exc}") from exc
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise SourceError("the orchestrator returned no list of runs")
    return items


def parse_started(value):
    """Return the aware datetime of an orchestrator started_at, or None when unusable."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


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


class Scout:  # pylint: disable=too-many-instance-attributes
    """Follow the chain from a pipeline to the runner log, one round per advance()."""

    # pylint: disable=too-many-arguments, too-many-positional-arguments
    def __init__(self, settings, pipeline_id, gitlab_get, say, version_hint=""):
        """Create a scout for a pipeline that has just started.

        gitlab_get(path, project=None, text=False) reads a path of the GitLab project
        and returns the decoded JSON, or the text when text is true; it raises
        SourceError. say(line) prints a progress line. version_hint is the
        ATP_APPLICATION_VERSION of the run; when it is given, the orchestrator run is
        looked for directly, before any GitLab step.
        """
        self.settings, self.pipeline_id = settings, pipeline_id
        self.gitlab_get, self.say = gitlab_get, say
        self.version_hint = str(version_hint or "")
        self.started_wall = datetime.now(timezone.utc)
        self.started, self.failures = time.monotonic(), 0
        self._parent, self._next_fallback = None, 0.0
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
        if self.version_hint and self.find_run_via_orchestrator():
            self.read_runner_log()
            return
        if state.downstream is None and not self.find_downstream():
            return
        if state.job_id is None and not self.find_job():
            return
        if state.run_id is None and not self.find_run_id():
            return
        self.read_runner_log()

    def find_run_via_orchestrator(self):
        """Adopt the orchestrator run of this pipeline, with no GitLab step.

        The candidates are the runs that started after the pipeline, within
        START_MARGIN_SECONDS, and whose image holds the version of the hint. The
        running one, then the newest, is adopted; its id, phase and start are said, so
        that a wrong twin would be visible in the progress. Return True when a run was
        adopted; a failed list request is said and returns False, leaving the GitLab
        chain to the round.
        """
        try:
            runs = fetch_runs(self.settings.orchestrator_url)
        except SourceError as exc:
            self.say(f"Search for identifiers: the run list of the orchestrator failed: {exc}")
            return False
        needle = self.image_needle()
        earliest = self.started_wall - timedelta(seconds=START_MARGIN_SECONDS)
        candidates = []
        for each in runs:
            if not isinstance(each, dict) or not each.get("id"):
                continue
            if needle and needle not in str(each.get("image") or ""):
                continue
            started = parse_started(each.get("started_at"))
            if started is None or started < earliest:
                continue
            candidates.append((started, each))
        if not candidates:
            return False
        candidates.sort(key=lambda pair: (str(pair[1].get("phase") or "") == "Running", pair[0]), reverse=True)
        _, run = candidates[0]
        self.state.run_id = str(run["id"])
        self.state.reached = "run_id"
        self.state.runner_url = runner_log_url(self.settings.orchestrator_url, self.state.run_id)
        how_many = "one candidate" if len(candidates) == 1 else f"1 of {len(candidates)} candidates"
        self.say(
            f"Run {self.state.run_id} found via the orchestrator "
            f"({run.get('phase')}, started {run.get('started_at')}, {how_many}, image holds {needle})"
        )
        self.say(f"RUNNER {self.state.runner_url}")
        return True

    def image_needle(self):
        """Return the part of the version hint that an orchestrator image holds."""
        match = SEMVER_PATTERN.search(self.version_hint)
        return match.group(1) if match else self.version_hint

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

        Two strategies try, at most once per FALLBACK_INTERVAL seconds: the URL of the
        child printed in the log of one of the parent jobs, and the most recent pipeline
        of the project that has a job in the stage of the search. Adopt a child and
        return True when one of them names it.
        """
        now = time.monotonic()
        if now < self._next_fallback:
            return False
        self._next_fallback = now + FALLBACK_INTERVAL
        parent = self.parent_info()
        if parent is None:
            return False
        for strategy in (self.child_from_job_logs, self.child_from_stage):
            downstream = strategy(parent)
            if downstream:
                via = downstream.pop("via")
                self.state.downstream = downstream
                self.state.reached = "downstream_pipeline"
                self.say(f"Downstream pipeline {downstream['id']} found ({via}, no bridge job)")
                return True
        return False

    def parent_info(self):
        """Return the object of the started pipeline, read once; None when GitLab lost it."""
        if self._parent is None:
            try:
                info = self.gitlab_get(f"/pipelines/{self.pipeline_id}")
            except SourceError as exc:
                if exc.status == 404:
                    return None
                raise
            self._parent = info if isinstance(info, dict) else {}
        return self._parent

    def child_from_job_logs(self, _parent):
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

    def child_from_stage(self, parent):
        """Return the most recent pipeline of the project that has the stage of the search."""
        pipelines = self.gitlab_get("/pipelines?per_page=50")
        if not isinstance(pipelines, list):
            return None
        created_after = str(parent.get("created_at") or "")
        candidates = [
            each
            for each in pipelines
            if isinstance(each, dict)
            and each.get("id") != self.pipeline_id
            and (not created_after or str(each.get("created_at") or "") >= created_after)
        ]
        candidates.sort(key=lambda each: each.get("id") or 0, reverse=True)
        for candidate in candidates[:MAX_STAGE_CANDIDATES]:
            project_id = candidate.get("project_id")
            jobs = optional(
                lambda cid=candidate["id"], pid=project_id: self.gitlab_get(f"/pipelines/{cid}/jobs?per_page=100", pid)
            )
            if isinstance(jobs, list) and any(job.get("stage") == self.settings.stage for job in jobs):
                return {
                    "id": candidate["id"],
                    "project_id": candidate.get("project_id"),
                    "via": "most recent pipeline with the stage",
                }
        return None

    def find_job(self):
        """Take the first job of the stage in the downstream pipeline."""
        state = self.state
        path = f"/pipelines/{state.downstream['id']}/jobs?per_page=100"
        jobs = self.gitlab_get(path, state.downstream.get("project_id"))
        if not isinstance(jobs, list):
            raise SourceError("GitLab returned no list of jobs")
        named = [job for job in jobs if job.get("stage") == self.settings.stage]
        if not named:
            return False
        job = min(named, key=lambda each: each.get("id", 0))
        state.job_id, state.reached = job["id"], "job"
        self.say(f"Job '{job.get('name')}' of stage '{self.settings.stage}' found")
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
        self.say(f"RUNNER {state.runner_url}")
        return True

    def read_runner_log(self):
        """Read the runner log and report each identifier that is new."""
        state, settings = self.state, self.settings
        url, run_id = settings.orchestrator_url, state.run_id
        text = optional(lambda: fetch_runner_log(url, run_id))
        if text is None:
            return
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

    # pylint: disable=too-many-arguments, too-many-positional-arguments
    def __init__(self, links, settings, pipeline_id, gitlab_get, say, version_hint=""):
        """Create a Scout; links.make(value) returns the links to one identifier."""
        super().__init__(settings, pipeline_id, gitlab_get, say, version_hint)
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
