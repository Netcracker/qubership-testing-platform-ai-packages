"""Compare the Allure results of two runs and report the differences.

  compare_results.py                             compare the two newest runs
  compare_results.py --run ID                    compare a run with the one before it
  compare_results.py --run ID --vs ID            compare two named runs

The runs come from the results tree, RESULTS_DIR of the config or --dir, or from an S3
source: --source URL, or the parts --bucket, --prefix, --endpoint, --region, or the S3_
keys of the config. An explicit --dir wins over the source of the config, and a source
together with --dir is an error. On S3, a run with a published snapshot.json takes its
snapshot from there, and the raw files are never downloaded; a run without one takes
the raw files of that run alone, and the raw files are deleted once the snapshot is
built. A run id is `YYYY-MM-DD/HH-MM-SS`; a part of the id finds the run when it is
unique. When only --run is given, the other run is the one right before it. Of two
given runs, the earlier one becomes run A and the later one run B.

The snapshots and the reports go into `<OUTPUT_DIR>/Compare_<A>-vs-<B>/`, where each
run id is written without the slash: `Compare_2026-12-14-01-30-28-vs-2026-12-15-01-27-18`.
The folder holds `snapshot_<A>.json`, `snapshot_<B>.json`, `diff.json`, and `report.md`.
OUTPUT_DIR comes from the config or --output; when neither is set, the script asks for
the folder by failing, and the agent asks the user for it and sets it with /allure-config.

The comparison first measures the similarity of the two testcase sets with the Jaccard
index. Below THRESHOLD of the config, --threshold, or 0.7, the runs are unrelated: the
report says so, the folder is written, and the exit code is 2. Otherwise the report
lists the added and the removed testcases, the testcases that changed their status with
their first failed step and its message, the deltas of the counts, and the step-level
differences of the common testcases, which are informational only.

The output is Markdown, and the agent shows it as written. Exit codes: 0 for a
comparison, 2 for unrelated runs, 1 for an error, described by one JSON object on
stderr, and 2 for a wrong command line. Python 3.9+, standard library only.
"""

import argparse
import importlib
import json
import sys
from difflib import SequenceMatcher, unified_diff
from pathlib import Path

# The bootstrap of the script, with the imports of the shared code, is the same in
# every script of the package.
# pylint: disable=duplicate-code
sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "allure-common" / "scripts"))
common = importlib.import_module("allure_common")
run_snapshot = importlib.import_module("run_snapshot")
s3_source = importlib.import_module("s3_source")

MAX_EXAMPLES = 10
MAX_STEP_DIFF_LINES = 12
SCHEMA = "run-comparison/v1"


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="Compare the results of two runs of Allure.")
    parser.add_argument("--run", default="", help="a run id, YYYY-MM-DD/HH-MM-SS, or a unique part of one")
    parser.add_argument("--vs", default="", help="the other run; default: the run before --run")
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
    parser.add_argument("--output", default="", help="the output folder; default: OUTPUT_DIR of the config")
    parser.add_argument("--threshold", type=float, default=None, help="the Jaccard threshold; default: THRESHOLD")
    return parser.parse_args(argv)


def pick_runs(runs, args, place):
    """Return (the id of run A, the id of run B), A the earlier one, or fail."""
    if not runs:
        common.fail("run_not_found", f"The results tree holds no runs: {place}.")
    if args.vs and not args.run:
        common.fail("bad_argument", "--vs needs --run.")
    if args.run and args.vs:
        first = common.resolve_run(runs, args.run)
        second = common.resolve_run(runs, args.vs)
        if first == second:
            common.fail("same_run", f"Both runs are {first}. Give two different runs.")
        return tuple(sorted([first, second]))
    if args.run:
        current = common.resolve_run(runs, args.run)
        index = runs.index(current)
        if index == 0:
            common.fail("no_previous_run", f"{current} is the oldest run; there is none before it.")
        return runs[index - 1], current
    return runs[-2], runs[-1]


def flatten_steps(entry):
    """Return the normalized names of all steps of a testcase, in their order."""
    names = []

    def walk(children):
        for step in children:
            names.append(step.get("n") or "<unnamed>")
            walk(step.get("c") or [])

    walk(entry.get("steps") or [])
    return names


