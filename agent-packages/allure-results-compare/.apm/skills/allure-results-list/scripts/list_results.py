"""List the runs of the results tree, with their counts.

  list_results.py                 list every run
  list_results.py --date TEXT     keep the runs whose id contains TEXT

The runs come from the results tree, RESULTS_DIR of the config or --dir, or from an S3
source: --source URL, or the parts --bucket, --prefix, --endpoint, --region, or the
S3_ keys of the config. An explicit --dir wins over the source of the config, and a
source together with --dir is an error. On S3 the counts come from the snapshot or
the email JSON of a run alone: the raw *-result.json files are never downloaded for
the listing, and a run without either shows `-`. For each local run the script
reports the testcase counts and the pass rate, from the email JSON of the run when
it is there, else from its *-result.json files. The list is sorted from the oldest
run to the newest, and the two newest runs are the pair that compare_results.py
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

# The bootstrap of the script, with the imports of the shared code, is the same in
# every script of the package.
# pylint: disable=duplicate-code
sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "allure-common" / "scripts"))
common = importlib.import_module("allure_common")
run_snapshot = importlib.import_module("run_snapshot")
s3_source = importlib.import_module("s3_source")

EMPTY = {"total": "-", "passed": "-", "failed": "-", "broken": "-", "skipped": "-", "pass_rate": "-"}


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="List the runs of the results tree of Allure.")
    parser.add_argument("--date", default="", help="keep the runs whose id contains this text")
    parser.add_argument("--dir", default="", help="the local results tree; default: RESULTS_DIR of the config")
    parser.add_argument(
        "--source", default="", help="the results tree on S3, s3://bucket/prefix/ or https://host/bucket/prefix/"
    )
    parser.add_argument("--bucket", default="", help="the bucket of the results on S3, instead of --source")
    parser.add_argument("--prefix", default="", help="the key prefix of the results in the bucket")
    parser.add_argument("--endpoint", default="", help="the endpoint of an S3-compatible store; default: AWS S3")
    parser.add_argument(
        "--region", default="", help="the region of the bucket; default: the environment, else us-east-1"
    )
    return parser.parse_args(argv)


def aggregate_of_local(base, run_id):
    """Return the counts of a local run, from its email JSON or its raw files."""
    folder = base / run_id
    aggregate = None
    for candidate in (folder / "allure-results", folder):
        if not candidate.is_dir():
            continue
        aggregate = aggregate or run_snapshot.read_aggregate(candidate)
        files = sorted(glob.glob(str(candidate / "*-result.json")))
        if files and aggregate is None:
            results = [json.loads(Path(file).read_text(encoding="utf-8")) for file in files]
            aggregate = run_snapshot.compute_aggregate(results)
    return aggregate


def aggregate_of_s3(source, run_id):
    """Return the counts of a run on S3, from its snapshot or its email JSON alone."""
    directory = s3_source.materialize_run(source, run_id, allow_raw=False)
    published, _ = run_snapshot.read_published_snapshot(directory, run_id)
    if published is not None:
        return published.get("aggregate")
    return run_snapshot.read_aggregate(directory)


def counts_of_run(source, base, run_id):
    """Return the counts of one run, with `-` for a number the run does not report."""
    counts = dict(EMPTY)
    aggregate = aggregate_of_s3(source, run_id) if source else aggregate_of_local(base, run_id)
    if aggregate is not None:
        for key in EMPTY:
            counts[key] = aggregate.get(key, "-")
            if counts[key] is None:
                counts[key] = "-"
    return counts


def main():
    """List the runs of the results tree as a table."""
    args = parse_arguments()
    common.use_utf8_output()
    config, path = common.load_config()
    source, runs, where, base = s3_source.resolved_runs(
        {name: getattr(args, name) for name in s3_source.OPTIONS}, config, args.dir
    )
    if args.date:
        runs = [run for run in runs if args.date in run]
    lines = [f"Runs of `{where}` (config: `{path}`):" if path else f"Runs of `{where}`:", ""]
    if not runs:
        lines.append(f"No run matches `{args.date}`." if args.date else "The results tree holds no runs yet.")
        print("\n".join(lines))
        return 0
    lines += [
        "| Run | Testcases | Passed | Failed | Broken | Skipped | Pass rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for run in runs:
        counts = counts_of_run(source, base, run)
        lines.append(
            f"| `{run}` | {counts['total']} | {counts['passed']} | {counts['failed']} | {counts['broken']} "
            f"| {counts['skipped']} | {counts['pass_rate']} |"
        )
    lines += ["", f"{len(runs)} run(s). The two newest ones are the pair that a comparison takes by default."]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
