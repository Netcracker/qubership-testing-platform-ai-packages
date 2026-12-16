"""Compare two files of a supported format and report the differences.

  compare_files.py --a PATH --b PATH [--output DIR] [--mode MODE] [--key NAME]
      [--array PATTERN=MODE[:KEY] ...] [--uniqueattrs SPEC] [--csv-key COL]
      [--whitespace none|leading|all]

The formats come from the extensions: .json, .xml, .csv, and the text of .txt and its
kin. Each difference holds the coordinate of the format: a JSONPath for JSON, an XPath
for XML, a row and a column for CSV, and a line with its columns for text. The modes of
the JSON arrays and the keys come from the rules: the command line first, then the config
ARRAYS, then ARRAY_MODE, then `ordered`.

The folder of a comparison goes into OUTPUT_DIR of the config, or --output, and holds
report.md, diff.json, and report.html. The report prints on stdout in Markdown.

Exit codes: 0 when the files hold the same data, 1 when they differ, 2 for an error,
described by one JSON object on stderr. Python 3.9+, standard library only.
"""

import argparse
import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
COMMON = Path(__file__).resolve().parents[2] / "diff-common" / "scripts"
sys.path.insert(0, str(COMMON))
common = importlib.import_module("diff_common")
json_diff = importlib.import_module("json_diff")
xml_diff = importlib.import_module("xml_diff")
text_diff = importlib.import_module("text_diff")
csv_diff = importlib.import_module("csv_diff")
report = importlib.import_module("report")


def parse_arguments(argv=None):
    """Return the parsed command line."""
    parser = argparse.ArgumentParser(description="Compare two files and report the differences.")
    parser.add_argument("--a", required=True, help="the earlier file")
    parser.add_argument("--b", required=True, help="the later file")
    parser.add_argument("--output", help="the folder that receives report.md, diff.json, and report.html")
    parser.add_argument("--mode", choices=common.MODES, help="the mode of every JSON array without a rule")
    parser.add_argument("--key", help="the key of every keyed JSON array without a rule")
    parser.add_argument(
        "--array",
        dest="arrays",
        action="append",
        default=[],
        metavar="PATTERN=MODE[:KEY]",
        help="the mode of the named arrays; repeat for more",
    )
    parser.add_argument(
        "--uniqueattrs",
        metavar="SPEC",
        help="the attributes that key the XML elements, comma-separated: attr or tag@attr",
    )
    parser.add_argument(
        "--csv-key",
        dest="csv_key",
        metavar="COL",
        help="the column that keys the rows of a CSV file: a header name or a 1-based number",
    )
    parser.add_argument(
        "--whitespace",
        choices=common.WHITESPACE_MODES,
        help="the whitespace of a text file that does not count as a difference",
    )
    return parser.parse_args(argv)


def option_of(config, key, override):
    """Return the value of an option: the command line first, then the config."""
    if override is not None:
        return override
    return config.get(key)


def uniqueattrs_of(config, override):
    """Return the unique attributes of the XML comparison as (tag or None, attr) pairs."""
    spec = override if override is not None else config.get(common.XML_UNIQUEATTRS) or []
    if isinstance(spec, str):
        spec = [part.strip() for part in spec.split(",") if part.strip()]
    pairs = []
    for item in spec:
        if isinstance(item, dict):
            pairs.append((item.get("tag"), item.get("attr")))
        elif "@" in str(item):
            tag, _, attr = str(item).partition("@")
            pairs.append((tag or None, attr))
        else:
            pairs.append((None, str(item)))
    return pairs


def rules_of(config, args):
    """Return the rules of the arrays: the command line first, then the config ARRAYS."""
    specs = [(spec, "the command line") for spec in args.arrays]
    config_rules = config.get(common.ARRAYS) or []
    if not isinstance(config_rules, list) or not all(isinstance(rule, dict) for rule in config_rules):
        common.fail("invalid_value", f"The {common.ARRAYS} of the config holds no list of rule objects.")
    specs += [(rule, f"the config {common.ARRAYS}") for rule in config_rules]
    return json_diff.build_rules(specs)


def default_mode_of(config, args):
    """Return the default mode of the arrays: the command line, then ARRAY_MODE."""
    mode = option_of(config, common.ARRAY_MODE, args.mode)
    if mode is None:
        return common.DEFAULT_ARRAY_MODE
    if mode not in common.MODES:
        common.fail(
            "invalid_value",
            f"The {common.ARRAY_MODE} of the config is {mode!r}, not one of {', '.join(common.MODES)}.",
        )
    return mode


def build_settings(config, args):
    """Return the settings of the JSON comparison: the rules and the defaults."""
    rules = rules_of(config, args)
    default_mode = default_mode_of(config, args)
    default_key = option_of(config, common.ARRAY_KEY, args.key) or None
    return json_diff.Settings(rules, default_mode, default_key)


def check_file(name):
    """Return (the path, the format) of one file, or fail when it does not compare."""
    if not Path(name).is_file():
        common.fail("file_missing", f"The file does not exist: {name}")
    path = Path(name)
    format_ = common.file_format(path)
    if format_ is None:
        common.fail(
            "format_unsupported",
            f"Unknown extension of {path}. Supported: "
            + ", ".join("." + ext for ext in ("json", "xml", "csv", "txt", "text", "log", "md", "list"))
            + ".",
        )
    return path, format_


def check_files(args):
    """Return (the pair of A, the pair of B), each (the path, the format), or fail."""
    pair_a, pair_b = check_file(args.a), check_file(args.b)
    if pair_a[1] != pair_b[1]:
        common.fail("format_mismatch", f"The files have different formats: {pair_a[1]} and {pair_b[1]}.")
    return pair_a, pair_b


