"""Offline tests of the Scout fallbacks: the child pipeline without a bridge job, and the
orchestrator-direct search for the run. selftest.py runs these tests.

They port the scenarios that a QA engineer ran against the patched scripts: the canonical
chain through the bridge job, the URL of the child in the log of a parent job, the newest
pipeline with the stage of the search, a search that finds nothing, the adoption of the run
through the run list of the orchestrator, its failure that falls back to the chain, the
search without a version hint, and the choice among several candidates.
"""

import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SCRIPTS = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "atp-tests-run" / "scripts"
MODULE = {}

CHILD = {"id": 1000, "project_id": 123}
PARENT = {"id": 999, "project_id": 123, "created_at": "2026-01-15T08:00:00Z"}
RUN_ID = "run-2026-01-15T08-09-17-866Z"
RUNNER_LOG = (
    "=== scenario started 2026-01-15T08:09:17.866Z ===\n"
    "######## step: extract Customer ID ########\n"
    "customerId: 1234567890123456789\n"
)
HINT = "test-runner:9.9.9-20260101.000000-0-RELEASE"
CUSTOMER = "1234567890123456789"


def scout_module():
    """Return the downstream_ids module, importing it with its scripts on the path."""
    if not MODULE:
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        import downstream_ids  # pylint: disable=import-outside-toplevel

        MODULE["ids"] = downstream_ids
    return MODULE["ids"]


def serve_runner_log(_url, _run_id):
    """Return the canned runner log for any run ID."""
    return RUNNER_LOG


