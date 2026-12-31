# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Row-level filters for RatingElement / costcode compose (from bulk-rating-filters.md)."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from typing import Any

from ddrs_compose.er_rate_plan_common import txt


@dataclass(frozen=True)
class RowFilterSpec:
    event_classes_exclude: tuple[str, ...] = ()
    charge_segments_exclude: tuple[str, ...] = ()
    band_allow_patterns: tuple[str, ...] = ()
    band_deny_patterns: tuple[str, ...] = ()
    charge_segment_contains: str = ""

    @classmethod
    def from_profile_row_filter(cls, blob: dict[str, Any] | None) -> RowFilterSpec | None:
        if not blob or not isinstance(blob, dict):
            return None
        return cls(
            event_classes_exclude=_tuple_str(blob.get("event_classes_exclude")),
            charge_segments_exclude=_tuple_str(blob.get("charge_segments_exclude")),
            band_allow_patterns=_tuple_str(blob.get("band_allow_patterns")),
            band_deny_patterns=_tuple_str(blob.get("band_deny_patterns")),
            charge_segment_contains=str(blob.get("charge_segment_contains") or "").strip(),
        )


def _tuple_str(val: Any) -> tuple[str, ...]:
    if not val:
        return ()
    if isinstance(val, (list, tuple)):
        return tuple(str(x).strip() for x in val if str(x).strip())
    return (str(val).strip(),)


def _excluded_name(name: str, excludes: tuple[str, ...]) -> bool:
    key = name.strip().lower()
    return any(item.strip().lower() == key for item in excludes)


def _band_patterns_ok(band: str, spec: RowFilterSpec) -> bool:
    name = band.strip()
    if not name:
        return not spec.band_allow_patterns
    for pat in spec.band_deny_patterns:
        if fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(name.lower(), pat.lower()):
            return False
    if spec.band_allow_patterns:
        for pat in spec.band_allow_patterns:
            if fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(name.lower(), pat.lower()):
                return True
        return False
    return True


# Each filter dimension decides its own return.
def rating_element_row_ok(  # pylint: disable=too-many-return-statements
    row: tuple[Any, ...] | list[Any],
    spec: RowFilterSpec | None,
    *,
    rate_plan: str = "",
    event_class: str = "",
) -> bool:
    if spec is None:
        return True
    band = txt(row[0]) if row else ""
    ec = txt(row[1]).lower() if len(row) > 1 else ""
    if event_class and ec and ec != event_class.strip().lower():
        return False
    if _excluded_name(ec, spec.event_classes_exclude):
        return False
    if len(row) > 6:
        seg = txt(row[6])
        if _excluded_name(seg, spec.charge_segments_exclude):
            return False
        if spec.charge_segment_contains and spec.charge_segment_contains.lower() not in seg.lower():
            return False
    if rate_plan and len(row) > 18:
        rp_cell = txt(row[18]).lower()
        want = rate_plan.strip().lower()
        if want not in rp_cell:
            return False
    return not (band and not _band_patterns_ok(band, spec))


def cost_band_ok(band: str, spec: RowFilterSpec | None) -> bool:
    if spec is None:
        return True
    return _band_patterns_ok(band, spec)
