# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Parse and apply human-editable bulk-rating-filters.md scope rules."""

from __future__ import annotations

import fnmatch
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ddrs_compose.case_selection import compile_exclude_b_regex

FILTERS_FILENAME = "bulk-rating-filters.md"
INVENTORY_FILENAME = "scope-inventory.md"
COMPOSE_REPORT_FILENAME = "compose-report.md"

_PACKAGE_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TEMPLATE_PATH = _PACKAGE_ROOT / "docs" / "bulk-rating-filters.template.md"
DEFAULT_EXAMPLE_PATH = _PACKAGE_ROOT / "docs" / "bulk-rating-filters.example.md"
_REGRESSION_SEED = _PACKAGE_ROOT / "docs" / "seeds" / "bulk-rating-filters.regression.md"
FILTER_SEEDS: dict[str, Path] = {
    "regression": _REGRESSION_SEED,
}
KNOWN_FILTER_SEEDS = frozenset(FILTER_SEEDS) | {"example"}


def resolve_filters_init_source(
    *,
    template: Path | None = None,
    seed: str | None = None,
) -> Path:
    """Resolve markdown source for init-filters (template / --seed / --template)."""
    if template is not None:
        return template
    key = (seed or "").strip().lower()
    if not key or key == "default":
        return DEFAULT_TEMPLATE_PATH
    if key == "example":
        return DEFAULT_EXAMPLE_PATH
    if key in FILTER_SEEDS:
        return FILTER_SEEDS[key]
    known = ", ".join(sorted(KNOWN_FILTER_SEEDS | {"default"}))
    raise BulkRatingFiltersError(f"unknown --seed {seed!r} (known: {known})")


class BulkRatingFiltersError(ValueError):
    pass


@dataclass
class NamedItem:
    name: str
    reason: str = ""


@dataclass
class SuiteOverride:
    suite_id: str
    entries: dict[str, str] = field(default_factory=dict)

    def get_list(self, key: str) -> list[str]:
        raw = self.entries.get(key, "").strip()
        if not raw:
            return []
        return [part.strip() for part in raw.split(",") if part.strip()]

    def get_int(self, key: str) -> int | None:
        raw = self.entries.get(key, "").strip()
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None


EXECUTABLE_SUITE_KEYS = frozenset(
    {
        "sampling_preset",
        "cost_groups_allow",
        "band_allow_patterns",
        "band_deny_patterns",
        "charge_segment_contains",
        "max_rows",
        "exclude_b_regex",
        "require_numeric_b",
        "sample_mode",
        "exclude",
    }
)

ER_SUITE_KEYS = frozenset(
    {
        "er_strategy",
        "er_preset",
        "scaling_units_divisor",
        "costing_rule_match",
        "default_pulse",
        "duration_default_seconds",
        "source_country",
        "rate_plan",
        "event_class",
        "catalog_workbook",
        "catalog_sheet",
        "section_header",
        "columns_tc_id",
        "columns_price",
    }
)

COMPILED_SUITE_KEYS = EXECUTABLE_SUITE_KEYS | ER_SUITE_KEYS

# Deprecated in MD (ignored): qa_target_rows — use max_rows only.
NON_EXECUTABLE_SUITE_KEYS = frozenset({"intent_note", "exclude_reason", "qa_target_rows"})


# One attribute per section the filters file defines.
@dataclass
class BulkRatingFilters:  # pylint: disable=too-many-instance-attributes
    event_types_allow: list[str] = field(default_factory=list)
    event_types_exclude: list[NamedItem] = field(default_factory=list)
    event_types_pending: list[NamedItem] = field(default_factory=list)
    rate_plan_deny_patterns: list[str] = field(default_factory=list)
    rate_plans_allow: list[str] = field(default_factory=list)
    rate_plans_exclude: list[NamedItem] = field(default_factory=list)
    event_classes_exclude: list[NamedItem] = field(default_factory=list)
    charge_segments_exclude: list[NamedItem] = field(default_factory=list)
    charge_segment_constraints: dict[str, dict[str, Any]] = field(default_factory=dict)
    suite_overrides: dict[str, SuiteOverride] = field(default_factory=dict)
    require_filters: bool = False
    row_confirm_threshold: int = 200
    shorten_cap: int = 200
    row_selection: str | None = None
    use_persisted_compose_policy: bool = False
    apply_row_filters_globally: bool = True
    source_path: Path | None = None

    @property
    def warn_row_threshold(self) -> int:
        """Alias for row_confirm_threshold (legacy compose policy key)."""
        return self.row_confirm_threshold

    def checksum(self) -> str:
        if self.source_path and self.source_path.is_file():
            data = self.source_path.read_bytes()
            return hashlib.sha256(data).hexdigest()[:16]
        return ""

    def has_event_type_allowlist(self) -> bool:
        return bool(self.event_types_allow)

    def warnings_if_missing(self) -> list[str]:
        if self.source_path is None:
            return [
                (
                    f"No `{FILTERS_FILENAME}` in sandbox design — compose may emit thousands of rows. "
                    f"Run `init-filters` and edit the file before full compose."
                )
            ]
        warns: list[str] = []
        if not self.event_types_allow:
            warns.append(
                "Event types **allow** list is empty — online scope is not narrowed by event type; "
                "confirm with QA/BA or fill ### allow."
            )
        return warns


