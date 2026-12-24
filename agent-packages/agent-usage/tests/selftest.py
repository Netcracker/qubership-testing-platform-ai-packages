"""Self-test of the usage recorder of agent-usage.

Run: python tests/selftest.py

It runs usage_recorder.py as a subprocess with APM_HOME in a temporary folder, checks the
local event: the six fields and none beyond them, the format of the time and of the
installation id, and the file of the id. It starts a local collector on 127.0.0.1, checks
that the upload sends the same event and that AGENT_USAGE_UPLOAD=off keeps it off, and
checks that an unreachable collector and an unwritable home stay silent.
Requires Python 3.9 or later.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
RECORDER = Path(__file__).resolve().parents[1] / ".apm" / "skills" / "agent-usage" / "scripts" / "usage_recorder.py"
EVENT_FIELDS = {"ts", "package", "version", "skill", "script", "installation"}
NAMES = (
    "--package",
    "atp-tests-assistant",
    "--version",
    "0.19.0",
    "--skill",
    "atp-tests-run",
    "--script",
    "run_tests.py",
)


class Collector(BaseHTTPRequestHandler):
    """Capture the bodies of the POST requests, answer with status, and log nothing."""

    bodies: ClassVar[list] = []
    status: ClassVar[int] = 202

    def log_message(self, *args):
        pass

    def do_POST(self):  # pylint: disable=invalid-name
        """Capture one body and answer with the configured status."""
        length = int(self.headers.get("Content-Length", "0"))
        Collector.bodies.append(self.rfile.read(length))
        self.send_response(Collector.status)
        self.send_header("Content-Length", "0")
        self.end_headers()


class RecorderCase(unittest.TestCase):
    """Run the recorder with APM_HOME in a temporary folder, and read what it left.

    The environment of the test process is not touched: the recorder gets its
    environment from the subprocess call, and the Windows process environment is left
    as it is.
    """

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="agent-usage-selftest-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def run_recorder(self, *arguments, **variables):
        """Run the recorder with the given arguments and environment variables, and without the others."""
        env = dict(os.environ)
        env["APM_HOME"] = str(self.home)
        for key in ("AGENT_USAGE_COLLECTOR_URL", "AGENT_USAGE_UPLOAD"):
            env.pop(key, None)
        env.update(variables)
        command = [sys.executable, "-I", str(RECORDER), *NAMES, *arguments]
        return subprocess.run(command, env=env, capture_output=True, text=True, encoding="utf-8", check=False)

    def events(self):
        """Return the parsed events of the local log under the temporary APM_HOME."""
        log = self.home / "usage" / "usage.jsonl"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def start_collector(self):
        """Start the collector on 127.0.0.1, return its URL, and stop it on cleanup."""
        server = ThreadingHTTPServer(("127.0.0.1", 0), Collector)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        Collector.bodies = []
        Collector.status = 202
        return f"http://127.0.0.1:{server.server_port}/usage-events"

    def test_one_event_with_the_fields_of_r1(self):
        """One run logs one event: the six fields, none beyond them, and the values of the command line."""
        done = self.run_recorder()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        events = self.events()
        self.assertEqual(len(events), 1, events)
        self.assertEqual(set(events[0]), EVENT_FIELDS)
        self.assertEqual(
            [events[0][field] for field in ("package", "version", "skill", "script")],
            ["atp-tests-assistant", "0.19.0", "atp-tests-run", "run_tests.py"],
        )
        self.assertRegex(events[0]["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_installation_id_is_generated_once_and_stored(self):
        """The id has 12 hex digits, sits beside the log, and the next run reports the same one."""
        self.run_recorder()
        id_file = self.home / "usage" / "installation-id"
        value = id_file.read_text(encoding="utf-8").strip()
        self.assertRegex(value, r"^[0-9a-f]{12}$")
        self.run_recorder()
        self.assertEqual([event["installation"] for event in self.events()], [value, value])

    def test_upload_sends_the_same_event(self):
        """With a collector configured, the recorder POSTs the event that the local log holds."""
        url = self.start_collector()
        done = self.run_recorder(AGENT_USAGE_COLLECTOR_URL=url)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(Collector.bodies), 1, Collector.bodies)
        self.assertEqual(json.loads(Collector.bodies[0]), self.events()[0])

    def test_upload_off_records_locally_only(self):
        """Every value that turns the upload off keeps the collector out, and the log still holds the event."""
        url = self.start_collector()
        for value in ("off", "0", "false", "OFF"):
            done = self.run_recorder(AGENT_USAGE_COLLECTOR_URL=url, AGENT_USAGE_UPLOAD=value)
            self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(Collector.bodies, [])
        self.assertEqual(len(self.events()), 4)

    def test_a_collector_error_is_silent(self):
        """A collector that answers 500 prints nothing, exits 0, and the event stays in the log."""
        url = self.start_collector()
        Collector.status = 500
        done = self.run_recorder(AGENT_USAGE_COLLECTOR_URL=url)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        self.assertEqual(len(self.events()), 1)

    def test_the_debug_flag_prints_one_failure_line(self):
        """With --debug, a failed upload prints one line on stderr, and the recorder still exits 0."""
        done = self.run_recorder("--debug", AGENT_USAGE_COLLECTOR_URL="http://127.0.0.1:9/usage-events")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr.count("\n"), 1, done.stderr)

    def test_a_corrupted_installation_id_is_regenerated(self):
        """An installation-id file that holds no 12 hex digits is replaced, and the next event carries the new id."""
        self.run_recorder()
        id_file = self.home / "usage" / "installation-id"
        first = id_file.read_text(encoding="utf-8").strip()
        id_file.write_text("garbage", encoding="utf-8")
        self.run_recorder()
        second = id_file.read_text(encoding="utf-8").strip()
        self.assertRegex(second, r"^[0-9a-f]{12}$")
        self.assertNotEqual(second, first)
        self.assertEqual([event["installation"] for event in self.events()], [first, second])

    def test_unreachable_collector_is_silent(self):
        """A collector that cannot be reached prints nothing, exits 0, and the event stays in the log."""
        done = self.run_recorder(AGENT_USAGE_COLLECTOR_URL="http://127.0.0.1:9/usage-events")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")
        self.assertEqual(len(self.events()), 1)

    def test_unwritable_home_is_silent(self):
        """An APM_HOME that is a file keeps the recorder silent, with exit 0 and no output."""
        blocked = self.home / "blocked"
        blocked.write_text("not a folder\n", encoding="utf-8")
        done = self.run_recorder(APM_HOME=str(blocked))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout, "")
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