class FakeGitLab:  # pylint: disable=too-few-public-methods
    """Answer canned paths; record every call."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, path, project=None, text=False):
        self.calls.append(path)
        for prefix in sorted(self.routes, key=len, reverse=True):
            if path == prefix or path.startswith(prefix):
                value = self.routes[prefix]
                return value(path) if callable(value) else value
        raise scout_module().SourceError(f"unexpected path: {path}")


def base_routes(child_url_in_log, with_stage_heuristic):
    """Return the routes of a pipeline without a bridge job, with the URL and the heuristic optional."""
    routes = {
        "/pipelines/999/bridges?per_page=100": [],
        "/pipelines/999": PARENT,
        "/pipelines/999/jobs?per_page=100": [{"id": 111, "name": "run", "stage": "Build Pipeline"}],
        "/jobs/111/trace": (
            f"Starting run\nChild pipeline: https://git.example.com/p/-/pipelines/{CHILD['id']}\n"
            if child_url_in_log
            else "Starting run\n(no urls printed)\n"
        ),
        "/jobs/222/trace": f"2026-01-15 Run submitted: id={RUN_ID}\nwaiting for runner\n",
        "/pipelines/1000/jobs?per_page=100": [{"id": 222, "name": "tests", "stage": "1. Run tests"}],
        "/pipelines/1000": CHILD,
    }
    if with_stage_heuristic:
        routes["/pipelines?per_page=50"] = [
            PARENT,
            {"id": 900, "project_id": 123, "created_at": "2026-01-15T07:00:00Z"},
            {"id": 1001, "project_id": 123, "created_at": "2026-01-15T08:00:02Z"},
            {"id": 1000, "project_id": 123, "created_at": "2026-01-15T08:00:05Z"},
        ]
        routes["/pipelines/1001/jobs?per_page=100"] = [{"id": 333, "name": "other", "stage": "build"}]
    return routes


def bridge_routes():
    """Return the routes of a pipeline whose child is named by a bridge job."""
    routes = base_routes(child_url_in_log=False, with_stage_heuristic=False)
    routes["/pipelines/999/bridges?per_page=100"] = [{"downstream_pipeline": CHILD}]
    return routes


def ago(minutes):
    """Return the ISO time of minutes ago, as the orchestrator reports a start."""
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def orchestrator_run(run_id, image_version, minutes_ago, phase):
    """Return one entry of the run list of the orchestrator."""
    return {
        "id": run_id,
        "phase": phase,
        "image": f"artifactory.example:5000/prod/test-executors_test-runner:{image_version}_20260101-000000",
        "started_at": ago(minutes_ago),
        "status_url": f"/atp3/api/v1/runs/{run_id}",
    }


def runs_answer(items):
    """Return a fetch_runs that answers the run list with items."""

    def answer(_url):
        return items

    return answer


def runs_error(message):
    """Return a fetch_runs that raises the SourceError of message."""

    def fail(_url):
        raise scout_module().SourceError(message)

    return fail


def runs_forbid(_url):
    """Fail when the run list is read although no version hint was given."""
    raise AssertionError("fetch_runs must not be called")


class ScoutFallbackCase(unittest.TestCase):
    """The fallbacks of the Scout against a fake GitLab and a canned run list."""

    @classmethod
    def setUpClass(cls):
        """Import the scripts of the skill and build the settings of the tests."""
        ids = scout_module()
        cls.ids = ids
        patterns = ids.business_ids
        cls.SETTINGS = ids.Settings(
            orchestrator_url="https://orch.example",
            stage="1. Run tests",
            run_id=patterns.compile_pattern("RUN_ID_PATTERN", r"Run submitted: id=(?P<value>\S+)"),
            business=patterns.compile_patterns({"customerId": r"^customerId:[ \t]*(?P<value>\d+)[ \t]*$"}),
            timeout=900.0,
            interval=5.0,
            slow_interval=15.0,
        )

    def setUp(self):
        """Keep the module functions that the tests replace restorable."""
        for name in ("fetch_runner_log", "fetch_runs"):
            setattr(self, name, getattr(self.ids, name))
            self.addCleanup(setattr, self.ids, name, getattr(self, name))

    def run_scout(self, routes, version_hint=""):
        """Advance a Scout up to three rounds and return it with its GitLab and its lines."""
        fake = FakeGitLab(routes)
        lines = []
        scout = self.ids.Scout(self.SETTINGS, 999, fake, lines.append, version_hint=version_hint)
        for _ in range(3):
            scout.advance()
            if scout.state.run_id:
                break
        return scout, fake, lines

    def test_a_bridge_job_names_the_child_and_the_chain_ends_at_the_identifiers(self):
        """With a bridge job the canonical chain runs, and the fallbacks stay untouched."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, fake, _ = self.run_scout(bridge_routes())
        self.assertEqual(scout.state.downstream, CHILD)
        self.assertNotIn("/pipelines?per_page=50", fake.calls)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])
        self.assertEqual(scout.state.runner_url, self.ids.runner_log_url("https://orch.example", RUN_ID))

    def test_the_url_of_the_child_in_a_job_log_names_the_child(self):
        """Without a bridge job the child comes from the log of a parent job, and no heuristic runs."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, fake, _ = self.run_scout(base_routes(child_url_in_log=True, with_stage_heuristic=False))
        self.assertEqual(scout.state.downstream, CHILD)
        self.assertNotIn("/pipelines?per_page=50", fake.calls)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_the_newest_pipeline_with_the_stage_names_the_child(self):
        """Without a bridge job and without a URL, the stage heuristic finds the child."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, fake, _ = self.run_scout(base_routes(child_url_in_log=False, with_stage_heuristic=True))
        self.assertEqual(scout.state.downstream, CHILD)
        self.assertIn("/pipelines?per_page=50", fake.calls)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_nothing_found_stays_at_the_start(self):
        """A pipeline with no bridge, no URL, and no stage match changes nothing."""
        routes = base_routes(child_url_in_log=False, with_stage_heuristic=False)
        routes["/jobs/111/trace"] = "no urls here"
        routes["/pipelines?per_page=50"] = [PARENT]
        scout, _, _ = self.run_scout(routes)
        self.assertEqual(scout.state.reached, "start")
        self.assertEqual(scout.state.found["customerId"], [])

    def test_a_version_hint_adopts_the_run_through_the_orchestrator(self):
        """With a hint the run is adopted from the run list, and GitLab is not called at all."""
        self.ids.fetch_runner_log = serve_runner_log
        self.ids.fetch_runs = runs_answer(
            [
                orchestrator_run("old-run", "9.9.9", 20, "Succeeded"),
                orchestrator_run("other-version", "8.8.8", 2, "Running"),
                orchestrator_run("our-run", "9.9.9", 2, "Running"),
            ]
        )
        scout, fake, lines = self.run_scout({}, version_hint=HINT)
        self.assertEqual(scout.state.run_id, "our-run")
        self.assertEqual(fake.calls, [])
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])
        self.assertTrue(any(line.startswith("RUNNER ") for line in lines), lines)
        self.assertTrue(any("found via the orchestrator" in line for line in lines), lines)

    def test_a_failed_run_list_falls_back_to_the_chain(self):
        """A run list that the orchestrator cannot give is said, and the GitLab chain still runs."""
        self.ids.fetch_runner_log = serve_runner_log
        self.ids.fetch_runs = runs_error("the orchestrator answered HTTP 503")
        scout, _, lines = self.run_scout(bridge_routes(), version_hint=HINT)
        self.assertTrue(any("run list of the orchestrator failed" in line for line in lines), lines)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_without_a_hint_the_orchestrator_is_not_asked_for_the_run_list(self):
        """The direct search is off without a version hint, and the chain finds the run."""
        self.ids.fetch_runner_log = serve_runner_log
        self.ids.fetch_runs = runs_forbid
        scout, _, _ = self.run_scout(bridge_routes(), version_hint="")
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_among_several_candidates_the_newest_running_one_is_adopted(self):
        """A running run beats a newer finished one, and the count of the candidates is said."""
        self.ids.fetch_runner_log = serve_runner_log
        self.ids.fetch_runs = runs_answer(
            [
                orchestrator_run("succeeded-recent", "9.9.9", 2, "Succeeded"),
                orchestrator_run("running-older", "9.9.9", 3, "Running"),
                orchestrator_run("running-newest", "9.9.9", 1, "Running"),
            ]
        )
        scout, _, lines = self.run_scout({}, version_hint=HINT)
        self.assertEqual(scout.state.run_id, "running-newest")
        self.assertTrue(any("1 of 3 candidates" in line for line in lines), lines)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_the_timeout_stops_only_the_search_for_the_run(self):
        """A timeout that has passed stops a search without a run, and not a search with one."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, _, _ = self.run_scout(bridge_routes())
        self.assertEqual(scout.state.run_id, RUN_ID)
        scout.started = time.monotonic() - 10000.0
        self.assertTrue(scout.active())
        scout, _, _ = self.run_scout({})
        self.assertIsNone(scout.state.run_id)
        scout.started = time.monotonic() - 10000.0
        self.assertFalse(scout.active())
        self.assertEqual(scout.state.stopped, "timeout")


if __name__ == "__main__":
    unittest.main(verbosity=2)
