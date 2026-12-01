"""Run Playwright, copy its output to a log file, and watch that output.

Python 3.9+, standard library only.
"""

from __future__ import annotations

import collections
import contextlib
import os
import re
import signal
import subprocess
import threading
from pathlib import Path
from typing import NamedTuple

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# The lines of the list and line reporters that tell how far the run is.
PROGRESS = re.compile(r"^\s*(Running \d+ test|\[\d+/\d+\]|(✓|✘|ok|x)\s+\d+ |\d+\) )")
SUMMARY = re.compile(r"^\s*\d+ (passed|failed|flaky|skipped|did not run|interrupted)")
NO_BROWSER = "Executable doesn't exist"
TAIL_LINES = 40


class Launch(NamedTuple):
    """Where and how the command runs; timeout is in seconds, and 0 waits as long as the process runs."""

    where: Path
    env: dict
    timeout: float


class Outcome(NamedTuple):
    """How a run ended.

    summary holds the lines of Playwright that count the tests, and tail the last lines of
    its output.
    """

    exit_code: int
    timed_out: bool
    summary: list
    tail: list
    no_browser: bool


def kill_tree(process):
    """Stop the process and every process that it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)  # pylint: disable=no-member  # not on Windows


def watch(process, log, on_line):
    """Copy the output of the process to log, and return (summary, tail, no_browser).

    on_line gets every line without its colors and line end.
    """
    summary, tail, no_browser = [], collections.deque(maxlen=TAIL_LINES), False
    for raw in process.stdout:
        line = ANSI.sub("", raw).rstrip("\r\n")
        log.write(line + "\n")
        log.flush()
        tail.append(line)
        no_browser = no_browser or NO_BROWSER in line
        if SUMMARY.match(line):
            summary.append(line.strip())
        on_line(line)
    return summary, list(tail), no_browser


def start(command, launch):
    """Return the started process; its stderr goes to its stdout."""
    return subprocess.Popen(
        command,
        cwd=launch.where,
        env=launch.env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        start_new_session=os.name != "nt",
    )


def supervise(process, timeout, log, on_line):
    """Watch the process until it ends, and return its Outcome.

    The process and its children are stopped on a timeout and on an interrupt.
    """
    expired = threading.Event()

    def expire():
        expired.set()
        kill_tree(process)

    timer = threading.Timer(timeout, expire) if timeout else None
    if timer:
        timer.start()
    try:
        summary, tail, no_browser = watch(process, log, on_line)
        exit_code = process.wait()
    except KeyboardInterrupt:
        kill_tree(process)
        raise
    finally:
        if timer:
            timer.cancel()
    return Outcome(exit_code, expired.is_set(), summary, tail, no_browser)


def run(command, launch, log_path, on_line):
    """Run the command as launch says, copy its output to log_path, and return its Outcome."""
    with log_path.open("w", encoding="utf-8") as log, start(command, launch) as process:
        return supervise(process, launch.timeout, log, on_line)
