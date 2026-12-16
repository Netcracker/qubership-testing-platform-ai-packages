"""Show the config of the package, .file-compare/config.json, and change it.

  manage_config.py                        show the config
  manage_config.py --set KEY=value [...]  change values, then show the config

The config is found from the working directory up. When there is none, the script
creates .file-compare/config.json in the working directory, also before --set.

The keys are OUTPUT_DIR (the folder that receives the folders of a comparison),
ARRAY_MODE (the default mode of a JSON array), ARRAY_KEY (the default key of a keyed
array), ARRAYS (the rules that set the mode and the key of named arrays, as JSON),
XML_UNIQUEATTRS (the attributes that key the XML elements, as JSON), CSV_KEY (the key
column of a CSV file), and WHITESPACE (the whitespace of a text file that does not count
as a difference).

All values are checked before anything is written, so a wrong one changes nothing. An
empty value returns a key to its default or removes it.

The output is Markdown, and the agent shows it as written. Exit codes: 0 for the shown
config; 2 for an error, described by one JSON object on stderr, or for a wrong command
line. Error codes: bad_argument, unknown_key, invalid_value (with "problems"),
config_unreadable, config_unwritable. Python 3.9+, standard library only.
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the skill folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "diff-common" / "scripts"))
common = importlib.import_module("diff_common")
json_diff = importlib.import_module("json_diff")

KEYS = (
    common.OUTPUT_DIR,
    common.ARRAY_MODE,
    common.ARRAY_KEY,
    common.ARRAYS,
    common.XML_UNIQUEATTRS,
    common.CSV_KEY,
    common.WHITESPACE,
)
MEANING = {
    common.OUTPUT_DIR: "the folder that receives the folders of a comparison",
    common.ARRAY_MODE: f"the mode of a JSON array without a rule: {', '.join(common.MODES)}",
    common.ARRAY_KEY: "the key of a keyed JSON array without a rule: a property name, or names joined with +",
    common.ARRAYS: 'the rules of the arrays, as JSON: a list of {"path", "mode", "key"} objects',
    common.XML_UNIQUEATTRS: 'the attributes that key the XML elements, as JSON: "attr" or {"tag", "attr"}',
    common.CSV_KEY: "the column that keys the rows of a CSV file: a header name, or a 1-based number",
    common.WHITESPACE: f"the whitespace of a text file that does not count: {', '.join(common.WHITESPACE_MODES)}",
}


def parse_arguments(argv=None):
    """Return the parsed command line; exit with 2 on a wrong one."""
    parser = argparse.ArgumentParser(description="Show or change the config of file-compare.")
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
    if key in (common.OUTPUT_DIR, common.ARRAY_KEY, common.CSV_KEY):
        return value, ""
    if not value:
        return common.TEMPLATE[key], ""
    validator = VALIDATORS.get(key)
    return validator(value) if validator else (value, "")


def check_mode(value):
    """Check ARRAY_MODE and return (the value, "") or (None, the problem)."""
    if value not in common.MODES:
        return None, f"'{common.ARRAY_MODE}' must be one of {', '.join(common.MODES)}, not '{value}'"
    return value, ""


def check_whitespace(value):
    """Check WHITESPACE and return (the value, "") or (None, the problem)."""
    if value not in common.WHITESPACE_MODES:
        return None, f"'{common.WHITESPACE}' must be one of {', '.join(common.WHITESPACE_MODES)}, not '{value}'"
    return value, ""


def parse_json_list(key, value):
    """Parse the JSON of a value into a list, or return (None, the problem)."""
    try:
        parsed = json.loads(value)
    except ValueError as exc:
        return None, f"'{key}' must hold JSON: {exc}"
    if not isinstance(parsed, list):
        return None, f"'{key}' must hold a JSON list."
    return parsed, ""


def check_arrays(value):
    """Check ARRAYS and return (the rules, "") or (None, the problem)."""
    rules, problem = parse_json_list(common.ARRAYS, value)
    if problem:
        return None, problem
    problem = rules_problem(rules)
    return (None, problem) if problem else (rules, "")


def rules_problem(rules):
    """Return the first problem of the rules of ARRAYS, or "" when they are right."""
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("path"), str) or rule.get("mode") not in common.MODES:
            return f"'{common.ARRAYS}' holds a rule without a 'path' text or a 'mode' one of {', '.join(common.MODES)}."
        if json_diff.parse_rule_path(rule["path"]) is None:
            return f"'{common.ARRAYS}' holds the wrong rule path '{rule['path']}'."
        rule_key = rule.get("key")
        if rule_key is not None and not key_ok(rule_key):
            return f"'{common.ARRAYS}' holds a rule whose 'key' is not a name or a list of names."
    return ""


def key_ok(rule_key):
    """Return whether the key of a rule is a property name or a list of names."""
    return isinstance(rule_key, str) or (isinstance(rule_key, list) and all(isinstance(part, str) for part in rule_key))


def check_uniqueattrs(value):
    """Check XML_UNIQUEATTRS and return (the entries, "") or (None, the problem)."""
    entries, problem = parse_json_list(common.XML_UNIQUEATTRS, value)
    if problem:
        return None, problem
    problem = uniqueattrs_problem(entries)
    return (None, problem) if problem else (entries, "")


def uniqueattrs_problem(entries):
    """Return the first problem of the entries of XML_UNIQUEATTRS, or "" when they are right."""
    for item in entries:
        if isinstance(item, dict):
            if not isinstance(item.get("tag"), str) or not isinstance(item.get("attr"), str):
                return f"'{common.XML_UNIQUEATTRS}' holds an entry without a 'tag' text and an 'attr' text."
        elif not isinstance(item, str):
            return f"'{common.XML_UNIQUEATTRS}' holds an entry that is neither a text nor an object."
    return ""


VALIDATORS = {
    common.ARRAY_MODE: check_mode,
    common.WHITESPACE: check_whitespace,
    common.ARRAYS: check_arrays,
    common.XML_UNIQUEATTRS: check_uniqueattrs,
}


def locate(data, key):
    """Return the object of the config that holds KEY, or fail when the key is unknown."""
    if key not in KEYS:
        return common.fail("unknown_key", f"'{key}' is not a key of the config. Known: {', '.join(KEYS)}.")
    return data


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
        if value == "" and key in (common.OUTPUT_DIR, common.ARRAY_KEY, common.CSV_KEY):
            target.pop(key, None)
            stored = None
        else:
            target[key] = stored
        if before == stored:
            lines.append(f"- `{key}` is already {common.shown(stored)}.")
        else:
            lines.append(f"- `{key}`: {common.shown(before)} → {common.shown(stored)}.")
    if problems:
        common.fail("invalid_value", "; ".join(problems) + ". Nothing was changed.", problems=problems)
    if data != common.load_config_file(path)[0]:
        common.save_config_file(path, data, text)
    return lines


def describe(config):
    """Return the lines that show the settings of the config."""
    lines = ["| Setting | Value |", "| --- | --- |"]
    for key in KEYS:
        lines.append(f"| `{key}` | {common.shown(config.get(key, common.TEMPLATE[key]))} |")
    lines += ["", "What each setting holds:", ""]
    lines += [f"- `{key}`: {MEANING[key]}." for key in KEYS]
    empty_note = (
        "An empty value returns a mode or a list to its default, and removes a folder or a key. "
        "The folders are given as absolute or relative paths, and nothing checks them here."
    )
    output_note = (
        "When `OUTPUT_DIR` is not set, a comparison asks for the folder: the agent asks the "
        "user, and sets it with this command."
    )
    lines += ["", empty_note, "", output_note]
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
