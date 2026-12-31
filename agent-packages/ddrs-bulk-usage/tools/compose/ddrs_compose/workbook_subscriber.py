# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Patch subscriber fields in composed bulk input xlsx (post-compose)."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.er_rate_plan_common import normalize_b
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import (
    ProjectConfig,
    ProjectConfigError,
    read_config,
    sandbox_config_path,
)

SUBSCRIBER_BINDINGS_FILENAME = "subscriber-bindings.json"
DEFAULT_SHEET = "Usages"

RESULT_COLUMNS = (
    "STATUS",
    "ERROR DESC",
    "EVENT COST AR",
    "EVENT COST AR (ND)",
    "TC STATUS",
)

SUBSCRIBER_FIELD_KEYS = frozenset({"calling_number", "imsi", "account_number", "note", "customer_ref"})


class SubscriberBindingsError(ValueError):
    pass


@dataclass
class SubscriberTriple:
    calling_number: str | None = None
    imsi: str | None = None
    account_number: str | None = None

    def has_any(self) -> bool:
        return bool(self.calling_number or self.imsi or self.account_number)

    def merged_with(self, other: SubscriberTriple) -> SubscriberTriple:
        return SubscriberTriple(
            calling_number=other.calling_number or self.calling_number,
            imsi=other.imsi or self.imsi,
            account_number=other.account_number or self.account_number,
        )


@dataclass
class SubscriberBindings:
    version: int
    default: SubscriberTriple
    workbooks: dict[str, SubscriberTriple]
    raw: dict[str, Any] = field(default_factory=dict)

    def for_workbook(self, basename: str) -> SubscriberTriple:
        base = self.default
        specific = self.workbooks.get(basename)
        if specific is None:
            return base
        return base.merged_with(specific)


@dataclass
class PatchReport:
    workbook: str
    rows_patched: int
    update_b: bool
    dry_run: bool
    sample_row: int | None = None
    before: dict[str, str] = field(default_factory=dict)
    after: dict[str, str] = field(default_factory=dict)


def _triple_from_obj(obj: Any) -> SubscriberTriple:
    if not isinstance(obj, dict):
        return SubscriberTriple()
    return SubscriberTriple(
        calling_number=_opt_str(obj.get("calling_number")),
        imsi=_opt_str(obj.get("imsi")),
        account_number=_opt_str(obj.get("account_number")),
    )


def _opt_str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _json_bindings_error(path: Path, exc: json.JSONDecodeError) -> SubscriberBindingsError:
    msg = f"{path}: invalid JSON: {exc}"
    detail = str(exc)
    if "BOM" in detail or path.read_bytes().startswith(b"\xef\xbb\xbf"):
        msg += (
            " Save as UTF-8 without BOM (PowerShell: -Encoding utf8NoBOM), or run "
            "`python -m ddrs_compose normalize-subscriber-bindings --repo-root <repo>`."
        )
    return SubscriberBindingsError(msg)


