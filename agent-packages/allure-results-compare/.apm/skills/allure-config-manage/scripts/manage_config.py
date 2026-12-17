"""Show the config of the package, .allure-results-compare/config.json, and change it.

  manage_config.py                        show the config
  manage_config.py --set KEY=value [...]  change values, then show the config

The config is found from the working directory up. When there is none, the script
creates .allure-results-compare/config.json in the working directory, also before
--set. The keys are RESULTS_DIR (the results tree, a folder with the runs), OUTPUT_DIR
(the folder that receives the snapshots and the reports of a comparison), THRESHOLD
(the Jaccard similarity below which two testcase sets count as unrelated), and the S3
keys S3_URL (the results tree on S3), S3_ENDPOINT (the endpoint of an S3-compatible
store), and S3_REGION (the region of the bucket).

All values are checked before anything is written, so a wrong one changes nothing. An
empty value removes an optional setting; only THRESHOLD has a default to return to,
and an empty THRESHOLD restores 0.7.

The output is Markdown, and the agent shows it as written. Exit codes: 0 for the shown
config; 1 for an error, described by one JSON object on stderr; 2 for a wrong command
line. Error codes: bad_argument, unknown_key, invalid_value (with "problems"),
config_unreadable, config_unwritable. Python 3.9+, standard library only.
"""

import argparse
import importlib
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "allure-common" / "scripts"))
common = importlib.import_module("allure_common")

KEYS = (
    common.RESULTS_DIR,
    common.OUTPUT_DIR,
    common.THRESHOLD,
    common.S3_URL,
    common.S3_ENDPOINT,
    common.S3_REGION,
    common.SOURCE,
    common.PAGE_SIZE,
)
MEANING = {
    common.RESULTS_DIR: "the results tree: the folder with the runs YYYY-MM-DD/HH-MM-SS",
    common.OUTPUT_DIR: "the folder that receives the snapshots and the reports of a comparison",
    common.THRESHOLD: "the Jaccard similarity below which two testcase sets count as unrelated",
    common.S3_URL: "the results tree on S3, as s3://bucket/prefix/ or https://host/bucket/prefix/",
    common.S3_ENDPOINT: "the endpoint of an S3-compatible store; default: AWS S3",
    common.S3_REGION: "the region of the bucket; default: the environment, else us-east-1",
    common.SOURCE: "the current source of the runs: local or s3; empty means the one source the config holds",
    common.PAGE_SIZE: "the runs of one page of the list; 0 shows every run; default: 25",
}


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="Show or change the config of allure-results-compare.")
    parser.add_argument("--set", dest="sets", action="append", default=[], help="KEY=value; repeat for more")
    return parser.parse_args(argv)


def parse_changes(items):
    """Split KEY=value strings at the first '=' into (key, value) pairs, or fail."""
    changes = []
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key.strip():
            common.fail("bad_argument", f"--set '{item}' is not KEY=value.")
        changes.append((key.strip(), value.strip()))
    return changes


def check_value(key, value):
    """Return (the value to store, "") or (None, the problem) for a new value of a key."""
    if key == common.THRESHOLD:
        if not value:
            return common.DEFAULT_THRESHOLD, ""
        try:
            number = float(value)
        except ValueError:
            number = -1
        if not 0 < number < 1:
            return None, f"'{key}' must be a number between 0 and 1, not '{value}'"
        return number, ""
    return _check_setting_value(key, value)


def _check_setting_value(key, value):
    """Return (the value to store, "") or (None, the problem) for PAGE_SIZE or SOURCE."""
    if key == common.PAGE_SIZE and value:
        if not value.isdigit() or int(value) < 1:
            return None, f"'{key}' must be a whole number of 1 or more, not '{value}'"
        return int(value), ""
    if key == common.SOURCE and value:
        if value.lower() not in ("local", "s3"):
            return None, f"'{key}' must be 'local' or 's3', not '{value}'"
        return value.lower(), ""
    return value, _check_s3_value(key, value)


