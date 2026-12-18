"""List the runs of the results tree, with their counts.

  list_results.py                 list every run
  list_results.py --date TEXT     keep the runs whose id contains TEXT

The runs come from the results tree, RESULTS_DIR of the config or --dir, or from an S3
source: --source URL, or the parts --bucket, --prefix, --endpoint, --region, or the
S3_ keys of the config. The table is sorted from the newest run to the oldest, one page
at a time: PAGE_SIZE of the config, or --page-size, runs hold a page, 25 by default, 0
shows every run, and --page picks the page. The counts of a page come from the snapshot
or the email JSON of that page's runs alone: on S3 the raw *-result.json files are never
downloaded for a listing, and a run without either shows `-`. Locally the counts come
from the email JSON of the run when it is there, else from its `*-result.json` files.
The two newest runs of the tree are the pair that compare_results.py takes without
--run and --vs. An explicit --dir wins over the source of the config, and a source
together with --dir is an error. The agent parses no Allure file.

The output is Markdown, and the agent shows it as written. Exit codes: 0 for a list,
1 for an error, described by one JSON object on stderr, and 2 for a wrong command
line. Python 3.9+, standard library only.
"""

import argparse
import concurrent.futures
import functools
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
    parser.add_argument("--page", type=int, default=None, help="the page of the list, 1-based; default: 1")
    parser.add_argument(
        "--page-size",
        type=int,
        default=None,
        help="the runs of one page; 0 shows every run; default: PAGE_SIZE of the config, else 25",
    )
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
    directory = s3_source.materialize_counts(source, run_id)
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


def page_of(args, config, runs):
    """Return (the page size, the 1-based page, the page count, the runs of the page).

    The page is None when the user asked for a page past the end, and then the runs are
    empty. A page size of 0, or one that holds the whole tree, returns every run.
    """
    total = len(runs)
    size = args.page_size
    if size is None:
        configured = config.get(common.PAGE_SIZE)
        size = configured if isinstance(configured, int) and configured > 0 else common.DEFAULT_PAGE_SIZE
    if size < 0:
        common.fail("bad_argument", f"--page-size must be 0 or more, not {size}.")
    if args.page is not None and args.page < 1:
        common.fail("bad_argument", f"--page must be 1 or more, not {args.page}.")
    if size == 0 or size >= total:
        return size, 1, 1, list(runs)
    pages = (total + size - 1) // size
    page = args.page or 1
    if page > pages:
        return size, None, pages, []
    start = (page - 1) * size
    stop = start + size
    return size, page, pages, runs[start:stop]


def footer_lines(total, size, page, pages):
    """Return the lines after the table: the total of the tree, the page, and the default pair."""
    lines = ["", f"{total} run(s) in the tree, newest first."]
    if pages > 1:
        tail = f" The next page: page={page + 1}." if page < pages else " This is the last page."
        lines.append(f"Page {page} of {pages} ({size} runs on a page).{tail}")
    lines.append("The two newest ones are the pair that a comparison takes by default.")
    return lines


def counts_of_runs(source, base, run_ids):
    """Return the counts of the runs of one page, in parallel when they come from S3."""
    if source is None or len(run_ids) < 2:
        return [counts_of_run(source, base, run) for run in run_ids]
    s3_source.progress(f"fetching the counts of {len(run_ids)} runs from S3...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=s3_source.WORKERS) as pool:
        counts = list(pool.map(functools.partial(counts_of_run, source, base), run_ids))
    return counts


def main():
    """List the runs of the results tree as a table, one page at a time, newest first."""
    args = parse_arguments()
    common.use_utf8_output()
    config, path = common.load_config()
    source, runs, where, base = s3_source.resolved_runs(
        {name: getattr(args, name) for name in s3_source.OPTIONS}, config, args.dir
    )
    if args.date:
        runs = [run for run in runs if args.date in run]
    runs = list(reversed(runs))  # the newest first
    lines = [f"Runs of `{where}` (config: `{path}`):" if path else f"Runs of `{where}`:", ""]
    if not runs:
        lines.append(f"No run matches `{args.date}`." if args.date else "The results tree holds no runs yet.")
        print("\n".join(lines))
        return 0
    size, page, pages, shown = page_of(args, config, runs)
    if page is None:
        lines.append(f"Page {args.page} is beyond the end: the tree holds {pages} pages of {size} runs.")
        print("\n".join(lines))
        return 0
    counts = counts_of_runs(source, base, shown)
    lines += [
        "| Run | Testcases | Passed | Failed | Broken | Skipped | Pass rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for run, count in zip(shown, counts):
        lines.append(
            f"| `{run}` | {count['total']} | {count['passed']} | {count['failed']} | {count['broken']} "
            f"| {count['skipped']} | {count['pass_rate']} |"
        )
    lines += footer_lines(len(runs), size, page, pages)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
