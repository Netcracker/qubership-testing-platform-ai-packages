"""Verify the test repository has DDRS runner artifacts."""

from __future__ import annotations

from pathlib import Path


def check_repo_root(repo_root: Path, *, require_canonical: bool = True) -> list[str]:
    """Return a list of error messages; empty means OK."""
    errors: list[str] = []
    root = repo_root.resolve()
    if not root.is_dir():
        return [f"not a directory: {root}"]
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


def assert_repo_root(repo_root: Path, *, require_canonical: bool = True) -> None:
    errors = check_repo_root(repo_root, require_canonical=require_canonical)
    if errors:
        raise SystemExit("DDRS compose repo gate failed:\n  - " + "\n  - ".join(errors))