"""Self-test of the ddrs-bulk-usage package.

Run: python tests/selftest.py

The suite has two parts: the pytest tests of the compose tool in
tools/compose/tests, which need pytest and openpyxl, and the tests of the
adapt lint script and the SKILL.md frontmatter in tests/, which need the
standard library and pyyaml. pytest runs all of them. When one of the
packages is missing, the self-test reports it and exits 0: the run is
optional on a machine that did not change this package, and mandatory on
one that did, so install them there (CI installs them in
.github/workflows/package-tests.yaml before the run).

Requires Python 3.9 or later.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the package

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_DIR = PACKAGE_ROOT / "tools" / "compose"
TEST_TARGETS = [
    str(COMPOSE_DIR / "tests"),
    str(PACKAGE_ROOT / "tests" / "test_lint_bulk_family.py"),
    str(PACKAGE_ROOT / "tests" / "test_skill_frontmatter.py"),
    str(PACKAGE_ROOT / "tests" / "test_markdown_tables.py"),
]


def missing_packages() -> list[str]:
    """Return the test dependencies that this interpreter cannot import."""
    missing = []
    for module, package in (("pytest", "pytest"), ("openpyxl", "openpyxl"), ("yaml", "pyyaml")):
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(package)
    return missing


def main() -> int:
    """Run the whole suite through pytest, or report a skipped run."""
    missing = missing_packages()
    if missing:
        print(
            "ddrs-bulk-usage selftest: SKIPPED, "
            + " and ".join(missing)
            + " not installed; run `python -m pip install pytest openpyxl`"
            " to execute the tests"
        )
        return 0
    sys.path.insert(0, str(COMPOSE_DIR))
    pytest = importlib.import_module("pytest")
    return pytest.main(["-q"] + TEST_TARGETS)


if __name__ == "__main__":
    raise SystemExit(main())
