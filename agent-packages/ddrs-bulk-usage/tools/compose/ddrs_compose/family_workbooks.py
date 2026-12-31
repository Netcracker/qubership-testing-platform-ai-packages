# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Utilities for discovery over canonical bulk families.

The package no longer hardcodes which family becomes which xlsx. Both the suite
list and `workbook.output` live in `ddrs-project.json` (project or sandbox
draft). This module only inspects the on-disk layout so discovery can seed the
draft.
"""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ddrs_compose.paths import RepoLayout

# Design discovery uses split data folders; canonical runner tpl may still live under `data/`.
_CANONICAL_RUNNER_ALIASES: dict[str, str] = {
    "data-domestic": "data",
    "data-roaming": "data",
}


def _fill_missing_tree(src: Path, dst: Path, *, skip: frozenset[str] = frozenset()) -> None:
    """Copy files from `src` into `dst`, filling only what is missing.

    Existing files under `dst` are kept: adapted sandbox templates survive a
    repeated sync. Nothing is deleted.
    """
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if item.name in skip:
            continue
        target = dst / item.name
        if item.is_file():
            if not target.exists():
                shutil.copy2(item, target)
        elif item.is_dir():
            _fill_missing_tree(item, target)


def _copy_family_runner_assets(src_family: Path, dst_family: Path) -> None:
    _fill_missing_tree(src_family, dst_family, skip={"family.json"})


@dataclass
class CanonicalFamily:
    folder: str
    kind: str
    mt: bool
    path: Path
    variants: dict[str, dict[str, Any]]

    def usage_types(self) -> list[str]:
        out: list[str] = []
        for variant in self.variants.values():
            for ut in variant.get("usage_types", []) or []:
                if isinstance(ut, str) and ut not in out:
                    out.append(ut)
        return out


def list_canonical_families(layout: RepoLayout) -> list[CanonicalFamily]:
    """Return canonical bulk families with parsed `family.json` bodies.

    Reads `tests-ddrs/shared-ddrs/bulk/*/family.json` only. Does not touch the
    sandbox copy — discovery should pass `layout.canonical_root` through here.
    """
    bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    if not bulk.is_dir():
        return []
    out: list[CanonicalFamily] = []
    for child in sorted(bulk.iterdir()):
        if not child.is_dir():
            continue
        fj = child / "family.json"
        if not fj.is_file():
            continue
        try:
            body = json.loads(fj.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        variants = body.get("variants") or {}
        if not isinstance(variants, dict):
            variants = {}
        out.append(
            CanonicalFamily(
                folder=child.name,
                kind=str(body.get("kind") or ""),
                mt=bool(body.get("mt", False)),
                path=fj,
                variants=variants,
            )
        )
    return out


def sync_shared_ddrs_to_workspace(layout: RepoLayout) -> None:
    """Fill the sandbox `shared-ddrs` with missing canonical files (sandbox-only validate).

    Writes **only** under the sandbox; never touches `tests-ddrs/`. Existing
    sandbox files are kept (an adapted file survives a repeated discover);
    only missing files are added. Prefer `merge_canonical_runner_assets` after
    design discovery so blueprint `family.json` files are not replaced.
    """
    src = layout.canonical_root / "shared-ddrs"
    dst = layout.workspace_root / "shared-ddrs"
    if not src.is_dir():
        return
    had_files = dst.is_dir() and any(dst.rglob("*"))
    _fill_missing_tree(src, dst)
    if had_files:
        print(
            "NOTE: sandbox shared-ddrs already contained files; "
            "kept as-is (only missing canonical files were added)",
            file=sys.stderr,
        )


def merge_canonical_runner_assets(layout: RepoLayout) -> None:
    """Fill missing Seagull tpl/xml from canonical bulk families into the sandbox.

    Existing sandbox files are kept (only missing files are added), so an
    adapted template survives a repeated merge; sandbox `family.json` is never
    touched.
    """
    src_shared = layout.canonical_root / "shared-ddrs"
    if not src_shared.is_dir():
        return
    dst_shared = layout.workspace_root / "shared-ddrs"
    dst_shared.mkdir(parents=True, exist_ok=True)
    for name in ("ddrs-profile.json",):
        src_file = src_shared / name
        dst_file = dst_shared / name
        if src_file.is_file() and not dst_file.is_file():
            shutil.copy2(src_file, dst_file)
    src_bulk = src_shared / "bulk"
    if not src_bulk.is_dir():
        return
    dst_bulk = dst_shared / "bulk"
    dst_bulk.mkdir(parents=True, exist_ok=True)
    for src_family in sorted(src_bulk.iterdir()):
        if not src_family.is_dir():
            continue
        _copy_family_runner_assets(src_family, dst_bulk / src_family.name)

    for dst_name, src_name in _CANONICAL_RUNNER_ALIASES.items():
        dst_family = dst_bulk / dst_name
        src_family = src_bulk / src_name
        if not dst_family.is_dir() or not src_family.is_dir():
            continue
        _copy_family_runner_assets(src_family, dst_family)

    src_dict = src_bulk / "dictionary.xml"
    if src_dict.is_file():
        dst_dict = dst_bulk / "dictionary.xml"
        if not dst_dict.is_file():
            shutil.copy2(src_dict, dst_dict)


def _canonical_bulk_folder(sandbox_folder: str) -> str:
    return _CANONICAL_RUNNER_ALIASES.get(sandbox_folder, sandbox_folder)


def _load_family_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return body if isinstance(body, dict) else None


def _variant_values(spec: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(spec, dict):
        return {}
    values = spec.get("values")
    if not isinstance(values, dict):
        return {}
    return {k: v for k, v in values.items() if v is not None and v != ""}


def _pick_canonical_variant(
    canon_variants: dict[str, Any],
    *,
    sandbox_variant: str,
    sandbox_usage_types: list[str],
) -> dict[str, Any] | None:
    if sandbox_variant in canon_variants and isinstance(canon_variants[sandbox_variant], dict):
        return canon_variants[sandbox_variant]
    sandbox_set = {u for u in sandbox_usage_types if isinstance(u, str)}
    best: dict[str, Any] | None = None
    best_overlap = 0
    for spec in canon_variants.values():
        if not isinstance(spec, dict):
            continue
        if not _variant_values(spec):
            continue
        canon_ut = spec.get("usage_types") or []
        overlap = len(sandbox_set & {u for u in canon_ut if isinstance(u, str)})
        if overlap > best_overlap:
            best_overlap = overlap
            best = spec
    if best is not None:
        return best
    for spec in canon_variants.values():
        if isinstance(spec, dict) and _variant_values(spec):
            return spec
    return None


def _union_usage_types(design: list[Any], canonical: list[Any]) -> list[str]:
    out: list[str] = []
    for ut in design:
        if isinstance(ut, str) and ut.strip() and ut not in out:
            out.append(ut)
    for ut in canonical:
        if isinstance(ut, str) and ut.strip() and ut not in out:
            out.append(ut)
    return out


# One pass over the canonical variants and their values.
def merge_canonical_family_values(layout: RepoLayout) -> list[str]:  # pylint: disable=too-many-branches,too-many-locals
    """Fill empty sandbox `variants[*].values` from canonical `tests-ddrs` (brownfield).

      Design-first blueprints keep rate-plan `usage_types`; OCS constants (MSC_NUMBER, …)
    only exist in canonical or after adapt-template.
    """
    src_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    dst_bulk = layout.workspace_root / "shared-ddrs" / "bulk"
    if not src_bulk.is_dir() or not dst_bulk.is_dir():
        return []
    merged: list[str] = []
    for dst_family in sorted(dst_bulk.iterdir()):
        if not dst_family.is_dir():
            continue
        dst_path = dst_family / "family.json"
        sandbox = _load_family_json(dst_path)
        if sandbox is None:
            continue
        canon_folder = src_bulk / _canonical_bulk_folder(dst_family.name)
        canonical = _load_family_json(canon_folder / "family.json")
        if canonical is None:
            continue
        canon_variants = canonical.get("variants") or {}
        if not isinstance(canon_variants, dict):
            continue
        sandbox_variants = sandbox.get("variants") or {}
        if not isinstance(sandbox_variants, dict):
            continue
        changed = False
        for var_name, var_body in sandbox_variants.items():
            if not isinstance(var_body, dict):
                continue
            if _variant_values(var_body):
                continue
            canon_spec = _pick_canonical_variant(
                canon_variants,
                sandbox_variant=var_name,
                sandbox_usage_types=list(var_body.get("usage_types") or []),
            )
            if canon_spec is None:
                continue
            canon_values = _variant_values(canon_spec)
            if not canon_values:
                continue
            var_body["values"] = dict(canon_values)
            design_uts = list(var_body.get("usage_types") or [])
            canon_uts = list(canon_spec.get("usage_types") or [])
            var_body["usage_types"] = _union_usage_types(design_uts, canon_uts)
            changed = True
        if changed:
            dst_path.write_text(json.dumps(sandbox, indent=2) + "\n", encoding="utf-8")
            merged.append(dst_family.name)
    return merged


def prepare_sandbox_runner_contract(layout: RepoLayout) -> list[str]:
    """Fill missing canonical Seagull tpl into the sandbox and merge OCS `family.json` values."""
    merge_canonical_runner_assets(layout)
    return merge_canonical_family_values(layout)
