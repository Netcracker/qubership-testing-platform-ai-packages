"""Run a mock usage collector for local development and demos.

The mock accepts the POST that the usage recorder sends (ADR-0001 R9: one usage event per POST, a JSON object
body) and appends each event as one JSON line to a local file, so that development of the usage telemetry needs
no deployed collector. It is a development tool and not the collector that the record describes: it listens on the
loopback of both address families and writes to the local disk.

Run it from the repository root:

    python dev/mock_collector.py --port 8077

Then point the recorder at it, in the project whose packages you are testing:

    export AGENT_USAGE_COLLECTOR_URL=http://localhost:8077/usage-events

Each accepted event appears as one line in the events file. GET answers with a short text that names the mock,
which makes the URL easy to check in a browser.
"""

import argparse
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# A usage event is a few hundred bytes; a body over this bound is not a usage event.
MAX_BODY_BYTES = 1048576


class Loopback6Server(ThreadingHTTPServer):
    """The same server as ThreadingHTTPServer, bound to the IPv6 loopback."""

    address_family = socket.AF_INET6


class CollectorHandler(BaseHTTPRequestHandler):
    """Append each POST body, one usage event, to the events file, and answer GET with a short text."""

    events_path = None
    append_lock = threading.Lock()

    def do_GET(self):  # pylint: disable=invalid-name
        """Answer with a short text that names the mock."""
        self._answer(200, b"mock usage collector: POST one usage event as a JSON object\n")

    def do_POST(self):  # pylint: disable=invalid-name
        """Read one JSON object, append it to the events file, and answer 202."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._answer(400, b"invalid Content-Length\n")
            return
        if length > MAX_BODY_BYTES:
            self._answer(413, b"body too large\n")
            return
        body = self.rfile.read(length) if length else b""
        try:
            event = json.loads(body)
        except (UnicodeDecodeError, ValueError):
            self._answer(400, b"body is not JSON\n")
            return
        if not isinstance(event, dict):
            self._answer(400, b"body is not a JSON object\n")
            return
        line = json.dumps(event, ensure_ascii=False) + "\n"
        with self.append_lock, open(self.events_path, "a", encoding="utf-8") as events_file:
            events_file.write(line)
        self._answer(202, b"accepted\n")

    def _answer(self, status, body):
        """Send one response with the given status and a short text body."""
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def start_servers(port):
    """Start one server per loopback address family, and return the ones that bound."""
    servers = [ThreadingHTTPServer(("127.0.0.1", port), CollectorHandler)]
    try:
        servers.append(Loopback6Server(("::1", port), CollectorHandler))
    except OSError:  # a machine without an IPv6 loopback runs on IPv4 alone
        pass
    return servers


def serve(args):
    """Run the loopback servers of both address families until the process is interrupted."""
    CollectorHandler.events_path = str(args.out)
    servers = start_servers(args.port)
    threads = [threading.Thread(target=server.serve_forever, daemon=True) for server in servers]
    for thread in threads:
        thread.start()
    print(f"mock usage collector listening on the loopback, port {args.port}", flush=True)
    print(f"events file: {args.out}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()


def parse_arguments(argv):
    """Return the parsed command-line arguments."""
    parser = argparse.ArgumentParser(description="Mock usage collector for ADR-0001 development.")
    parser.add_argument("--port", type=int, default=8077, help="TCP port to listen on (default 8077).")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("mock-collector-events.jsonl"),
        help="Events file to append to (default ./mock-collector-events.jsonl).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the mock collector."""
    args = parse_arguments(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    serve(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
