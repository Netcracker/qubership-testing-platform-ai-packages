"""Curated subset of composed rows (runner-friendly workbooks)."""

from __future__ import annotations

import random
import re
from typing import Any


def compile_exclude_b_regex(pattern: str) -> re.Pattern[str]:
    """Compile a user-provided exclude_b_regex; ValueError carries the pattern.

    `re.error` is not a `ValueError`, so the compose per-suite handler would
    miss it; converting here keeps one guarded compile for every caller.
    """
    try:
        return re.compile(pattern)
    except re.error as exc:
        raise ValueError(f"invalid exclude_b_regex {pattern!r}: {exc}") from exc


# The selection spreads into the row walk; one keyword per caller knob.
def apply_case_selection(  # pylint: disable=too-many-arguments,too-many-locals
    data_rows: list[list[Any]],
    selection: dict[str, Any] | None,
    *,
    b_col: int,
    id_col: int = 0,
    tc_col: int = 1,
    tc_id_prefix: str = "RP_",
    sort_key_col: int | None = None,
) -> list[list[Any]]:
    """Filter and optionally cap rows; re-number ID and TC ID afterward."""
    if not data_rows:
        return data_rows
    if not selection:
        return data_rows

    rows = [list(r) for r in data_rows]
    key_col = sort_key_col if sort_key_col is not None else b_col
    rows.sort(key=lambda r: str(r[key_col] or "").strip().lower())

    pattern = selection.get("exclude_b_regex")
    if isinstance(pattern, str) and pattern:
        rx = compile_exclude_b_regex(pattern)
        rows = [r for r in rows if not rx.search(str(r[b_col] or ""))]

    require_numeric = selection.get("require_numeric_b")
    if require_numeric is True:

        def numeric_b(r: list[Any]) -> bool:
            s = str(r[b_col] or "").strip().lstrip("+")
            return bool(s) and s.isdigit()

        rows = [r for r in rows if numeric_b(r)]

    max_rows = selection.get("max_rows")
    try:
        cap = int(max_rows) if max_rows is not None else 0
    except (TypeError, ValueError):
        cap = 0

    if 0 < cap < len(rows):
        mode = str(selection.get("sample_mode") or "spread")
        if mode == "first":
            rows = rows[:cap]
        elif mode == "random":
            seed = int(selection.get("random_seed") or 0)
            rng = random.Random(seed)
            rows = rng.sample(rows, cap)
            rows.sort(key=lambda r: str(r[key_col] or "").strip().lower())
        else:
            n = len(rows)
            if cap == 1:
                rows = [rows[n // 2]]
            else:
                step = (n - 1) / (cap - 1)
                indices = [min(n - 1, round(i * step)) for i in range(cap)]
                rows = [rows[i] for i in indices]

    for i, row in enumerate(rows, start=1):
        row[id_col] = str(i)
        row[tc_col] = f"{tc_id_prefix}{i:03d}"
    return rows
