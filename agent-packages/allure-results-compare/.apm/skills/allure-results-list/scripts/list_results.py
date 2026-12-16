"""List the runs of the results tree, with their counts.

  list_results.py                 list every run
  list_results.py --date TEXT     keep the runs whose id contains TEXT

The runs come from the results tree, RESULTS_DIR of the config or --dir. For each run
the script reports the testcase counts and the pass rate, from the email JSON of the
run when it is there, else from its *-result.json files. The list is sorted from the
oldest run to the newest, and the two newest runs are the pair that compare_results.py
takes without --run and --vs.

The output is Markdown, and the agent shows it as written. Exit codes: 0 for a list,
1 for an error, described by one JSON object on stderr, and 2 for a wrong command
line. Python 3.9+, standard library only.
"""

import argparse
import glob
import importlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "allure-common" / "scripts"))
common = importlib.import_module("allure_common")
run_snapshot = importlib.import_module("run_snapshot")

EMPTY = {"total": "-", "passed": "-", "failed": "-", "broken": "-", "skipped": "-", "pass_rate": "-"}


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="List the runs of the results tree of Allure.")
    parser.add_argument("--date", default="", help="keep the runs whose id contains this text")
    parser.add_argument("--dir", default="", help="the results tree; default: RESULTS_DIR of the config")
    return parser.parse_args(argv)


def counts_of_run(base, run_id):
    """Return the counts of one run, with `-` for a number the run does not report."""
    counts = dict(EMPTY)
    folder = base / run_id.replace("/", "/")
    email = None
    for candidate in (folder / "allure-results", folder):
        if not candidate.is_dir():
            continue
        email = email or run_snapshot.read_aggregate(candidate)
        files = sorted(glob.glob(str(candidate / "*-result.json")))
        if files and email is None:
            results = [json.loads(Path(file).read_text(encoding="utf-8")) for file in files]
            email = run_snapshot.compute_aggregate(results)
    if email is not None:
        for key in EMPTY:
            counts[key] = email.get(key, "-")
            if counts[key] is None:
                counts[key] = "-"
    return counts


def main():
    """List the runs of the results tree as a table."""
    args = parse_arguments()
    common.use_utf8_output()
    config, path = common.load_config()
    base = common.results_dir(config, args.dir)
    runs = common.discover_runs(base)
    if args.date:
        runs = [run for run in runs if args.date in run]
    lines = [f"Runs of `{base}` (config: `{path}`):" if path else f"Runs of `{base}`:", ""]
    if not runs:
        lines.append(f"No run matches `{args.date}`." if args.date else "The results tree holds no runs yet.")
        print("\n".join(lines))
        return 0
    lines += [
        "| Run | Testcases | Passed | Failed | Broken | Skipped | Pass rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for run in runs:
        counts = counts_of_run(base, run)
        lines.append(
            f"| `{run}` | {counts['total']} | {counts['passed']} | {counts['failed']} | {counts['broken']} "
            f"| {counts['skipped']} | {counts['pass_rate']} |"
        )
    lines += ["", f"{len(runs)} run(s). The two newest ones are the pair that a comparison takes by default."]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
