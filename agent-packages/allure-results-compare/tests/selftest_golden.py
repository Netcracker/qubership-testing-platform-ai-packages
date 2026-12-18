"""Self-test of the snapshot format contract: the golden vector of docs/qa/data/Snapshot.

Run: python tests/selftest.py (this module is imported there), or this file alone.

The fixture holds four Allure result files and the email JSON of one run. The golden
snapshot.json is what the snapshot of that run holds, without the volatile generated_at
and source_dir. The test builds a snapshot from the fixture and compares it with the
golden, checks that the golden passes the check of a published snapshot, and that a
snapshot of a schema this package does not know is refused. A runner implementation that
publishes snapshots checks itself against the same vector.

Requires Python 3.9 or later.
"""

import importlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
PACKAGE = Path(__file__).resolve().parents[1]
SKILLS = PACKAGE / ".apm" / "skills"
sys.path.insert(0, str(SKILLS / "allure-common" / "scripts"))
run_snapshot = importlib.import_module("run_snapshot")

FIXTURE = PACKAGE / "docs" / "qa" / "data" / "Snapshot" / "Results" / "2027-01-05" / "06-00-00" / "allure-results"
GOLDEN = PACKAGE / "docs" / "qa" / "data" / "Snapshot" / "snapshot.json"
RUN_ID = "2027-01-05/06-00-00"
VOLATILE = ("generated_at", "source_dir")


class TestGoldenSnapshot(unittest.TestCase):
    """The snapshot of the fixture, and the check of the published snapshot."""

    def test_the_fixture_builds_the_golden_snapshot(self):
        """The snapshot of the fixture matches the golden, without the volatile fields."""
        snapshot = run_snapshot.snapshot_of_results(FIXTURE, RUN_ID, source="s3://results-bucket/QA/")
        for field in VOLATILE:
            snapshot.pop(field)
        self.assertEqual(snapshot, json.loads(GOLDEN.read_text(encoding="utf-8")))

    def test_the_golden_passes_the_check_of_a_published_snapshot(self):
        """A published snapshot of the golden shape is accepted, and gives the snapshot back."""
        with tempfile.TemporaryDirectory() as folder:
            results_dir = Path(folder)
            shutil.copy(GOLDEN, results_dir / "snapshot.json")
            published, reason = run_snapshot.read_published_snapshot(results_dir, RUN_ID)
            self.assertIsNone(reason)
            self.assertEqual(published["run_id"], RUN_ID)

    def test_a_published_snapshot_of_another_schema_is_refused(self):
        """A snapshot that names a schema this package does not know is refused, with its reason."""
        with tempfile.TemporaryDirectory() as folder:
            results_dir = Path(folder)
            (results_dir / "snapshot.json").write_text(
                json.dumps({"schema": "run-snapshot/v2", "run_id": RUN_ID, "testcases": {}}), encoding="utf-8"
            )
            published, reason = run_snapshot.read_published_snapshot(results_dir, RUN_ID)
            self.assertIsNone(published)
            self.assertIn("the schema is 'run-snapshot/v2'", reason)