def _check_s3_value(key, value):
    """Return "" when the value of an S3 key is acceptable, else the problem with it."""
    if key == common.S3_URL and value:
        parts = urllib.parse.urlparse(value)
        hold = bool(parts.netloc) if parts.scheme == "s3" else parts.scheme in ("http", "https") and bool(parts.netloc)
        if not hold:
            return f"'{key}' must be s3://bucket/prefix/ or https://host/bucket/prefix/, not '{value}'"
    if key == common.S3_ENDPOINT and value:
        parts = urllib.parse.urlparse(value)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            return f"'{key}' must be an http:// or https:// URL, not '{value}'"
    if key == common.S3_REGION and value and not re.fullmatch(r"[A-Za-z0-9-]+", value):
        return f"'{key}' must hold letters, digits, and dashes, not '{value}'"
    return ""


def locate(data, key):
    """Return the object of the config that holds KEY, or fail when the key is unknown."""
    if key not in KEYS:
        return common.fail("unknown_key", f"'{key}' is not a key of the config. Known: {', '.join(KEYS)}.")
    return data


def shown(value):
    """Return a value as the cell of a table, and mark an empty one."""
    if value in ("", None):
        return "not set"
    text = value if isinstance(value, str) else json.dumps(value)
    fence = "``" if "`" in text else "`"
    return f"{fence}{text.replace('|', chr(92) + '|')}{fence}"


def apply_changes(path, changes):
    """Write the new values into the config and return one line for each change, or fail."""
    data, text = common.load_config_file(path)
    problems, lines = [], []
    for key, value in changes:
        target = locate(data, key)
        stored, problem = check_value(key, value)
        if problem:
            problems.append(problem)
            continue
        before = target.get(key)
        if key != common.THRESHOLD and value == "":
            target.pop(key, None)
            stored = None
        else:
            target[key] = stored
        if before == stored:
            lines.append(f"- `{key}` is already {shown(stored)}.")
        else:
            lines.append(f"- `{key}`: {shown(before)} → {shown(stored)}.")
    if problems:
        common.fail("invalid_value", "; ".join(problems) + ". Nothing was changed.", problems=problems)
    if data != common.load_config_file(path)[0]:
        common.save_config_file(path, data, text)
    return lines


def describe(config):
    """Return the lines that show the settings of the config."""
    lines = ["| Setting | Value |", "| --- | --- |"]
    for key in KEYS:
        lines.append(f"| `{key}` | {shown(config.get(key))} |")
    lines += ["", "What each setting holds:", ""]
    lines += [f"- `{key}`: {MEANING[key]}." for key in KEYS]
    threshold_note = (
        f"`{common.THRESHOLD}` returns to {common.DEFAULT_THRESHOLD} when it is set empty. "
        "The folders are given as absolute or relative paths, and nothing checks them here."
    )
    output_note = (
        "When `OUTPUT_DIR` is not set, a comparison asks for the folder: the agent asks the "
        "user, and sets it with this command."
    )
    s3_note = (
        "When `S3_URL` is set, the runs come from S3, and an explicit `--dir` reads a local "
        "tree instead. The credentials for S3 come from the environment: AWS_ACCESS_KEY_ID "
        "and AWS_SECRET_ACCESS_KEY, with the optional AWS_SESSION_TOKEN; without them, "
        "s3-credentials.json next to this config, else the requests go unsigned."
    )
    lines += ["", threshold_note, "", output_note, "", s3_note]
    return lines


def main():
    """Create the config when there is none, apply the changes, and print the config."""
    args = parse_arguments()
    common.use_utf8_output()
    changes = parse_changes(args.sets)
    path = common.find_config()
    lines = []
    if path is None:
        path = common.create_config_file()
        lines += [f"Created `{path}`.", ""]
    if changes:
        lines += ["Changes:", "", *apply_changes(path, changes), ""]
    config, _ = common.load_config_file(path)
    print("\n".join([*lines, f"Config: `{path}`.", "", *describe(config)]))


if __name__ == "__main__":
    sys.exit(main())
