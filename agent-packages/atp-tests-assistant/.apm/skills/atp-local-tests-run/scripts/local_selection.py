"""Pick the test files and the environment configuration of a local run.

Only names of files are read here, so a wrong request starts nothing and opens nothing.
Python 3.9+, standard library only.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "atp-common" / "scripts"))
common = importlib.import_module("atp_common")
id_links = importlib.import_module("id_links")

SUFFIXES = (".spec.ts", ".test.ts", ".ts")
CONFIG_NAMES = tuple(f"playwright.config.{kind}" for kind in ("ts", "js", "mjs", "cts", "mts", "cjs"))
CLI = Path("node_modules", "@playwright", "test", "cli.js")


def names_of(path):
    """Return the names that stand for a test file, all in lower case.

    They are the filename with and without its suffix, and the path in the tests folder
    with and without it.
    """
    low = path.lower()
    forms = {low}
    forms.update(low[: -len(suffix)] for suffix in SUFFIXES if low.endswith(suffix))
    return forms | {form.rsplit("/", 1)[-1] for form in forms}


def find_test(wanted, tests):
    """Return the one file of tests that WANTED names, or fail.

    WANTED is a filename or a path in the tests folder, with or without .spec.ts, .test.ts,
    or .ts, ignoring case. A part of a name selects nothing; the error lists the files
    that contain it.
    """
    low = wanted.replace("\\", "/").strip("/").lower()
    found = [path for path in tests if low in names_of(path)]
    if len(found) == 1:
        return found[0]
    if found:
        message = f"{len(found)} test files are called '{wanted}': {', '.join(found)}. Specify the path of one."
        return common.fail("test_ambiguous", message, matches=found)
    similar = [path for path in tests if low in path.lower()][:20]
    hint = f" Files that contain it: {', '.join(similar)}." if similar else ""
    return common.fail("test_not_found", f"No test file is called '{wanted}'.{hint}", similar=similar)


def find_tests(wanted, tests):
    """Return the files of tests that the names select, each file once, or fail."""
    runnable = [path for path in tests if not path.lower().endswith(".d.ts")]
    return list(dict.fromkeys(find_test(name, runnable) for name in wanted))


def find_environment(wanted, configurations):
    """Return the filename of the environment configuration that WANTED names, or fail.

    A filename equal to WANTED, with or without .json, wins, ignoring case, and else the
    only name that passes the name filter of the package. Without WANTED, the only file
    of the folder is taken.
    """
    names = {name: name[: -len(".json")] for name in configurations}
    known = ", ".join(names.values())
    if not wanted:
        if len(configurations) == 1:
            return configurations[0]
        message = f"Specify the environment. There are: {known}."
        return common.fail("environment_missing", message, names=[*names.values()])
    low = wanted.lower().removesuffix(".json")
    found = [name for name, stem in names.items() if stem.lower() == low]
    if not found:
        passes = common.make_name_filter(low)
        found = [name for name, stem in names.items() if passes(stem)]
    if len(found) == 1:
        return found[0]
    if found:
        matches = [names[name] for name in found]
        message = f"{len(found)} environments match '{wanted}': {', '.join(matches)}. Specify one of them."
        return common.fail("environment_ambiguous", message, names=matches)
    message = f"No environment matches '{wanted}'. There are: {known}."
    return common.fail("environment_not_found", message, names=[*names.values()])


def choose_environment(wanted, extra_vars, configurations):
    """Return (the filename of the environment configuration of a run, what chose it), or fail.

    WANTED wins. Without it, EXTRA_VARS of the config names the file, as it does for the
    pipeline, and the file has to be there under that exact name. When neither names one,
    find_environment() takes the only file of the folder.
    """
    if wanted:
        return find_environment(wanted, configurations), "--env"
    try:
        named = id_links.given_file_name(extra_vars)
    except id_links.LinkError as exc:
        return common.fail(exc.code, str(exc))
    if not named:
        return find_environment("", configurations), "only file"
    if named in configurations:
        return named, id_links.EXTRA_VARS_KEY
    known = [name[: -len(".json")] for name in configurations]
    message = (
        f"{id_links.EXTRA_VARS_KEY} of the config names {named}, which is not in the local folder. "
        f"Specify the environment with --env. There are: {', '.join(known)}."
    )
    return common.fail("environment_not_found", message, names=known)


def folders_up_to(root, start):
    """Return the folders from start up to root, both included."""
    return [start, *(folder for folder in start.parents if folder == root or root in folder.parents)]


def find_working_folder(root, tests_folder):
    """Return the nearest folder from the tests folder up to root with a Playwright config, or fail."""
    for folder in folders_up_to(root, root / tests_folder):
        if any((folder / name).is_file() for name in CONFIG_NAMES):
            return folder
    return common.fail(
        "playwright_config_missing",
        f"No playwright.config.ts in {root / tests_folder} or in a folder above it up to {root}.",
    )


def find_cli(root, working):
    """Return the Playwright command-line script installed for the working folder, or fail."""
    for folder in folders_up_to(root, working):
        if (folder / CLI).is_file():
            return folder / CLI
    return common.fail(
        "playwright_missing",
        f"Playwright is not installed for {working}. Run 'npm install' and 'npx playwright install' there.",
        folder=str(working),
    )
