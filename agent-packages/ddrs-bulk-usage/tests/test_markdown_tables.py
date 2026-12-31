"""Tests of the markdown tables of the ddrs-bulk-usage package.

A blank line between two table rows breaks the GFM table: the header, the separator, and the rows stop
rendering as one table. The checked-in markdown keeps its rows contiguous, and this test fails when a
blank line splits rows again. A blank line between two tables stays legal, so the test flags a blank
only when the line after it is a row that is not the start of a fresh table.
"""

from __future__ import annotations

import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def is_separator(line: str | None) -> bool:
    """The `|---|---|` separator row of a table."""
    if line is None:
        return False
    parts = [p.strip() for p in line.strip().strip("|").split("|")]
    return bool(parts) and all(p and all(c in "-: " for c in p) for p in parts)


def blank_line_splits_table(lines: list[str], i: int) -> bool:
    """The blank line at i sits between two table rows, and the next row is not the separator."""
    return (
        i > 0
        and lines[i - 1].lstrip().startswith("|")
        and i + 1 < len(lines)
        and lines[i + 1].lstrip().startswith("|")
        and not is_separator(lines[i + 2] if i + 2 < len(lines) else None)
    )


def table_breaks(text: str) -> list[int]:
    """Return the 1-based line numbers of blank lines that split the rows of one table."""
    lines = text.splitlines()
    breaks = []
    in_fence = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        if line.strip() == "" and blank_line_splits_table(lines, i):
            breaks.append(i + 1)
    return breaks


class MarkdownTableTest(unittest.TestCase):
    """No markdown file of the package keeps a blank line inside a table."""

    def test_no_blank_line_inside_a_table(self) -> None:
        """Every blank line between two table rows is a table boundary, not a break."""
        for path in sorted(PACKAGE_ROOT.rglob("*.md")):
            with self.subTest(file=str(path.relative_to(PACKAGE_ROOT))):
                self.assertEqual(table_breaks(path.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