def compare(format_, config, args, settings):
    """Run the diff of the format and return the list of differences."""
    if format_ == "json":
        return json_diff.compare_values(parse_json(args.a), parse_json(args.b), [], settings)
    if format_ == "xml":
        return compare_xml(config, args)
    if format_ == "csv":
        return compare_csv(config, args)
    return compare_text(config, args)


def compare_xml(config, args):
    """Compare the two XML files with the unique attributes of the config."""
    uniqueattrs = uniqueattrs_of(config, args.uniqueattrs)
    differ = xml_diff.Differ(uniqueattrs)
    root_a = xml_diff.parse_file(Path(args.a), uniqueattrs)
    root_b = xml_diff.parse_file(Path(args.b), uniqueattrs)
    return differ.compare_documents(root_a, root_b)


def compare_csv(config, args):
    """Compare the two CSV files with the key column of the config or the command line."""
    key = option_of(config, common.CSV_KEY, args.csv_key) or ""
    header_a, rows_a = csv_diff.parse_file(Path(args.a))
    header_b, rows_b = csv_diff.parse_file(Path(args.b))
    return csv_diff.compare_csv(header_a, rows_a, header_b, rows_b, str(key))


def compare_text(config, args):
    """Compare the two text files with the whitespace mode of the config or the options."""
    mode = option_of(config, common.WHITESPACE, args.whitespace) or common.DEFAULT_WHITESPACE
    return text_diff.compare_lines(
        common.read_text_file(Path(args.a)).splitlines(), common.read_text_file(Path(args.b)).splitlines(), str(mode)
    )


def parse_json(path):
    """Parse one JSON file, or fail with parse_error."""
    text = common.read_text_file(Path(path))
    value = None
    try:
        value = json.loads(text)
    except ValueError as exc:
        common.fail("parse_error", f"Cannot parse {path} as JSON: {exc}")
    return value


def options_text(settings, uniqueattrs, mode):
    """Return one line that holds the options the comparison applied."""
    parts = [f"default array mode: {settings.default_mode}"]
    if settings.rules:
        parts.append(f"{len(settings.rules)} array rule(s)")
    if uniqueattrs:
        parts.append("uniqueattrs: " + ", ".join(f"{tag or '*'}@{attr}" for tag, attr in uniqueattrs))
    if mode != common.DEFAULT_WHITESPACE:
        parts.append(f"whitespace: {mode}")
    return "; ".join(parts)


def slug_name(name):
    """Return a file name as a folder name part: the characters a folder holds."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-") or "file"


def comparison_folder(base, name_a, name_b):
    """Return a fresh folder of the comparison, named after the two files and the local
    time."""
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d-%H-%M-%S")
    name = f"Compare_{stamp}_{slug_name(name_a)}_vs_{slug_name(name_b)}"
    counter, candidate = 2, base / name
    while candidate.exists():
        candidate = base / f"{name}-{counter}"
        counter += 1
    candidate.mkdir()
    return candidate


def write_file(path, text):
    """Write one file of the comparison folder, or fail."""
    try:
        path.write_text(text, encoding="utf-8")
    except OSError as exc:
        common.fail("output_dir_unwritable", f"Cannot write {path}: {exc}")


def payload_of(meta, differences, settings):
    """Return the object that diff.json holds."""
    return {
        "a": meta["a"],
        "b": meta["b"],
        "format": meta["format"],
        "options": {
            "default_array_mode": settings.default_mode,
            "default_array_key": settings.default_key or "",
            "array_rules": [
                {"path": rule.get("path", ""), "mode": rule["mode"], "key": rule["key"]} for rule in settings.rules
            ],
            "uniqueattrs": [f"{tag or '*'}@{attr}" for tag, attr in meta["uniqueattrs"]],
            "csv_key": meta["csv_key"],
            "whitespace": meta["whitespace"],
        },
        "identical": not differences,
        "differences": differences,
    }


def write_outputs(folder, meta, differences, settings):
    """Write the report, the diff, and the HTML page of the comparison."""
    write_file(folder / "report.md", report.markdown(meta, differences))
    write_file(folder / "report.html", report.html_report(meta, differences))
    payload = payload_of(meta, differences, settings)
    write_file(folder / "diff.json", json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def main():
    """Compare the two files, write the folder, and print the report."""
    args = parse_arguments()
    common.use_utf8_output()
    config, _ = common.load_config()
    (path_a, format_a), (path_b, _) = check_files(args)
    settings = build_settings(config, args)
    uniqueattrs = uniqueattrs_of(config, args.uniqueattrs)
    mode = option_of(config, common.WHITESPACE, args.whitespace) or common.DEFAULT_WHITESPACE
    csv_key = option_of(config, common.CSV_KEY, args.csv_key) or ""
    differences = compare(format_a, config, args, settings)
    meta = {
        "format": format_a,
        "a": str(path_a),
        "b": str(path_b),
        "name_a": path_a.name,
        "name_b": path_b.name,
        "uniqueattrs": uniqueattrs,
        "whitespace": mode,
        "csv_key": csv_key,
        "options_text": options_text(settings, uniqueattrs, mode),
    }
    folder = comparison_folder(common.output_dir(config, args.output), path_a.name, path_b.name)
    write_outputs(folder, meta, differences, settings)
    print(report.markdown(meta, differences), end="")
    return 0 if not differences else 1


if __name__ == "__main__":
    sys.exit(main())
