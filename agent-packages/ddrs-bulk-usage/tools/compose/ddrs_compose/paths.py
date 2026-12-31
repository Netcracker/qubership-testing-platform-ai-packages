# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Repository layout: canonical tests-ddrs vs agent workspace sandbox."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

AGENT_ROOT = "ddrs-bulk-usage"
SANDBOX_ROOT = AGENT_ROOT
WORKSPACE_TESTS_DDRS = f"{AGENT_ROOT}/tests-ddrs"
TEMP_ROOT = f"{AGENT_ROOT}/temp"
CANONICAL_TESTS_DDRS = "tests-ddrs"

WORKSPACE_SUBDIRS = (
    "design",
    "design/sources",
    "design/diff-reports",
    "input",
    "shared-ddrs/bulk",
)


@dataclass(frozen=True)
class RepoLayout:
    repo_root: Path
    workspace_root: Path
    canonical_root: Path
    sandbox_root: Path
    temp_root: Path

    @classmethod
    def from_repo(
        cls,
        repo_root: Path,
        workspace_rel: str = WORKSPACE_TESTS_DDRS,
        canonical_rel: str = CANONICAL_TESTS_DDRS,
    ) -> RepoLayout:
        root = repo_root.resolve()
        sandbox = root / SANDBOX_ROOT
        return cls(
            repo_root=root,
            workspace_root=(root / workspace_rel).resolve(),
            canonical_root=(root / canonical_rel).resolve(),
            sandbox_root=sandbox.resolve(),
            temp_root=(root / TEMP_ROOT).resolve(),
        )

    def ensure_workspace_dirs(self) -> None:
        self.sandbox_root.mkdir(parents=True, exist_ok=True)
        for sub in WORKSPACE_SUBDIRS:
            (self.workspace_root / sub).mkdir(parents=True, exist_ok=True)
        self.temp_root.mkdir(parents=True, exist_ok=True)

    def workspace_input(self, filename: str) -> Path:
        return self.workspace_root / "input" / filename

    def workspace_design(self, *parts: str) -> Path:
        return self.workspace_root.joinpath("design", *parts)

    def promote_target(self, workspace_path: Path) -> Path:
        """Map a path under workspace_root to the same relative path under canonical_root."""
        rel = workspace_path.resolve().relative_to(self.workspace_root.resolve())
        return self.canonical_root / rel