def jaccard(set_a, set_b):
    """Return the similarity of two testcase sets: the shared part of their union."""
    if not set_a and not set_b:
        return 1.0
    union = set_a | set_b
    return len(set_a & set_b) / len(union) if union else 1.0


def first_failed(entry):
    """Return the path of the first failed step as one line, or None."""
    path = entry.get("first_failed_step")
    return " > ".join(path) if path else None


def build_comparison(snapshot_a, snapshot_b, threshold, notes=()):
    """Return the comparison of two snapshots, and the lines of the report."""
    names_a = set(snapshot_a["testcases"])
    names_b = set(snapshot_b["testcases"])
    similarity = round(jaccard(names_a, names_b), 4)
    comparison = {
        "schema": SCHEMA,
        "run_a": snapshot_a["run_id"],
        "run_b": snapshot_b["run_id"],
        "threshold": threshold,
        "set_similarity": similarity,
        "unrelated": similarity < threshold,
    }

    if comparison["unrelated"]:
        comparison["verdict"] = (
            f"UNRELATED: the similarity {similarity:.3f} is below the threshold {threshold:.3f}. "
            "The testcase sets differ too much, and the comparison is not meaningful."
        )
        return comparison, render(comparison, snapshot_a, snapshot_b, notes)

    comparison["verdict"] = "COMPARABLE"
    comparison["added"] = sorted(names_b - names_a)
    comparison["removed"] = sorted(names_a - names_b)
    comparison["status_changes"] = collect_status_changes(snapshot_a, snapshot_b)
    comparison["aggregate_a"] = snapshot_a["aggregate"]
    comparison["aggregate_b"] = snapshot_b["aggregate"]
    comparison["aggregate_delta"] = count_deltas(snapshot_a["aggregate"], snapshot_b["aggregate"])
    comparison["step_diffs"] = collect_step_differences(snapshot_a, snapshot_b)
    return comparison, render(comparison, snapshot_a, snapshot_b, notes)


def collect_status_changes(snapshot_a, snapshot_b):
    """Return the common testcases whose status differs, sorted by name."""
    changes = []
    common_names = set(snapshot_a["testcases"]) & set(snapshot_b["testcases"])
    for name in sorted(common_names):
        status_a = snapshot_a["testcases"][name]["status"]
        status_b = snapshot_b["testcases"][name]["status"]
        if status_a != status_b:
            changes.append({"testcase": name, "status_a": status_a, "status_b": status_b})
    return changes


def count_deltas(aggregate_a, aggregate_b):
    """Return the differences of the two aggregates, per count and for the pass rate."""
    counts = ("total", "passed", "failed", "broken", "skipped")
    delta = {key: (aggregate_b.get(key) or 0) - (aggregate_a.get(key) or 0) for key in counts}
    delta["pass_rate_delta"] = round((aggregate_b.get("pass_rate") or 0) - (aggregate_a.get("pass_rate") or 0), 2)
    return delta


def collect_step_differences(snapshot_a, snapshot_b):
    """Return the normalized step differences of the common testcases, most different first."""
    step_diffs = []
    common_names = set(snapshot_a["testcases"]) & set(snapshot_b["testcases"])
    for name in sorted(common_names):
        sequence_a = flatten_steps(snapshot_a["testcases"][name])
        sequence_b = flatten_steps(snapshot_b["testcases"][name])
        if sequence_a == sequence_b:
            continue
        matcher = SequenceMatcher(None, sequence_a, sequence_b, autojunk=False)
        step_diffs.append(
            {
                "testcase": name,
                "steps_a": len(sequence_a),
                "steps_b": len(sequence_b),
                "similarity": round(matcher.ratio(), 4),
                "changed_fragments": sum(1 for tag, *_ in matcher.get_opcodes() if tag != "equal"),
            }
        )
    step_diffs.sort(key=lambda diff: diff["similarity"])
    return step_diffs


def percent(value):
    """Return a share as text, for example `100%` or `96.88%`."""
    return f"{value:g}%"


