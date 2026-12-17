"""Offline tests of the Scout fallbacks: the child pipeline without a bridge job, found by
its ref and by the URL in the logs of the parent jobs. selftest.py runs these tests.

They port the scenarios that a QA engineer ran against the patched scripts: the canonical
chain through the bridge job, the child found by the ref downstream/<pipeline ID>, the child
found by its URL in a job log, a search that finds nothing, the choice of the newest child
when the ref holds several, and the timeout that stops only the search without a run.
"""

import sys
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SCRIPTS = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "atp-tests-run" / "scripts"
MODULE = {}

CHILD = {"id": 1000, "project_id": 123}
REF = "downstream/999"
REF_QUERY = f"/pipelines?ref={REF}&per_page=100"
RUN_ID = "run-2026-01-15T08-09-17-866Z"
RUNNER_LOG = (
    "=== scenario started 2026-01-15T08:09:17.866Z ===\n"
    "######## step: extract Customer ID ########\n"
    "customerId: 1234567890123456789\n"
)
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


def raise_404(_url, _run_id):
    """Raise the SourceError of a 404 answer, as fetch_runner_log does for a missing run."""
    raise scout_module().SourceError("the orchestrator answered HTTP 404", 404)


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


def child_routes(child_id):
    """Return the routes of one child pipeline: its object, its jobs, and the job log."""
    return {
        f"/pipelines/{child_id}/jobs?per_page=100": [{"id": 222, "name": "1. Run tests", "stage": "1. Run tests"}],
        f"/pipelines/{child_id}": {"id": child_id, "project_id": 123},
        "/jobs/222/trace": f"2026-01-15 Run submitted: id={RUN_ID}\nwaiting for runner\n",
    }


def base_routes(child_url_in_log, ref_children):
    """Return the routes of a pipeline without a bridge job.

    ref_children is the list that the ref query answers; child_url_in_log decides
    whether the log of the parent job prints the URL of the child.
    """
    routes = {
        "/pipelines/999/bridges?per_page=100": [],
        "/pipelines/999/jobs?per_page=100": [{"id": 111, "name": "run", "stage": "Build Pipeline"}],
        "/jobs/111/trace": (
            f"Starting run\nChild pipeline: https://git.example.com/p/-/pipelines/{CHILD['id']}\n"
            if child_url_in_log
            else "Starting run\n(no urls printed)\n"
        ),
        REF_QUERY: ref_children,
    }
    routes.update(child_routes(CHILD["id"]))
    return routes


def bridge_routes():
    """Return the routes of a pipeline whose child is named by a bridge job."""
    routes = base_routes(child_url_in_log=False, ref_children=[])
    routes["/pipelines/999/bridges?per_page=100"] = [{"downstream_pipeline": CHILD}]
    return routes


class ScoutFallbackCase(unittest.TestCase):
    """The fallbacks of the Scout against a fake GitLab and a canned run list."""

    @classmethod
    def setUpClass(cls):
        """Import the scripts of the skill and build the settings of the tests."""
        cls.ids = scout_module()
        patterns = cls.ids.business_ids
        cls.SETTINGS = cls.ids.Settings(
            orchestrator_url="https://orch.example",
            job_name="1. Run tests",
            run_id=patterns.compile_pattern("RUN_ID_PATTERN", r"Run submitted: id=(?P<value>[^,\s]+)"),
            business=patterns.compile_patterns({"customerId": r"^customerId:[ \t]*(?P<value>\d+)[ \t]*$"}),
            timeout=900.0,
            interval=5.0,
            slow_interval=15.0,
        )

    def setUp(self):
        """Keep the module functions that the tests replace restorable."""
        self.saved_runner_log = self.ids.fetch_runner_log
        self.addCleanup(setattr, self.ids, "fetch_runner_log", self.saved_runner_log)

    def run_scout(self, routes):
        """Advance a Scout up to three rounds and return it with its GitLab and its lines."""
        fake = FakeGitLab(routes)
        lines = []
        scout = self.ids.Scout(self.SETTINGS, 999, fake, lines.append)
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
        self.assertNotIn(REF_QUERY, fake.calls)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])
        self.assertEqual(scout.state.runner_url, self.ids.runner_log_url("https://orch.example", RUN_ID))

    def test_the_ref_of_the_child_names_it(self):
        """Without a bridge job the child comes from the ref, and no job log is read."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, fake, _ = self.run_scout(base_routes(child_url_in_log=False, ref_children=[CHILD]))
        self.assertEqual(scout.state.downstream, CHILD)
        self.assertIn(REF_QUERY, fake.calls)
        self.assertNotIn("/jobs/111/trace", fake.calls)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_the_url_of_the_child_in_a_job_log_names_the_child(self):
        """When the ref holds no child, the child comes from the log of a parent job."""
        self.ids.fetch_runner_log = serve_runner_log
        scout, fake, _ = self.run_scout(base_routes(child_url_in_log=True, ref_children=[]))
        self.assertEqual(scout.state.downstream, CHILD)
        self.assertEqual(fake.calls.count(REF_QUERY), 1)
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_the_newest_pipeline_of_the_ref_is_taken(self):
        """A retried child creation leaves several pipelines on the ref; the newest is ours."""
        self.ids.fetch_runner_log = serve_runner_log
        routes = base_routes(child_url_in_log=False, ref_children=[{"id": 1005, "project_id": 123}, CHILD])
        routes.update(child_routes(1005))
        scout, _, _ = self.run_scout(routes)
        self.assertEqual(scout.state.downstream, {"id": 1005, "project_id": 123})
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.found["customerId"], [CUSTOMER])

    def test_nothing_found_stays_at_the_start(self):
        """A pipeline with no bridge, no child on the ref, and no URL changes nothing."""
        routes = base_routes(child_url_in_log=False, ref_children=[])
        scout, fake, _ = self.run_scout(routes)
        self.assertEqual(scout.state.reached, "start")
        self.assertEqual(scout.state.found["customerId"], [])
        self.assertEqual(fake.calls.count(REF_QUERY), 1, fake.calls)

    def test_two_jobs_of_the_name_stop_the_search(self):
        """A pipeline with two jobs named as the setting says stops the search, without a run."""
        routes = bridge_routes()
        routes[f"/pipelines/{CHILD['id']}/jobs?per_page=100"] = [
            {"id": 222, "name": "1. Run tests", "stage": "1. Run tests"},
            {"id": 223, "name": "1. Run tests", "stage": "1. Run tests"},
        ]
        scout, fake, _ = self.run_scout(routes)
        self.assertEqual(scout.state.reached, "downstream_pipeline")
        self.assertEqual(scout.state.stopped, "duplicate_jobs")
        self.assertIn("2 jobs named '1. Run tests'", scout.state.message)
        self.assertIsNone(scout.state.run_id)
        self.assertNotIn("/jobs/222/trace", fake.calls)
        self.assertNotIn("/jobs/223/trace", fake.calls)

    def test_persistent_404_of_the_runner_log_stops_the_search(self):
        """Eight 404 answers in a row after the run was found stop the search naming the pattern."""
        self.ids.fetch_runner_log = raise_404
        fake = FakeGitLab(bridge_routes())
        lines = []
        scout = self.ids.Scout(self.SETTINGS, 999, fake, lines.append)
        for _ in range(9):
            scout.advance()
        self.assertEqual(scout.state.run_id, RUN_ID)
        self.assertEqual(scout.state.stopped, "runner_log_missing")
        self.assertIn("RUN_ID_PATTERN", scout.state.message)
        self.assertEqual(scout.state.found["customerId"], [])
        self.assertNotIn("customerId: ", "".join(lines))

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
