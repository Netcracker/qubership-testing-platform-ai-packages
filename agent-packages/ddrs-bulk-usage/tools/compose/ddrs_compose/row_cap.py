# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Row-count confirmation when filter selection exceeds threshold."""

from __future__ import annotations

import copy
import sys
from dataclasses import dataclass
from typing import Any

from ddrs_compose.bulk_rating_filters import BulkRatingFilters

DEFAULT_ROW_CONFIRM_THRESHOLD = 200
DEFAULT_SHORTEN_CAP = 200


@dataclass(frozen=True)
class RowCountEstimate:
    """Row estimates for scope preview and compose gates."""

    filtered_rows: int | None
    rows_if_shortened: int | None
    uncapped_rows: int | None = None

    def needs_confirmation(self, threshold: int) -> bool:
        # When MD/preset sets max_rows, filtered_rows is the runnable workbook size.
        if (
            self.filtered_rows is not None
            and self.uncapped_rows is not None
            and self.filtered_rows < self.uncapped_rows
        ):
            basis = self.filtered_rows
        else:
            basis = self.uncapped_rows if self.uncapped_rows is not None else self.filtered_rows
        return basis is not None and basis > threshold


def strip_max_rows_from_profile(profile: dict[str, Any]) -> dict[str, Any]:
    body = copy.deepcopy(profile)
    sel = dict(body.get("case_selection") or {})
    sel.pop("max_rows", None)
    if sel:
        body["case_selection"] = sel
    else:
        body.pop("case_selection", None)
    return body


def apply_row_cap_to_profile(profile: dict[str, Any], cap: int) -> dict[str, Any]:
    body = copy.deepcopy(profile)
    sel = dict(body.get("case_selection") or {})
    sel["max_rows"] = cap
    if "sample_mode" not in sel:
        sel["sample_mode"] = "spread"
    body["case_selection"] = sel
    return body


def row_selection_for_suite(
    filters: BulkRatingFilters | None,
    suite_id: str,
    *,
    cli_selection: str | None = None,
) -> str | None:
    if cli_selection in ("shorten", "full"):
        return cli_selection
    if filters is None:
        return None
    if not filters.use_persisted_compose_policy:
        return None
    if filters.row_selection in ("shorten", "full"):
        return filters.row_selection
    ov = filters.suite_overrides.get(suite_id)
    if ov and ov.entries.get("row_selection") in ("shorten", "full"):
        return ov.entries["row_selection"]
    return None


def confirm_threshold(filters: BulkRatingFilters | None) -> int:
    if filters is None:
        return DEFAULT_ROW_CONFIRM_THRESHOLD
    return filters.row_confirm_threshold


def effective_shorten_cap(filters: BulkRatingFilters | None) -> int:
    if filters is None:
        return DEFAULT_SHORTEN_CAP
    return filters.shorten_cap


def prepare_compose_profile(
    profile: dict[str, Any],
    *,
    selection: str | None,
    cap: int,
) -> dict[str, Any]:
    """Apply compose row policy on top of MD filters (layer 2 max_rows preserved on full).

    - None — use executable profile from bulk-rating-filters.md as-is.
    - full — same as None; only bypasses the row-count confirmation gate (intl 328, etc.).
    - shorten — cap to ``cap`` when that is stricter than existing case_selection.max_rows.
    """
    if selection == "shorten":
        body = copy.deepcopy(profile)
        sel = dict(body.get("case_selection") or {})
        existing = sel.get("max_rows")
        try:
            existing_n = int(existing) if existing is not None else None
        except (TypeError, ValueError):
            existing_n = None
        if existing_n is not None and existing_n <= cap:
            return body
        return apply_row_cap_to_profile(body, cap)
    return copy.deepcopy(profile)


def print_row_confirmation_required(
    suites: list[tuple[str, int, int]],
    *,
    threshold: int,
    shorten_cap: int,
    file: Any = sys.stderr,
) -> None:
    print(file=file)
    print("ROW COUNT CONFIRMATION REQUIRED", file=file)
    print(
        f"The suites below exceed {threshold} cases after filters (without row cap). "
        "Choose one option and re-run compose-suites:",
        file=file,
    )
    print(
        "  --row-selection full     compose with MD filters + max_rows (approve count > threshold)",
        file=file,
    )
    print(
        f"  --row-selection shorten  cap to {shorten_cap} rows where MD has no lower max_rows",
        file=file,
    )
    print(
        "Re-run: compose-suites --approve-scope --row-selection full|shorten",
        file=file,
    )
    print(
        "Optional: persist-compose-policy after user confirms saving to bulk-rating-filters.md",
        file=file,
    )
    print(file=file)
    print("| Suite | Rows after filters | Rows if shortened |", file=file)
    print("|-------|-------------------:|------------------:|", file=file)
    for sid, filtered, short in suites:
        print(f"| {sid} | {filtered} | {short} |", file=file)
    print(file=file)