def render(comparison, snapshot_a, snapshot_b, notes=()):
    """Return the lines of the Markdown report of a comparison."""
    similarity_line = (
        f"- Similarity of the testcase sets (Jaccard): {comparison['set_similarity']:.3f} "
        f"(threshold {comparison['threshold']:.3f})"
    )
    lines = [
        "# Comparison of two runs",
        "",
        f"- Run A (earlier): **{comparison['run_a']}**",
        f"- Run B (later): **{comparison['run_b']}**",
        *[f"- Note: {note}" for note in notes],
        similarity_line,
        "",
        "## Verdict",
        "",
    ]
    if comparison["unrelated"]:
        lines.append(comparison["verdict"])
        return lines
    lines.append(render_verdict(comparison, snapshot_a, snapshot_b))
    lines += render_counts(comparison)
    lines += render_testcase_set(comparison)
    lines += render_status_changes(comparison, snapshot_a, snapshot_b)
    lines += render_step_differences(comparison, snapshot_a, snapshot_b)
    return lines


def render_verdict(comparison, snapshot_a, snapshot_b):
    """Return the verdict sentence of a comparable pair."""
    common_names = set(snapshot_a["testcases"]) & set(snapshot_b["testcases"])
    return (
        f"COMPARABLE. {len(common_names)} testcases in common; {len(comparison['added'])} added, "
        f"{len(comparison['removed'])} removed, {len(comparison['status_changes'])} changed status."
    )


def render_counts(comparison):
    """Return the lines of the table of the counts."""
    aggregate_a = comparison["aggregate_a"]
    aggregate_b = comparison["aggregate_b"]
    delta = comparison["aggregate_delta"]
    labels = (
        ("total", "Total"),
        ("passed", "Passed"),
        ("failed", "Failed"),
        ("broken", "Broken"),
        ("skipped", "Skipped"),
    )
    lines = ["", "## Counts", "", "| Count | A | B | Delta |", "| --- | ---: | ---: | ---: |"]
    for key, label in labels:
        lines.append(f"| {label} | {aggregate_a.get(key) or 0} | {aggregate_b.get(key) or 0} | {delta[key]:+d} |")
    rate_a = percent(aggregate_a.get("pass_rate") or 0)
    rate_b = percent(aggregate_b.get("pass_rate") or 0)
    lines.append(f"| Pass rate | {rate_a} | {rate_b} | {delta['pass_rate_delta']:+.2f} pp |")
    return lines


def render_testcase_set(comparison):
    """Return the lines of the testcase set section."""
    lines = ["", "## Testcase set", ""]
    if comparison["added"]:
        lines += [f"Added in B ({len(comparison['added'])}):", *[f"- `{name}`" for name in comparison["added"]], ""]
    if comparison["removed"]:
        lines += [
            f"Removed in B ({len(comparison['removed'])}):",
            *[f"- `{name}`" for name in comparison["removed"]],
            "",
        ]
    if not comparison["added"] and not comparison["removed"]:
        lines += ["The testcase sets are identical: nothing was added or removed.", ""]
    return lines


def render_status_changes(comparison, snapshot_a, snapshot_b):
    """Return the lines of the status changes section."""
    changes = comparison["status_changes"]
    lines = [f"## Status changes ({len(changes)})", ""]
    if not changes:
        lines.append("No testcase changed its status.")
        return lines
    lines += ["| Testcase | A | B | First failed step (A) | First failed step (B) |", "| --- | --- | --- | --- | --- |"]
    for change in changes:
        name = change["testcase"]
        failed_a = " / ".join((first_failed(snapshot_a["testcases"][name]) or "-").split(" > ")[:3])
        failed_b = " / ".join((first_failed(snapshot_b["testcases"][name]) or "-").split(" > ")[:3])
        lines.append(f"| `{name}` | {change['status_a']} | {change['status_b']} | {failed_a} | {failed_b} |")
    lines += ["", "<details><summary>Failure messages (A, then B)</summary>", ""]
    for change in changes:
        lines.append(f"**`{change['testcase']}`**")
        for snapshot, label in ((snapshot_a, "A"), (snapshot_b, "B")):
            message = snapshot["testcases"][change["testcase"]].get("first_failed_message")
            text = ("`" + message.replace("`", "'") + "`") if message else "no failed step"
            lines += ["", f"- {label}: {text}"]
        lines.append("")
    lines.append("</details>")
    return lines