_ITEM_RE = re.compile(r"^-\s*(.+?)(?:\s+[—–-]\s+(.+))?$")


def _parse_item_line(line: str, line_no: int) -> NamedItem:
    m = _ITEM_RE.match(line.strip())
    if not m:
        raise BulkRatingFiltersError(f"line {line_no}: expected bullet list item")
    name = m.group(1).strip()
    reason = (m.group(2) or "").strip()
    return NamedItem(name=name, reason=reason)


def _parse_plain_bullet(line: str, line_no: int) -> str:
    m = _ITEM_RE.match(line.strip())
    if not m:
        raise BulkRatingFiltersError(f"line {line_no}: expected bullet list item")
    return m.group(1).strip()


def _parse_constraint_line(line: str, line_no: int) -> tuple[str, dict[str, Any]]:
    raw = line.strip().lstrip("-").strip()
    if ":" not in raw:
        raise BulkRatingFiltersError(f"line {line_no}: constraint must be Name: key=value")
    name, rest = raw.split(":", 1)
    segment = name.strip()
    params: dict[str, Any] = {}
    for part in rest.split(","):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            try:
                params[k] = int(v)
            except ValueError:
                params[k] = v
    return segment, params


# One pass over the markdown lines; each section of the file has its own branch.
def parse_bulk_rating_filters(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    path: Path,
) -> BulkRatingFilters:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    out = BulkRatingFilters(source_path=path.resolve())

    section: str | None = None
    subsection: str | None = None
    current_suite: str | None = None

    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("# ") and not stripped.startswith("##"):
            continue
        if stripped.startswith("## ") and not stripped.startswith("###"):
            title = stripped[3:].strip().lower()
            section = title
            subsection = None
            current_suite = None
            continue
        if stripped.startswith("### "):
            sub = stripped[4:].strip()
            if section == "per suite overrides":
                current_suite = sub
                out.suite_overrides.setdefault(current_suite, SuiteOverride(suite_id=current_suite))
                subsection = None
            else:
                subsection = sub.lower()
                current_suite = None
            continue

        if section == "event types":
            if subsection == "allow":
                if stripped.startswith("- "):
                    out.event_types_allow.append(_parse_plain_bullet(stripped, i))
                elif stripped and not stripped.startswith("#"):
                    raise BulkRatingFiltersError(f"line {i}: expected bullet under ### allow")
            elif subsection == "exclude" and stripped.startswith("- "):
                out.event_types_exclude.append(_parse_item_line(stripped, i))
            elif subsection == "pending" and stripped.startswith("- "):
                out.event_types_pending.append(_parse_item_line(stripped, i))
        elif section == "rate plans":
            if subsection == "deny_patterns" and stripped.startswith("- "):
                pat = _parse_plain_bullet(stripped, i).strip("`")
                out.rate_plan_deny_patterns.append(pat)
            elif subsection == "allow" and stripped.startswith("- "):
                out.rate_plans_allow.append(_parse_plain_bullet(stripped, i))
            elif subsection == "exclude" and stripped.startswith("- "):
                out.rate_plans_exclude.append(_parse_item_line(stripped, i))
        elif section == "event classes":
            if subsection == "exclude" and stripped.startswith("- "):
                out.event_classes_exclude.append(_parse_item_line(stripped, i))
        elif section == "charge segments":
            if subsection == "exclude" and stripped.startswith("- "):
                out.charge_segments_exclude.append(_parse_item_line(stripped, i))
            elif subsection == "constraints" and stripped.startswith("- "):
                seg, params = _parse_constraint_line(stripped, i)
                out.charge_segment_constraints[seg] = params
        elif section == "per suite overrides" and current_suite:
            if stripped.startswith("- "):
                raw = stripped.lstrip("-").strip()
                if ":" in raw:
                    k, v = raw.split(":", 1)
                    out.suite_overrides[current_suite].entries[k.strip()] = v.strip()
        elif section == "row filters (global)":
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                key = k.strip().lower()
                val = v.strip().lower()
                if key == "apply_to_all_suites":
                    out.apply_row_filters_globally = val in ("true", "yes", "1")
        elif section == "compose policy" and ":" in stripped:
            k, v = stripped.split(":", 1)
            key = k.strip().lower()
            val = v.strip().lower()
            if key == "require_filters":
                out.require_filters = val in ("true", "yes", "1")
            elif key in ("warn_row_threshold", "row_confirm_threshold"):
                try:
                    out.row_confirm_threshold = int(v.strip())
                except ValueError:
                    raise BulkRatingFiltersError(f"line {i}: invalid row_confirm_threshold") from None
            elif key == "shorten_cap":
                try:
                    out.shorten_cap = int(v.strip())
                except ValueError:
                    raise BulkRatingFiltersError(f"line {i}: invalid shorten_cap") from None
            elif key == "row_selection":
                if not val:
                    out.row_selection = None
                elif val in ("shorten", "full"):
                    out.row_selection = val
                else:
                    raise BulkRatingFiltersError(f"line {i}: row_selection must be shorten or full")
            elif key == "use_persisted_compose_policy":
                out.use_persisted_compose_policy = val in ("true", "yes", "1")

    return out


