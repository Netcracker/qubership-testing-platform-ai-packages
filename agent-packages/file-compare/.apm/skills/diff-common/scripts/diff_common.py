"""Shared code of the file-compare skills: the config, the errors, and the value helpers.

The config is `.file-compare/config.json`, found from the working directory up. It holds
OUTPUT_DIR (the folder that receives the folders of a comparison), ARRAY_MODE (how a JSON
array compares when no rule names it), ARRAYS (the rules that set the mode and the key of
named arrays), XML_UNIQUEATTRS (the attributes that key the elements of an XML file),
CSV_KEY (the column that keys the rows of a CSV file), and WHITESPACE (the whitespace of a
text file that does not count as a difference).

A script prints its result on stdout in Markdown. An error of a comparison script is one
JSON object on stderr, `{"ok": false, "error": "<code>", "message": "<text>"}`, with exit
status 2; a script shows its config with exit status 0 and fails with status 1.

Python 3.9+, standard library only.
"""

import json
import re
import sys
from pathlib import Path
from typing import NoReturn

CONFIG_DIR = ".file-compare"
CONFIG_FILE = "config.json"

OUTPUT_DIR = "OUTPUT_DIR"
ARRAY_MODE = "ARRAY_MODE"
ARRAY_KEY = "ARRAY_KEY"
ARRAYS = "ARRAYS"
XML_UNIQUEATTRS = "XML_UNIQUEATTRS"
CSV_KEY = "CSV_KEY"
WHITESPACE = "WHITESPACE"

MODES = ("ordered", "unordered", "keyed")
DEFAULT_ARRAY_MODE = "ordered"
WHITESPACE_MODES = ("none", "leading", "all")
DEFAULT_WHITESPACE = "none"

TEMPLATE = {
    OUTPUT_DIR: "",
    ARRAY_MODE: DEFAULT_ARRAY_MODE,
    ARRAY_KEY: "",
    ARRAYS: [],
    XML_UNIQUEATTRS: [],
    CSV_KEY: "",
    WHITESPACE: DEFAULT_WHITESPACE,
}

# The extension of a file names its format. An unknown extension is an error.
EXTENSIONS = {
    "json": "json",
    "xml": "xml",
    "csv": "csv",
    "txt": "text",
    "text": "text",
    "log": "text",
    "md": "text",
    "list": "text",
}

BARE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def use_utf8_output():
    """Make stdout and stderr UTF-8, so a Windows console prints all characters."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:  # a stream without reconfigure, for example StringIO
            pass


def fail(error, message, status=2, **extra) -> NoReturn:
    """Print one JSON error object on stderr and exit with the given status."""
    print(json.dumps({"ok": False, "error": error, "message": message, **extra}), file=sys.stderr)
    sys.exit(status)


def find_config(start=None):
    """Return the path of the config, found from the working directory up, or None."""
    current = Path(start or Path.cwd()).resolve()
    while True:
        candidate = current / CONFIG_DIR / CONFIG_FILE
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
                f"No {CONFIG_DIR}/{CONFIG_FILE} in the working directory or above. Run /diff-config to create it.",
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


def output_dir(config, override):
    """Return the folder that receives the folders of a comparison, or fail."""
    value = (override or config.get(OUTPUT_DIR) or "").strip()
    if not value:
        fail(
            "output_dir_missing",
            f"No output folder. Ask the user for the folder, and set {OUTPUT_DIR} in the config with /diff-config.",
        )
    path = Path(value)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        fail("output_dir_unwritable", f"Cannot create the output folder {value}: {exc}")
    return path


def file_format(path):
    """Return the format of a file from its extension, or None for an unknown one."""
    return EXTENSIONS.get(path.suffix.lstrip(".").lower())


def read_text_file(path):
    """Return the text of a file, or fail when it cannot be read. The BOM of the file
    does not count."""
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        fail("file_unreadable", f"Cannot read {path}: {exc}")


def difference(op, path, old, new):
    """Return one entry of the list of differences."""
    return {"op": op, "path": path, "old": old, "new": new}


def canonical(value):
    """Return the text that stands for a value in matching: the key order of an object
    does not matter, because it is sorted."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def uniqueattr_key(uniqueattrs, tag, attributes):
    """Return the value of the first unique attribute of a tag that the element holds.

    The unique attributes are pairs (tag or None, attribute). None matches every tag.
    """
    for attr_tag, attr in uniqueattrs:
        if attr_tag in (None, tag) and attr in attributes:
            return attr, attributes[attr]
    return None


def show_value(value, limit=80):
    """Return a value as a short text for a table cell of the report."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = text.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def shown(value):
    """Return a value as the cell of a config table, and mark an empty one."""
    if value in ("", None):
        return "not set"
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    fence = "``" if "`" in text else "`"
    return f"{fence}{text.replace('|', chr(92) + '|')}{fence}"
