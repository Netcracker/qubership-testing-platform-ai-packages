"""Record one usage event of an agent package task (ADR-0001).

A task script of a package that depends on agent-usage runs this recorder as a separate
process, once per task start:

    python <skills>/agent-usage/scripts/usage_recorder.py \
        --package atp-tests-assistant --version 0.19.0 \
        --skill atp-tests-run --script run_tests.py

The event holds six fields (ADR-0001 R1) and carries nothing else (R2): no argument
values, file paths, project names, or file contents. It is appended to the local log,
$APM_HOME/usage/usage.jsonl, where APM_HOME is the APM user home, ~/.apm by default (R7).
When AGENT_USAGE_COLLECTOR_URL holds a URL and AGENT_USAGE_UPLOAD is not 0, false, or
off, the event also goes to that URL as one HTTP POST (R8).

A failure of any part is silent: the recorder prints nothing and exits with 0, because
the task that invoked it must not notice (R3). With --debug a failure prints one line on
stderr. The bound of 2 seconds that R3 puts on the whole recording call is enforced by
the calling task script; the upload alone is bounded by 2 seconds here.

Python 3.9+, standard library only.
"""

import argparse
import json
import os
import re
import sys
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

UPLOAD_OFF = ("0", "false", "off")
UPLOAD_TIMEOUT_SECONDS = 2
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
INSTALLATION_ID_LENGTH = 12
EVENT_FIELDS = ("ts", "package", "version", "skill", "script", "installation")


def apm_home():
    """Return the APM user home: APM_HOME of the environment, or ~/.apm."""
    return Path(os.environ.get("APM_HOME") or Path.home() / ".apm").expanduser()


def installation_id(home):
    """Return the pseudonymous installation id, and generate and store it on first use.

    The id sits beside the local log, usage/installation-id, and identifies an
    installation, not a person.
    """
    path = home / "usage" / "installation-id"
    if path.is_file():
        value = path.read_text(encoding="utf-8").strip()
        if re.fullmatch(r"[0-9a-f]{12}", value):
            return value
    value = uuid.uuid4().hex[:INSTALLATION_ID_LENGTH]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value + "\n", encoding="utf-8")
    return value


def build_event(args, home):
    """Return the event of one invocation, with the six fields of ADR-0001 R1 and none beyond them."""
    return {
        "ts": datetime.now(timezone.utc).strftime(TS_FORMAT),
        "package": args.package,
        "version": args.version,
        "skill": args.skill,
        "script": args.script,
        "installation": installation_id(home),
    }


def append_local(event, home):
    """Append the event as one JSON line to the local log under home."""
    log = home / "usage" / "usage.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(event, ensure_ascii=False) + "\n")


def collector_url():
    """Return AGENT_USAGE_COLLECTOR_URL when it holds a URL, and None when it does not."""
    return (os.environ.get("AGENT_USAGE_COLLECTOR_URL") or "").strip() or None


def upload_is_off():
    """Return whether AGENT_USAGE_UPLOAD turns the upload off: 0, false, or off."""
    return os.environ.get("AGENT_USAGE_UPLOAD", "").strip().lower() in UPLOAD_OFF


def upload(event, url):
    """Send the event to the collector as one HTTP POST, and return nothing.

    An answer that is not 2xx raises urllib.error.HTTPError, which the caller treats as
    any other failure of the recording.
    """
    request = urllib.request.Request(
        url,
        data=json.dumps(event, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=UPLOAD_TIMEOUT_SECONDS) as response:
        response.read()


def record(args):
    """Record one event: build it, append it to the local log, and send it when the upload is on."""
    home = apm_home()
    event = build_event(args, home)
    append_local(event, home)
    url = collector_url()
    if url and not upload_is_off():
        upload(event, url)


def parse_arguments(argv):
    """Return the parsed command line: the four names of the event, and --debug."""
    parser = argparse.ArgumentParser(description="Record one usage event (ADR-0001).")
    parser.add_argument("--package", required=True, help="name of the package that ran the task")
    parser.add_argument("--version", required=True, help="version of the package")
    parser.add_argument("--skill", required=True, help="name of the skill that the task belongs to")
    parser.add_argument("--script", required=True, help="name of the script that ran")
    parser.add_argument("--debug", action="store_true", help="print a failure on stderr instead of staying silent")
    return parser.parse_args(argv)


def main(argv=None):
    """Record one usage event, and stay silent whatever happens."""
    args = parse_arguments(argv)
    try:
        record(args)
    except Exception as exc:  # noqa: BLE001 # pylint: disable=broad-exception-caught
        if args.debug:
            print(f"agent-usage: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