def load_filters_if_present(filters_path: Path) -> BulkRatingFilters | None:
    if not filters_path.is_file():
        return None
    return parse_bulk_rating_filters(filters_path)


def _name_excluded_by_list(name: str, items: list[NamedItem]) -> str | None:
    key = name.strip().lower()
    for item in items:
        if item.name.strip().lower() == key:
            return item.reason or "excluded by scope"
    return None


def rate_plan_allowed(filters: BulkRatingFilters, rate_plan_name: str) -> tuple[bool, str]:
    rp = rate_plan_name.strip()
    if not rp:
        return True, ""
    for pat in filters.rate_plan_deny_patterns:
        if fnmatch.fnmatchcase(rp, pat) or fnmatch.fnmatchcase(rp.lower(), pat.lower()):
            return False, f"rate plan matches deny pattern {pat!r}"
    reason = _name_excluded_by_list(rp, filters.rate_plans_exclude)
    if reason:
        return False, reason
    if filters.rate_plans_allow:
        allow_lower = {a.strip().lower() for a in filters.rate_plans_allow}
        if rp.lower() not in allow_lower:
            return False, "rate plan not in allow list"
    return True, ""


def event_class_allowed(filters: BulkRatingFilters, event_class: str) -> tuple[bool, str]:
    reason = _name_excluded_by_list(event_class, filters.event_classes_exclude)
    if reason:
        return False, reason
    return True, ""


def charge_segment_allowed(filters: BulkRatingFilters, segment: str) -> tuple[bool, str]:
    reason = _name_excluded_by_list(segment, filters.charge_segments_exclude)
    if reason:
        return False, reason
    return True, ""


def suite_exclusion_reason(
    filters: BulkRatingFilters,
    *,
    suite_id: str,
    design_filter: dict[str, Any],
    design_event_types: list[str] | None = None,
) -> str | None:
    """Return exclusion reason or None if suite stays in bulk scope."""
    rp = str(design_filter.get("rate_plan") or "").strip()
    if rp:
        ok, why = rate_plan_allowed(filters, rp)
        if not ok:
            return why

    ec = str(design_filter.get("event_class") or "").strip()
    if ec:
        ok, why = event_class_allowed(filters, ec)
        if not ok:
            return why

    if filters.has_event_type_allowlist() and design_event_types:
        allowed = {a.strip().lower() for a in filters.event_types_allow}
        if not any(et.strip().lower() in allowed for et in design_event_types):
            return "no design_event_types match event types allow list"

    ov = filters.suite_overrides.get(suite_id)
    if ov and ov.entries.get("exclude", "").lower() in ("true", "yes", "1"):
        return ov.entries.get("exclude_reason") or "excluded by per-suite override"

    return None


def suite_has_executable_sampling(ov: SuiteOverride | None) -> bool:
    if ov is None:
        return False
    return any(k in EXECUTABLE_SUITE_KEYS for k in ov.entries)


def suite_has_executable_er(ov: SuiteOverride | None) -> bool:
    if ov is None:
        return False
    return any(k in ER_SUITE_KEYS for k in ov.entries)


