"""Verify the test repository has DDRS runner artifacts."""

from __future__ import annotations

import sys
from pathlib import Path


def check_repo_root(
    repo_root: Path,
    *,
    require_canonical: bool = True,
    require_runner: bool = True,
) -> list[str]:
    """Return a list of error messages; empty means OK."""
    errors: list[str] = []
    root = repo_root.resolve()
    if not root.is_dir():
        return [f"not a directory: {root}"]
    if require_runner:
        pyz = root / "tools" / "ddrs" / "ddrs.pyz"
        if not pyz.is_file():
            errors.append(f"missing runner: {pyz} (copy ddrs.pyz into tools/ddrs/)")
    if require_canonical:
        canon = root / "tests-ddrs"
        if not canon.is_dir():
            errors.append(f"missing canonical bulk tree: {canon}")
        bulk = canon / "shared-ddrs" / "bulk"
        if canon.is_dir() and not bulk.is_dir():
            errors.append(f"missing bulk families: {bulk}")
    return errors


def apply_repo_gate(
    repo_root: Path,
    *,
    soft: bool = False,
    require_canonical: bool = True,
    require_runner: bool = True,
) -> list[str]:
    """Enforce or warn on repo gate checks. Returns warning messages when soft=True."""
    errors = check_repo_root(
        repo_root,
        require_canonical=require_canonical,
        require_runner=require_runner,
    )
    if not errors:
        return []
    if soft:
        for e in errors:
            print(f"WARNING: repo gate: {e}", file=sys.stderr)
        return errors
    raise SystemExit("DDRS compose repo gate failed:\n  - " + "\n  - ".join(errors))


def assert_repo_root(repo_root: Path, *, require_canonical: bool = True) -> None:
    apply_repo_gate(repo_root, soft=False, require_canonical=require_canonical)


def runner_available(repo_root: Path) -> bool:
    pyz = repo_root.resolve() / "tools" / "ddrs" / "ddrs.pyz"
    return pyz.is_file()