def render_step_differences(comparison, snapshot_a, snapshot_b):
    """Return the lines of the informational step differences section."""
    step_diffs = comparison["step_diffs"]
    heading = f"## Step-level differences ({len(step_diffs)} testcases, informational)"
    lines = ["", heading, ""]
    if not step_diffs:
        lines.append("The common testcases run the same steps.")
        return lines
    note = "The step names are normalized: run-specific values are masked. These differences do not change the verdict."
    lines += [
        note,
        "",
        "| Testcase | Steps A | Steps B | Similarity | Changed fragments |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for diff in step_diffs[:MAX_EXAMPLES]:
        row = (
            f"| `{diff['testcase']}` | {diff['steps_a']} | {diff['steps_b']} | {diff['similarity']:.3f} "
            f"| {diff['changed_fragments']} |"
        )
        lines.append(row)
    if len(step_diffs) > MAX_EXAMPLES:
        lines += ["", f"... and {len(step_diffs) - MAX_EXAMPLES} more."]
    lines += ["", "The steps of the testcase with the lowest similarity:", ""]
    lines += render_step_diff_excerpt(comparison, snapshot_a, snapshot_b)
    lines.append("")
    return lines


def render_step_diff_excerpt(comparison, snapshot_a, snapshot_b):
    """Return the indented diff of the testcase whose steps differ the most."""
    worst = comparison["step_diffs"][0]["testcase"]
    shown = 0
    excerpt = []
    for line in unified_diff(
        flatten_steps(snapshot_a["testcases"][worst]),
        flatten_steps(snapshot_b["testcases"][worst]),
        lineterm="",
        n=0,
        fromfile="A",
        tofile="B",
    ):
        if line.startswith(("+++", "---")):
            continue
        excerpt.append(f"    {line}")
        if line.startswith(("-", "+")) and line[1:]:
            shown += 1
        if shown >= MAX_STEP_DIFF_LINES:
            excerpt.append("    ...")
            break
    return excerpt


def write_folder(output, comparison, snapshot_a, snapshot_b, lines):
    """Write the folder Compare_<A>-vs-<B> and return its path."""
    name = f"Compare_{common.run_slug(comparison['run_a'])}-vs-{common.run_slug(comparison['run_b'])}"
    folder = output / name
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"snapshot_{common.run_slug(comparison['run_a'])}.json").write_text(
            json.dumps(snapshot_a, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (folder / f"snapshot_{common.run_slug(comparison['run_b'])}.json").write_text(
            json.dumps(snapshot_b, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (folder / "diff.json").write_text(json.dumps(comparison, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        common.fail("output_dir_unwritable", f"Cannot write the comparison folder {folder}: {exc}")
    return folder


def threshold_of(args, config):
    """Return the Jaccard threshold: the option, then the config, then 0.7."""
    if args.threshold is not None:
        return args.threshold
    configured = config.get(common.THRESHOLD)
    if isinstance(configured, (int, float)) and 0 < configured < 1:
        return configured
    return common.DEFAULT_THRESHOLD


def snapshots_of(source, base, run_a, run_b):
    """Return (the two snapshots of the runs, the notes about the fallbacks of S3)."""
    if source is None:
        return run_snapshot.build_snapshot(base, run_a), run_snapshot.build_snapshot(base, run_b), []
    snapshot_a, note_a = run_snapshot.snapshot_of_s3_run(source, run_a)
    snapshot_b, note_b = run_snapshot.snapshot_of_s3_run(source, run_b)
    return snapshot_a, snapshot_b, [note for note in (note_a, note_b) if note]


def main():
    """Build the snapshots, compare them, write the folder, and print the report."""
    args = parse_arguments()
    common.use_utf8_output()
    config, _ = common.load_config()
    source, runs, place, base = s3_source.resolved_runs(
        {name: getattr(args, name) for name in s3_source.OPTIONS}, config, args.dir
    )
    run_a, run_b = pick_runs(runs, args, place)
    output = common.output_dir(config, args.output)
    snapshot_a, snapshot_b, notes = snapshots_of(source, base, run_a, run_b)
    comparison, lines = build_comparison(snapshot_a, snapshot_b, threshold_of(args, config), notes)
    folder = write_folder(output, comparison, snapshot_a, snapshot_b, lines)
    print("\n".join(lines))
    print()
    print(f"Folder: `{folder}`")
    return 2 if comparison["unrelated"] else 0


if __name__ == "__main__":
    sys.exit(main())