def suite_regex_validation_errors(filters: BulkRatingFilters | None) -> list[str]:
    """Compile every suite `exclude_b_regex`; one error line per invalid pattern."""
    if filters is None:
        return []
    out: list[str] = []
    for suite_id in sorted(filters.suite_overrides):
        pattern = filters.suite_overrides[suite_id].entries.get("exclude_b_regex")
        if not pattern:
            continue
        try:
            compile_exclude_b_regex(str(pattern))
        except ValueError as exc:
            out.append(f"suite {suite_id}: {exc}")
    return out


def _merge_case_selection(body: dict[str, Any], patch: dict[str, Any]) -> None:
    selection = dict(body.get("case_selection") or {})
    selection.update(patch)
    body["case_selection"] = selection


def _apply_preset_patch(body: dict[str, Any], patch: dict[str, Any]) -> None:
    for key, val in patch.items():
        if key == "case_selection" and isinstance(val, dict):
            _merge_case_selection(body, val)
        else:
            body[key] = val


def _apply_er_patch(body: dict[str, Any], patch: dict[str, Any]) -> None:
    for key, val in patch.items():
        if key == "er_strategy":
            body["type"] = val
        elif key == "case_selection" and isinstance(val, dict):
            _merge_case_selection(body, val)
        else:
            body[key] = val


def build_row_filter_dict(filters: BulkRatingFilters, body: dict[str, Any]) -> dict[str, Any]:
    if not filters.apply_row_filters_globally:
        return {
            "event_classes_exclude": [],
            "charge_segments_exclude": [],
            "band_allow_patterns": list(body.get("band_allow_patterns") or []),
            "band_deny_patterns": list(body.get("band_deny_patterns") or []),
            "charge_segment_contains": str(body.get("charge_segment_contains") or ""),
        }
    return {
        "event_classes_exclude": [i.name for i in filters.event_classes_exclude],
        "charge_segments_exclude": [i.name for i in filters.charge_segments_exclude],
        "band_allow_patterns": list(body.get("band_allow_patterns") or []),
        "band_deny_patterns": list(body.get("band_deny_patterns") or []),
        "charge_segment_contains": str(body.get("charge_segment_contains") or ""),
    }


def effective_sampling_for_suite(
    filters: BulkRatingFilters | None,
    suite_id: str,
    profile_body: dict[str, Any],
) -> dict[str, Any]:
    ov = filters.suite_overrides.get(suite_id) if filters else None
    rf = profile_body.get("row_filter") if isinstance(profile_body.get("row_filter"), dict) else {}
    cs = profile_body.get("case_selection") if isinstance(profile_body.get("case_selection"), dict) else {}
    max_rows = cs.get("max_rows")
    if ov and max_rows is None:
        max_rows = ov.get_int("max_rows")
    return {
        "sampling_preset": (ov.entries.get("sampling_preset") if ov else "") or "",
        "cost_groups": profile_body.get("cost_groups"),
        "band_allow_patterns": rf.get("band_allow_patterns") or profile_body.get("band_allow_patterns"),
        "band_deny_patterns": rf.get("band_deny_patterns") or profile_body.get("band_deny_patterns"),
        "charge_segment_contains": rf.get("charge_segment_contains") or profile_body.get("charge_segment_contains"),
        "max_rows": max_rows,
        "er_strategy": profile_body.get("type") or "",
        "er_preset": (ov.entries.get("er_preset") if ov else "") or "",
        "scaling_units_divisor": profile_body.get("scaling_units_divisor"),
        "costing_rule_match": profile_body.get("costing_rule_match") or "",
    }