def _read_json_file(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise _json_bindings_error(path, exc) from exc
    if not isinstance(payload, dict):
        raise SubscriberBindingsError(f"{path}: top-level must be an object")
    return payload


def _write_json_file(path: Path, raw: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")


def normalize_subscriber_bindings_file(path: Path) -> bool:
    """Rewrite bindings as UTF-8 JSON without BOM. Returns True if bytes changed."""
    if not path.is_file():
        raise SubscriberBindingsError(f"bindings file not found: {path}")
    raw = _read_json_file(path)
    normalized = json.dumps(raw, indent=2) + "\n"
    before = path.read_bytes()
    had_bom = before.startswith(b"\xef\xbb\xbf")
    try:
        current = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        current = ""
    changed = had_bom or current != normalized
    if changed:
        _write_json_file(path, raw)
    return changed


def load_subscriber_bindings(path: Path) -> SubscriberBindings:
    if not path.is_file():
        raise SubscriberBindingsError(f"bindings file not found: {path}")
    raw = _read_json_file(path)
    version = raw.get("version", 1)
    if not isinstance(version, int) or version < 1:
        raise SubscriberBindingsError(f"{path}: version must be a positive integer")
    default = _triple_from_obj(raw.get("default"))
    workbooks_raw = raw.get("workbooks") or {}
    if not isinstance(workbooks_raw, dict):
        raise SubscriberBindingsError(f"{path}: workbooks must be an object")
    workbooks: dict[str, SubscriberTriple] = {}
    for name, body in workbooks_raw.items():
        if not isinstance(name, str) or not name.strip():
            raise SubscriberBindingsError(f"{path}: invalid workbook key {name!r}")
        if name.strip().startswith("_"):
            continue
        workbooks[name.strip()] = _triple_from_obj(body)
    return SubscriberBindings(version=version, default=default, workbooks=workbooks, raw=raw)


def bindings_has_actionable(bindings: SubscriberBindings) -> bool:
    if bindings.default.has_any():
        return True
    return any(t.has_any() for t in bindings.workbooks.values())


def resolve_subscriber_bindings_path(layout: RepoLayout, path_arg: str) -> Path:
    if path_arg and path_arg.strip():
        return Path(path_arg).resolve()
    return default_bindings_path(layout)


def read_subscriber_from_workbook(xlsx_path: Path) -> SubscriberTriple:
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb[DEFAULT_SHEET] if DEFAULT_SHEET in wb.sheetnames else wb.active
    headers = _header_map(ws)
    col_calling = headers.get("CALLING NUMBER")
    col_imsi = headers.get("IMSI")
    col_account = headers.get("ACCOUNT NUMBER")

    def cell_val(row_idx: int, col: int | None) -> str | None:
        if col is None:
            return None
        return _opt_str(ws.cell(row=row_idx, column=col + 1).value)

    for row_idx in range(2, ws.max_row + 1):
        calling = cell_val(row_idx, col_calling)
        imsi = cell_val(row_idx, col_imsi)
        account = cell_val(row_idx, col_account)
        if calling or imsi or account:
            wb.close()
            return SubscriberTriple(
                calling_number=calling,
                imsi=imsi,
                account_number=account,
            )
    wb.close()
    return SubscriberTriple()


def _triple_to_binding_fields(triple: SubscriberTriple) -> dict[str, str]:
    out: dict[str, str] = {}
    if triple.calling_number:
        out["calling_number"] = triple.calling_number
    if triple.imsi:
        out["imsi"] = triple.imsi
    if triple.account_number:
        out["account_number"] = triple.account_number
    return out


SYNC_BINDINGS_MODES = ("fill-empty", "overwrite")


# Each binding field is validated in its own branch.
def sync_subscriber_bindings_file(  # pylint: disable=too-many-branches
    path: Path,
    updates: dict[str, SubscriberTriple],
    *,
    default_triple: SubscriberTriple | None = None,
    mode: str = "fill-empty",
) -> Path:
    if mode not in SYNC_BINDINGS_MODES:
        raise ValueError(f"sync mode must be fill-empty or overwrite, got {mode!r}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        raw = _read_json_file(path)
    else:
        raw = {"version": 1, "default": {}, "workbooks": {}}

    raw.setdefault("version", 1)
    workbooks_raw = raw.setdefault("workbooks", {})
    if not isinstance(workbooks_raw, dict):
        workbooks_raw = {}
        raw["workbooks"] = workbooks_raw

    if default_triple and default_triple.has_any():
        default_obj = raw.setdefault("default", {})
        if isinstance(default_obj, dict):
            for key, val in _triple_to_binding_fields(default_triple).items():
                default_obj[key] = val

    for basename, triple in updates.items():
        if not triple.has_any():
            continue
        entry = workbooks_raw.get(basename)
        if not isinstance(entry, dict):
            entry = {}
            workbooks_raw[basename] = entry
        locked = entry.get("locked") is True
        if not locked:
            for key, val in _triple_to_binding_fields(triple).items():
                if mode == "overwrite" or not entry.get(key):
                    entry[key] = val

    meta = raw.setdefault("_meta", {})
    if isinstance(meta, dict):
        meta["last_synced_from_compose"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    _write_json_file(path, raw)
    return path


# One keyword per caller knob; the apply walks every workbook in one pass.
def apply_subscribers_to_paths(  # pylint: disable=too-many-arguments,too-many-locals
    layout: RepoLayout,
    cfg: ProjectConfig | None,
    paths: list[Path],
    bindings: SubscriberBindings | None,
    *,
    cli_override: SubscriberTriple | None = None,
    clear_results: bool = True,
    dry_run: bool = False,
    emit_json: bool = True,
) -> tuple[list[str], list[str]]:
    successes: list[str] = []
    skipped: list[str] = []
    for path in paths:
        name = path.name
        if len(paths) == 1 and cli_override is not None and cli_override.has_any():
            triple = cli_override
        elif bindings is not None:
            triple = bindings.for_workbook(name)
        else:
            print(f"WARNING: no subscriber binding for {name} (skip)", file=sys.stderr)
            skipped.append(name)
            continue
        if not triple.has_any():
            print(f"WARNING: empty subscriber binding for {name} (skip)", file=sys.stderr)
            skipped.append(name)
            continue
        if not dry_run:
            try:
                assert_sandbox_input_writable(layout, path)
            except SubscriberBindingsError as exc:
                print(f"WARNING: {exc}", file=sys.stderr)
                skipped.append(name)
                continue
        update_b = suite_update_b_for_workbook(cfg, path) if cfg is not None else False
        try:
            report = patch_workbook_subscriber(
                path,
                triple,
                update_b=update_b,
                clear_result_columns=clear_results,
                dry_run=dry_run,
            )
        except SubscriberBindingsError as exc:
            print(f"ERROR: {name}: {exc}", file=sys.stderr)
            skipped.append(name)
            continue
        successes.append(name)
        if emit_json:
            payload = {
                "workbook": report.workbook,
                "rows_patched": report.rows_patched,
                "update_b": report.update_b,
                "dry_run": report.dry_run,
                "sample_before": report.before,
                "sample_after": report.after,
            }
            print(json.dumps(payload, indent=2))
    return successes, skipped


@dataclass
class ComposeSubscriberStepResult:
    bindings_path: Path
    applied: bool
    synced: bool
    applied_workbooks: list[str]


# One keyword per compose option the step honors.
def after_compose_subscriber_step(  # pylint: disable=too-many-arguments,too-many-locals
    layout: RepoLayout,
    cfg: ProjectConfig,
    composed_paths: list[Path],
    *,
    bindings_path: Path,
    sync_bindings: bool,
    allow_apply: bool,
    persist_plan_on_apply: bool = True,
    sync_bindings_mode: str = "fill-empty",
) -> ComposeSubscriberStepResult:
    applied_workbooks: list[str] = []
    did_apply = False
    bindings: SubscriberBindings | None = None
    if bindings_path.is_file():
        try:
            bindings = load_subscriber_bindings(bindings_path)
        except SubscriberBindingsError as exc:
            print(f"WARNING: subscriber bindings: {exc}", file=sys.stderr)

    if allow_apply and bindings is not None and bindings_has_actionable(bindings) and composed_paths:
        successes, skipped = apply_subscribers_to_paths(
            layout,
            cfg,
            composed_paths,
            bindings,
            clear_results=False,
            dry_run=False,
            emit_json=False,
        )
        applied_workbooks = successes
        did_apply = bool(successes)
        if successes:
            print(
                f"NOTE: applied subscriber-bindings to {len(successes)} workbook(s)",
                file=sys.stderr,
            )
        if skipped:
            print(
                "NOTE: subscriber apply skipped: " + ", ".join(skipped),
                file=sys.stderr,
            )
        if persist_plan_on_apply and successes:
            try:
                plan_path = persist_subscribers_to_plan(
                    layout,
                    bindings,
                    workbook_basenames=set(successes),
                )
                print(f"NOTE: persisted subscriber to {plan_path}", file=sys.stderr)
            except SubscriberBindingsError as exc:
                print(f"WARNING: persist-plan: {exc}", file=sys.stderr)

    did_sync = False
    if sync_bindings and composed_paths:
        try:
            updates = {p.name: read_subscriber_from_workbook(p) for p in composed_paths}
            default_triple: SubscriberTriple | None = None
            if bindings is not None and bindings.default.has_any():
                default_triple = bindings.default
            sync_subscriber_bindings_file(
                bindings_path,
                updates,
                default_triple=default_triple,
                mode=sync_bindings_mode,
            )
            did_sync = True
            rel = bindings_path.relative_to(layout.repo_root).as_posix()
            print(f"NOTE: synced subscriber-bindings -> {rel}", file=sys.stderr)
        except SubscriberBindingsError as exc:
            print(f"WARNING: subscriber bindings sync: {exc}", file=sys.stderr)

    return ComposeSubscriberStepResult(
        bindings_path=bindings_path,
        applied=did_apply,
        synced=did_sync,
        applied_workbooks=applied_workbooks,
    )


def default_bindings_path(layout: RepoLayout) -> Path:
    return layout.workspace_design(SUBSCRIBER_BINDINGS_FILENAME)


def resolve_workbook_path(layout: RepoLayout, spec: str) -> Path:
    p = Path(spec)
    if p.is_file():
        return p.resolve()
    if p.is_absolute():
        raise FileNotFoundError(f"workbook not found: {spec}")
    name = p.name
    candidates = [
        layout.workspace_input(name),
        layout.workspace_root / "input" / name,
        layout.canonical_root / "input" / name,
        layout.repo_root / spec,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()
    raise FileNotFoundError(f"workbook not found: {spec}")


def assert_sandbox_input_writable(layout: RepoLayout, path: Path) -> None:
    resolved = path.resolve()
    allowed = (layout.workspace_root / "input").resolve()
    try:
        resolved.relative_to(allowed)
    except ValueError as exc:
        raise SubscriberBindingsError(
            f"refusing to write outside sandbox input: {resolved} (allowed under {allowed})"
        ) from exc


def suite_update_b_for_workbook(cfg: ProjectConfig, workbook_path: Path) -> bool:
    name = workbook_path.name
    for suite in cfg.suites:
        out = Path(suite.workbook_output)
        if out.name == name or str(out).replace("\\", "/").endswith(name):
            profile = cfg.resolve_profile(suite)
            return profile.get("b_from_subscriber_msisdn") is True
    return False


def _header_map(ws) -> dict[str, int]:
    row1 = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
    if not row1:
        raise SubscriberBindingsError("workbook has no header row")
    out: dict[str, int] = {}
    for idx, val in enumerate(row1):
        if val is None:
            continue
        key = str(val).strip()
        if key:
            out[key] = idx
    return out


# One pass over the Usages sheet; each column patch has its branch.
def patch_workbook_subscriber(  # pylint: disable=too-many-branches,too-many-locals,too-many-statements
    xlsx_path: Path,
    sub: SubscriberTriple,
    *,
    update_b: bool = False,
    clear_result_columns: bool = True,
    dry_run: bool = False,
) -> PatchReport:
    if not sub.has_any():
        raise SubscriberBindingsError("no subscriber fields to apply")
    wb = load_workbook(xlsx_path, read_only=False)
    ws = wb[DEFAULT_SHEET] if DEFAULT_SHEET in wb.sheetnames else wb.active
    headers = _header_map(ws)
    col_calling = headers.get("CALLING NUMBER")
    col_imsi = headers.get("IMSI")
    col_account = headers.get("ACCOUNT NUMBER")
    col_b = headers.get("B")
    if col_calling is None and col_imsi is None and col_account is None:
        raise SubscriberBindingsError(f"missing subscriber columns in {xlsx_path.name}")

    new_b: str | None = None
    if update_b and sub.calling_number and col_b is not None:
        new_b = normalize_b(sub.calling_number)

    rows_patched = 0
    sample_before: dict[str, str] = {}
    sample_after: dict[str, str] = {}
    sample_row: int | None = None

    for row_idx in range(2, ws.max_row + 1):
        if (
            ws.cell(row=row_idx, column=1).value in (None, "")
            and col_calling is not None
            and ws.cell(row=row_idx, column=col_calling + 1).value in (None, "")
            and col_imsi is not None
            and ws.cell(row=row_idx, column=col_imsi + 1).value in (None, "")
        ):
            # skip fully blank leading id rows only if entire row empty — check calling
            continue
        if sample_row is None:
            sample_row = row_idx
            for hdr in ("CALLING NUMBER", "IMSI", "ACCOUNT NUMBER", "B"):
                c = headers.get(hdr)
                if c is not None:
                    sample_before[hdr] = _cell_str(ws.cell(row=row_idx, column=c + 1).value)

        changed = False
        if sub.calling_number and col_calling is not None:
            if not dry_run:
                cell = ws.cell(row=row_idx, column=col_calling + 1, value=sub.calling_number)
                cell.number_format = "@"
            changed = True
        if sub.imsi and col_imsi is not None:
            if not dry_run:
                cell = ws.cell(row=row_idx, column=col_imsi + 1, value=sub.imsi)
                cell.number_format = "@"
            changed = True
        if sub.account_number and col_account is not None:
            if not dry_run:
                cell = ws.cell(row=row_idx, column=col_account + 1, value=sub.account_number)
                cell.number_format = "@"
            changed = True
        if new_b is not None and col_b is not None:
            if not dry_run:
                cell = ws.cell(row=row_idx, column=col_b + 1, value=new_b)
                cell.number_format = "@"
            changed = True
        if clear_result_columns:
            for hdr in RESULT_COLUMNS:
                c = headers.get(hdr)
                if c is not None and not dry_run:
                    ws.cell(row=row_idx, column=c + 1, value="")
            if any(headers.get(h) is not None for h in RESULT_COLUMNS):
                changed = True
        if changed:
            rows_patched += 1

    if sample_row is not None:
        for hdr in ("CALLING NUMBER", "IMSI", "ACCOUNT NUMBER", "B"):
            c = headers.get(hdr)
            if c is None:
                continue
            if hdr == "CALLING NUMBER" and sub.calling_number:
                sample_after[hdr] = sub.calling_number
            elif hdr == "IMSI" and sub.imsi:
                sample_after[hdr] = sub.imsi
            elif hdr == "ACCOUNT NUMBER" and sub.account_number:
                sample_after[hdr] = sub.account_number
            elif hdr == "B" and new_b is not None:
                sample_after[hdr] = new_b
            else:
                sample_after[hdr] = sample_before.get(hdr, "")

    if not dry_run:
        wb.save(xlsx_path)
    wb.close()

    return PatchReport(
        workbook=xlsx_path.name,
        rows_patched=rows_patched,
        update_b=bool(new_b is not None),
        dry_run=dry_run,
        sample_row=sample_row,
        before=sample_before,
        after=sample_after,
    )


def _cell_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and val == int(val):
        return str(int(val))
    return str(val).strip()


# One pass over the plan defaults and the bindings.
def persist_subscribers_to_plan(  # pylint: disable=too-many-branches,too-many-locals
    layout: RepoLayout,
    bindings: SubscriberBindings,
    *,
    workbook_basenames: set[str],
) -> Path:
    path = sandbox_config_path(layout)
    if not path.is_file():
        raise SubscriberBindingsError(f"sandbox plan missing for persist: {path}")
    raw = _read_json_file(path)
    wb_block = raw.setdefault("workbook", {})
    if not isinstance(wb_block, dict):
        wb_block = {}
        raw["workbook"] = wb_block
    defaults = wb_block.setdefault("subscriber_defaults", {})
    if bindings.default.calling_number:
        defaults["calling_number"] = bindings.default.calling_number
    if bindings.default.imsi:
        defaults["imsi"] = bindings.default.imsi
    if bindings.default.account_number:
        defaults["account_number"] = bindings.default.account_number

    er_profiles = raw.get("er_profiles") or {}
    if not isinstance(er_profiles, dict):
        er_profiles = {}
        raw["er_profiles"] = er_profiles

    for suite in raw.get("suites") or []:
        if not isinstance(suite, dict):
            continue
        wb = suite.get("workbook") or {}
        output = wb.get("output")
        if not isinstance(output, str):
            continue
        base = Path(output).name
        if base not in workbook_basenames:
            continue
        triple = bindings.for_workbook(base)
        if not triple.has_any():
            continue
        er_key = suite.get("er_profile")
        if not isinstance(er_key, str) or er_key not in er_profiles:
            continue
        prof = er_profiles[er_key]
        if not isinstance(prof, dict):
            continue
        sub = prof.setdefault("subscriber", {})
        if triple.calling_number:
            sub["msisdn"] = triple.calling_number
        if triple.imsi:
            sub["imsi"] = triple.imsi
        if triple.account_number:
            sub["account"] = triple.account_number

    _write_json_file(path, raw)
    return path


def try_read_config_for_b_flag(layout: RepoLayout) -> ProjectConfig | None:
    try:
        return read_config(layout, prefer="auto")
    except ProjectConfigError:
        return None


def bindings_triple_from_cli(
    calling_number: str | None,
    imsi: str | None,
    account_number: str | None,
) -> SubscriberTriple:
    return SubscriberTriple(
        calling_number=_opt_str(calling_number),
        imsi=_opt_str(imsi),
        account_number=_opt_str(account_number),
    )
