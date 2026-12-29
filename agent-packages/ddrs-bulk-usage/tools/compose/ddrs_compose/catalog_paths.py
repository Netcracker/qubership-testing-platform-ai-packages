"""Optional helpers for locating a QA matrix workbook by filename.

**Not used for design compose.** `discover-suites` does **not** call these helpers;
the user must pass `--catalog` explicitly when importing a hand-built QA matrix.
"""

from __future__ import annotations

from pathlib import Path

_CANDIDATE_NAMES = (
    "Rating catalog TC's.xlsx",
    "Rating catalog TCs.xlsx",
    "Rating catalog TC.xlsx",
)


def discover_rating_catalog(
    rate_plan: Path, *, explicit: Path | None = None
) -> Path | None:
    """Resolve an explicit catalog path, or search next to rate_plan by legacy names.

      Prefer passing `explicit` from CLI `--catalog`. Auto-search beside rate_plan is
    legacy convenience only — not invoked from `discover-suites`.
    """
    if explicit is not None:
        p = explicit.resolve()
        return p if p.is_file() else None
    base = rate_plan.resolve().parent
    for name in _CANDIDATE_NAMES:
        candidate = base / name
        if candidate.is_file():
            return candidate
    return None