# One pass applying every override key the filters file defines.
def apply_filters_to_profile(  # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    filters: BulkRatingFilters,
    suite_id: str,
    profile_body: dict[str, Any],
) -> dict[str, Any]:
    """Apply sampling presets, row filters, and case_selection from bulk-rating-filters.md."""
    # The preset tables pull openpyxl in through er_intl_voice; the filters parser stays importable without it.
    from ddrs_compose.sampling_presets import (  # pylint: disable=import-outside-toplevel
        SamplingPresetError,
        get_sampling_preset,
    )

    body = dict(profile_body)
    ov = filters.suite_overrides.get(suite_id)

    if ov and ov.entries.get("sampling_preset"):
        try:
            preset = get_sampling_preset(ov.entries["sampling_preset"])
        except SamplingPresetError as exc:
            raise BulkRatingFiltersError(str(exc)) from exc
        _apply_preset_patch(body, preset)

    if ov and ov.entries.get("er_preset"):
        # Same reason: keep the parser importable in a plain-stdlib environment.
        from ddrs_compose.er_recipe_presets import (  # pylint: disable=import-outside-toplevel
            ErRecipePresetError,
            get_er_recipe_preset,
        )

        try:
            er_patch = get_er_recipe_preset(ov.entries["er_preset"])
        except ErRecipePresetError as exc:
            raise BulkRatingFiltersError(str(exc)) from exc
        _apply_er_patch(body, er_patch)

    if ov:
        if ov.entries.get("er_strategy"):
            body["type"] = ov.entries["er_strategy"].strip()
        for key in (
            "scaling_units_divisor",
            "costing_rule_match",
            "default_pulse",
            "duration_default_seconds",
            "source_country",
            "rate_plan",
            "event_class",
            "catalog_workbook",
            "catalog_sheet",
            "section_header",
        ):
            if key in ov.entries and ov.entries[key].strip():
                raw = ov.entries[key].strip()
                if key in ("scaling_units_divisor", "default_pulse", "duration_default_seconds"):
                    body[key] = int(raw)
                else:
                    body[key] = raw
        cols_tc = ov.entries.get("columns_tc_id", "").strip()
        cols_price = ov.entries.get("columns_price", "").strip()
        if cols_tc or cols_price:
            columns = dict(body.get("columns") or {})
            if cols_tc:
                columns["tc_id"] = cols_tc
            if cols_price:
                columns["price"] = cols_price
            body["columns"] = columns

    if ov:
        groups = ov.get_list("cost_groups_allow")
        if groups:
            body["cost_groups"] = groups
        allow_p = ov.get_list("band_allow_patterns")
        if allow_p:
            body["band_allow_patterns"] = allow_p
        deny_p = ov.get_list("band_deny_patterns")
        if deny_p:
            body["band_deny_patterns"] = deny_p
        if "charge_segment_contains" in ov.entries:
            body["charge_segment_contains"] = ov.entries["charge_segment_contains"].strip()

    body["row_filter"] = build_row_filter_dict(filters, body)

    selection = dict(body.get("case_selection") or {})
    for params in filters.charge_segment_constraints.values():
        max_d = params.get("max_duration_sec")
        if max_d is not None:
            selection.setdefault("max_duration_sec", max_d)

    if ov:
        max_rows = ov.get_int("max_rows")
        if max_rows is not None:
            selection["max_rows"] = max_rows
        if "exclude_b_regex" in ov.entries:
            selection["exclude_b_regex"] = ov.entries["exclude_b_regex"]
        if "sample_mode" in ov.entries:
            selection["sample_mode"] = ov.entries["sample_mode"]
        if ov.entries.get("require_numeric_b", "").lower() in ("true", "yes", "1"):
            selection["require_numeric_b"] = True

    if selection:
        body["case_selection"] = selection
    return body


def merge_scope_into_profile(
    filters: BulkRatingFilters,
    suite_id: str,
    profile_body: dict[str, Any],
) -> dict[str, Any]:
    """Alias for apply_filters_to_profile (backward compatible)."""
    return apply_filters_to_profile(filters, suite_id, profile_body)


def filters_human_summary(filters: BulkRatingFilters | None) -> list[str]:
    if filters is None:
        return ["(no bulk-rating-filters.md)"]
    lines = []
    if filters.event_types_allow:
        lines.append(f"event types allow: {', '.join(filters.event_types_allow)}")
    if filters.rate_plan_deny_patterns:
        lines.append(f"rate plan deny patterns: {', '.join(filters.rate_plan_deny_patterns)}")
    if filters.rate_plans_exclude:
        lines.append("rate plans exclude: " + ", ".join(f"{i.name}" for i in filters.rate_plans_exclude))
    if filters.event_classes_exclude:
        lines.append("event classes exclude: " + ", ".join(f"{i.name}" for i in filters.event_classes_exclude))
    if filters.charge_segments_exclude:
        lines.append("charge segments exclude: " + ", ".join(f"{i.name}" for i in filters.charge_segments_exclude))
    lines.extend(
        (
            f"row_confirm_threshold: {filters.row_confirm_threshold}",
            f"shorten_cap: {filters.shorten_cap}",
        )
    )
    if filters.row_selection:
        lines.append(f"row_selection: {filters.row_selection}")
    if filters.use_persisted_compose_policy:
        lines.append("use_persisted_compose_policy: true")
    if filters.require_filters:
        lines.append("require_filters: true")
    return lines
