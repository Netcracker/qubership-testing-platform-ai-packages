"""Self-test of the mock usage collector of dev.

Run: python dev/test_mock_collector.py

It starts the collector on the IPv4 loopback, sends requests with urllib and raw
http.client, and checks the answers and the events file: a JSON object accepted as 202
and appended as one line, a body that is no JSON and a JSON that is no object refused
as 400, a broken Content-Length refused as 400, a Content-Length over the bound refused
as 413 without reading the body, and GET answered with the naming text.
Requires Python 3.9 or later.
"""

import http.client
import importlib.util
import json
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
MODULE = Path(__file__).resolve().parent / "mock_collector.py"


def load_mock():
    """Return the module object of dev/mock_collector.py."""
    spec = importlib.util.spec_from_file_location("mock_collector", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MockCase(unittest.TestCase):
    """Start the collector on the IPv4 loopback, and read its answers and events file."""

    def setUp(self):
        self.mock = load_mock()
        self.home = Path(tempfile.mkdtemp(prefix="mock-collector-selftest-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.events = self.home / "events.jsonl"
        self.mock.CollectorHandler.events_path = str(self.events)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.mock.CollectorHandler)
        self.addCleanup(self.stop_server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/usage-events"

    def stop_server(self):
        """Stop the serving thread first, and close the socket after it."""
        self.server.shutdown()
        self.server.server_close()

    def post(self, body):
        """POST the given object as JSON and return (status, text)."""
        request = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            code, text = exc.code, exc.read().decode("utf-8")
            exc.close()
            return code, text

    def raw_post(self, body, headers):
        """Send one raw POST with the given headers, and return (status, text)."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("POST", "/usage-events", body=body, headers=headers)
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8")
        finally:
            connection.close()

    def lines(self):
        """Return the parsed events of the events file, or [] when the file does not exist."""
        if not self.events.exists():
            return []
        return [json.loads(line) for line in self.events.read_text(encoding="utf-8").splitlines()]

    def test_an_object_is_accepted_and_appended(self):
        """One POST of a JSON object answers 202 and appends the object as one line."""
        status, text = self.post({"ts": "2026-12-24T10:00:00Z", "package": "p"})
        self.assertEqual((status, text), (202, "accepted\n"))
        self.assertEqual(self.lines(), [{"ts": "2026-12-24T10:00:00Z", "package": "p"}])

    def test_a_body_that_is_no_json_is_refused(self):
        """A body that is no JSON answers 400 and appends nothing."""
        status, _ = self.raw_post(b"not json", {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(self.lines(), [])

    def test_a_json_that_is_no_object_is_refused(self):
        """A JSON value that is no object answers 400 and appends nothing."""
        self.assertEqual(self.post([1, 2])[0], 400)
        self.assertEqual(self.lines(), [])

    def test_a_broken_content_length_is_refused(self):
        """A Content-Length that is no number answers 400."""
        status, _ = self.raw_post(b"x", {"Content-Length": "abc"})
        self.assertEqual(status, 400)

    def test_an_oversized_body_is_refused_without_reading(self):
        """A Content-Length over the bound answers 413 even when the body is small."""
        status, text = self.raw_post(b"x", {"Content-Length": str(self.mock.MAX_BODY_BYTES + 1)})
        self.assertEqual((status, text), (413, "body too large\n"))
        self.assertEqual(self.lines(), [])

    def test_get_answers_with_the_naming_text(self):
        """GET answers 200 with a text that names the mock."""
        with urllib.request.urlopen(f"http://127.0.0.1:{self.server.server_port}/", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"mock usage collector", response.read())

    def test_the_ipv6_loopback_binds(self):
        """The mock binds the IPv6 loopback too, where the machine has one."""
        try:
            server = self.mock.Loopback6Server(("::1", 0), self.mock.CollectorHandler)
        except OSError:
            self.skipTest("no IPv6 loopback on this machine")
        server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
