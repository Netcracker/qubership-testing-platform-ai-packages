"""Build the snapshot of one run from its Allure results.

A snapshot is the canonical form of a run: the run id, the aggregate counts, and one
entry per testcase, keyed by its `fullName`. The entry holds the status, the duration,
and the tree of the steps with normalized names, so that a comparison never reads the
raw Allure results again. The step names hide the values that differ from run to run:
every long random token becomes `{id}`, and every run of digits becomes `#`.

The snapshot also records the first failed step of a testcase and its message, which is
what the agent reports for a testcase that changed its status. When the folder holds
`email-notification-results-generated.json`, its counts come along as `email_aggregate`.

Python 3.9+, standard library only.
"""

import glob
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import allure_common as common
import s3_source

SCHEMA = "run-snapshot/v1"
MAX_MESSAGE_LEN = 400

RANDOM_TOKEN = re.compile(r"\b[a-z0-9]{12,}\b")
DIGITS = re.compile(r"\d+")


def normalize_step_name(name):
    """Return the name of a step with its run-specific values masked."""
    if not name:
        return "<unnamed>"
    return DIGITS.sub("#", RANDOM_TOKEN.sub("{id}", name))


def first_failed_step(steps):
    """Return (the path of the names, the message) of the first failed step, or (None, None)."""
    for step in steps or []:
        if step.get("status") == "failed":
            details = step.get("statusDetails") or {}
            return [step.get("name") or "<unnamed>"], (details.get("message") or "")[:MAX_MESSAGE_LEN]
        rest_path, message = first_failed_step(step.get("steps"))
        if rest_path is not None:
            return [step.get("name") or "<unnamed>"] + rest_path, message
    return None, None


def build_step_tree(steps):
    """Return the steps as a compact tree of {n: name, s: status, c: children}."""
    return [
        {"n": normalize_step_name(step.get("name")), "s": step.get("status"), "c": build_step_tree(step.get("steps"))}
        for step in steps or []
    ]


def read_aggregate(results_dir):
    """Return the counts of the run, from the email JSON when it is there, else computed."""
    email_path = results_dir / "email-notification-results-generated.json"
    if email_path.is_file():
        try:
            data = json.loads(email_path.read_text(encoding="utf-8"))
            counts = data.get("test_results") or {}
            if counts.get("total_count") is not None:
                return {
                    "total": counts.get("total_count"),
                    "passed": counts.get("passed_count"),
                    "failed": counts.get("failed_count"),
                    "broken": counts.get("broken_count"),
                    "skipped": counts.get("skipped_count"),
                    "pass_rate": counts.get("pass_rate"),
                    "source": "email-notification-results-generated.json",
                }
        except (OSError, ValueError):
            pass  # a broken email JSON falls back to the computed counts
    return None


def compute_aggregate(results):
    """Return the counts of the run from the parsed *-result.json files."""
    counts = {"passed": 0, "failed": 0, "broken": 0, "skipped": 0, "unknown": 0}
    for result in results:
        status = result.get("status") or "unknown"
        counts[status if status in counts else "unknown"] += 1
    total = len(results)
    pass_rate = round(100.0 * counts["passed"] / total, 2) if total else 0.0
    return dict(counts, total=total, pass_rate=pass_rate, source="*-result.json")


def build_snapshot(base, run_id, source=None):
    """Return the snapshot of one run of the results tree."""
    return snapshot_of_results(common.results_of_run(base, run_id), run_id, source)


def snapshot_of_results(results_dir, run_id, source=None):
    """Return the snapshot of one run from its folder of Allure results."""
    files = sorted(glob.glob(str(results_dir / "*-result.json")))
    if not files:
        common.fail("run_results_missing", f"The run {run_id} has no *-result.json files in {results_dir}.")
    results = [json.loads(Path(file).read_text(encoding="utf-8")) for file in files]

    testcases = {}
    for result in results:
        full_name = result.get("fullName") or result.get("name") or "<unnamed>"
        start, stop = result.get("start"), result.get("stop")
        entry = {
            "name": result.get("name"),
            "status": result.get("status") or "unknown",
            "duration_ms": stop - start if isinstance(start, int) and isinstance(stop, int) else None,
            "steps": build_step_tree(result.get("steps")),
        }
        failed_path, failed_message = first_failed_step(result.get("steps"))
        if failed_path is not None:
            entry["first_failed_step"] = failed_path
            entry["first_failed_message"] = failed_message
        testcases[full_name] = entry

    aggregate = read_aggregate(results_dir) or compute_aggregate(results)
    snapshot = {
        "schema": SCHEMA,
        "run_id": run_id,
        "source_dir": str(results_dir),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "aggregate": aggregate,
        "testcases": testcases,
    }
    if source:
        snapshot["source"] = source
    return snapshot


def read_published_snapshot(results_dir, run_id):
    """Return (the published snapshot of the run, None), or (None, the reason it is not usable).

    The published snapshot of the run is snapshot.json in the folder of the results,
    written by the runners at test time. A snapshot that names another run, holds a
    schema that this package does not know, or counts fewer testcases than it holds,
    is not usable, and the caller falls back to the raw files.
    """
    path = results_dir / s3_source.SNAPSHOT_FILE
    if not path.is_file():
        return None, "no published snapshot"
    snapshot, problem = _published_snapshot_of(path, run_id)
    return (None, problem) if problem else (snapshot, None)


def _published_snapshot_of(path, run_id):
    """Return (the parsed published snapshot, "") or (None, the problem with it)."""
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"the published snapshot cannot be read: {exc}"
    problem = _snapshot_problem_of(snapshot, run_id)
    return (snapshot, "") if problem is None else (None, problem)


def _snapshot_problem_of(snapshot, run_id):
    """Return the problem with a parsed published snapshot, or None."""
    if not isinstance(snapshot, dict):
        return "the published snapshot holds no JSON object"
    if snapshot.get("schema") != SCHEMA:
        return f"the schema is {snapshot.get('schema')!r}, not {SCHEMA!r}"
    if snapshot.get("run_id") != run_id:
        return f"the run_id {snapshot.get('run_id')!r} does not name the run {run_id}"
    if not isinstance(snapshot.get("testcases"), dict):
        return "the testcases of the published snapshot are missing"
    total = (snapshot.get("aggregate") or {}).get("total")
    if isinstance(total, int) and total < len(snapshot["testcases"]):
        return "the aggregate of the published snapshot counts fewer testcases than it holds"
    return None


def snapshot_of_s3_run(source, run_id):
    """Return (the snapshot of one run of the S3 source, the note of a fallback, or None).

    The published snapshot of the run comes first. When it is missing, the raw files
    of the run are materialized, the snapshot is built from them, and it takes the
    place of the published one in the cache, with the raw files deleted after it. A
    published snapshot that does not pass the check also falls back to the raw files,
    and the note tells the user about it.
    """
    results_dir = s3_source.materialize_run(source, run_id)
    published, reason = read_published_snapshot(results_dir, run_id)
    if published is not None:
        return published, None
    results_dir = s3_source.materialize_run(source, run_id, use_published=False)
    snapshot = snapshot_of_results(results_dir, run_id, source=source.display())
    s3_source.write_cache_snapshot(results_dir, snapshot)
    s3_source.prune_raw_files(results_dir)
    note = f"the published snapshot is not usable: {reason}" if reason != "no published snapshot" else None
    return snapshot, note
