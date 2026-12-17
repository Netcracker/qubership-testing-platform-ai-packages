"""Shared code of the allure-results-compare skills: the config, the runs, and the paths.

The config is `.allure-results-compare/config.json`, found from the working directory
up. It holds RESULTS_DIR (the folder with the run tree), OUTPUT_DIR (the folder that
receives the snapshots and the reports of a comparison), and THRESHOLD. The keys
S3_URL, S3_ENDPOINT, and S3_REGION name a results tree on S3 as the source instead.

A run is the folder `YYYY-MM-DD/HH-MM-SS` of the results tree, and its Allure results
are `YYYY-MM-DD/HH-MM-SS/allure-results/*-result.json`. The run id is the two folder
names joined with `/`, for example `2026-12-15/01-27-18`. The ids sort chronologically,
because both names are zero-padded.

A script prints its result on stdout in Markdown. An error is one JSON object on
stderr, `{"ok": false, "error": "<code>", "message": "<text>"}`, with exit status 1.

Python 3.9+, standard library only.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import NoReturn

CONFIG_DIR = ".allure-results-compare"
CONFIG_FILE = "config.json"
RESULTS_DIR = "RESULTS_DIR"
OUTPUT_DIR = "OUTPUT_DIR"
THRESHOLD = "THRESHOLD"
S3_URL = "S3_URL"
S3_ENDPOINT = "S3_ENDPOINT"
S3_REGION = "S3_REGION"
SOURCE = "SOURCE"
PAGE_SIZE = "PAGE_SIZE"
DEFAULT_THRESHOLD = 0.7
DEFAULT_PAGE_SIZE = 25

TEMPLATE = {
    RESULTS_DIR: "",
    OUTPUT_DIR: "",
    THRESHOLD: DEFAULT_THRESHOLD,
    S3_URL: "",
    S3_ENDPOINT: "",
    S3_REGION: "",
    SOURCE: "",
    PAGE_SIZE: "",
}

DAY_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_DIR = re.compile(r"^\d{2}-\d{2}-\d{2}$")


def use_utf8_output():
    """Make stdout and stderr UTF-8, so a Windows console prints all characters."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:  # a stream without reconfigure, for example StringIO
            pass


def fail(error, message, **extra) -> NoReturn:
    """Print one JSON error object on stderr and exit with status 1."""
    print(json.dumps({"ok": False, "error": error, "message": message, **extra}), file=sys.stderr)
    sys.exit(1)


def find_config(start=None):
    """Return the path of the config, found from the working directory up, or None."""
    return find_in_config_dir(CONFIG_FILE, start)


def find_in_config_dir(name, start=None):
    """Return the path of a file of the config folder, found from the working directory up, or None."""
    current = Path(start or Path.cwd()).resolve()
    while True:
        candidate = current / CONFIG_DIR / name
        if candidate.is_file():
            return candidate
        parent = current.parent
        if parent == current:
            return None
        current = parent


def load_config_file(path):
    """Return (the parsed config, the raw text), or fail with config_unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text), text
    except (OSError, ValueError) as exc:
        fail("config_unreadable", f"Cannot read the config {path}: {exc}")


def load_config(required=False):
    """Return (the config, its path), found from the working directory up.

    With required, a missing config is an error. Without it, the pair is ({}, None),
    and the script works from its options alone.
    """
    path = find_config()
    if path is None:
        if required:
            fail(
                "config_missing",
                f"No {CONFIG_DIR}/{CONFIG_FILE} in the working directory or above. "
                "Run /allure-config to create it, or give --dir.",
            )
        return {}, None
    data, _ = load_config_file(path)
    if not isinstance(data, dict):
        fail("config_unreadable", f"The config {path} holds no JSON object.")
    return data, path


def save_config_file(path, data, old_text):
    """Write the config back, keeping the trailing newline of the old text."""
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if old_text.endswith("\r\n"):
        text += "\r\n"
    elif old_text.endswith("\n"):
        text += "\n"
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        fail("config_unwritable", f"Cannot write {path}: {exc}")


def create_config_file():
    """Create the config in the working directory and return its path."""
    path = Path.cwd() / CONFIG_DIR / CONFIG_FILE
    try:
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(TEMPLATE, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        fail("config_unwritable", f"Cannot create {path}: {exc}")
    return path


def results_dir(config, override, from_config=True):
    """Return the base folder of the runs, or fail with results_dir_missing."""
    value = (override or (config.get(RESULTS_DIR) if from_config else "") or "").strip()
    if not value:
        fail(
            "results_dir_missing",
            f"No results folder. Set {RESULTS_DIR} in the config with /allure-config, or give --dir.",
        )
    path = Path(value)
    if not path.is_dir():
        fail("results_dir_missing", f"The results folder does not exist: {value}")
    return path


def output_dir(config, override):
    """Return the folder that receives the snapshots and the reports, or fail."""
    value = (override or config.get(OUTPUT_DIR) or "").strip()
    if not value:
        fail(
            "output_dir_missing",
            f"No output folder. Ask the user for the folder, and set {OUTPUT_DIR} in the config with /allure-config.",
        )
    path = Path(value)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        fail("output_dir_unwritable", f"Cannot create the output folder {value}: {exc}")
    return path


def discover_runs(base):
    """Return the run ids of the results tree, sorted from the oldest to the newest."""
    runs = []
    for day in sorted(path.name for path in base.iterdir() if path.is_dir() and DAY_DIR.match(path.name)):
        day_path = base / day
        times = sorted(path.name for path in day_path.iterdir() if path.is_dir() and TIME_DIR.match(path.name))
        for time_dir in times:
            runs.append(f"{day}/{time_dir}")
    return runs


def resolve_run(runs, spec):
    """Return the one run id that SPEC names, or fail with run_not_found or ambiguous_run."""
    if spec in runs:
        return spec
    matches = [run for run in runs if spec in run.replace("/", "-")]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        fail(
            "ambiguous_run",
            f"'{spec}' matches {len(matches)} runs. Give one of: " + ", ".join(matches) + ".",
            matches=matches,
        )
    fail("run_not_found", f"No run matches '{spec}'. Runs are named YYYY-MM-DD/HH-MM-SS.")


def run_slug(run_id):
    """Return the run id without the slash, for file and folder names."""
    return run_id.replace("/", "-")


def results_of_run(base, run_id):
    """Return the folder that holds the *-result.json files of the run, or fail."""
    run_dir = base / run_id.replace("/", os.sep)
    results = run_dir / "allure-results"
    for candidate in (results, run_dir):
        if candidate.is_dir() and list(candidate.glob("*-result.json")):
            return candidate
    fail("run_results_missing", f"The run {run_id} has no *-result.json files under {base}.")


def run_folder(base, run_id):
    """Return the folder of the run, whether or not it has results yet."""
    return base / run_id.replace("/", os.sep)
