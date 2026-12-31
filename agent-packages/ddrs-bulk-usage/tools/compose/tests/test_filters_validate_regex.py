# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
"""filters-validate must reject an invalid suite exclude_b_regex."""

import argparse
from pathlib import Path

from ddrs_compose.cli import cmd_filters_validate
from ddrs_compose.paths import WORKSPACE_TESTS_DDRS, RepoLayout


def _filters_md_with_regex(tmp_path: Path, pattern: str) -> Path:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    path = layout.workspace_design("bulk-rating-filters.md")
    path.write_text(
        f"""## Per suite overrides

### voice-domestic

- exclude_b_regex: {pattern}
""",
        encoding="utf-8",
    )
    return layout.repo_root


def _validate_args(repo: Path) -> argparse.Namespace:
    return argparse.Namespace(
        repo_root=str(repo),
        workspace_root=WORKSPACE_TESTS_DDRS,
        canonical_root="tests-ddrs",
        rate_plan="",
        event_catalog="",
        soft_repo_gate=True,
        no_canonical=True,
    )


def test_filters_validate_reports_invalid_regex(tmp_path: Path, capsys) -> None:
    repo = _filters_md_with_regex(tmp_path, "[")
    rc = cmd_filters_validate(_validate_args(repo))
    out = capsys.readouterr()
    assert rc == 2
    assert "invalid exclude_b_regex" in out.err
    assert "voice-domestic" in out.err


def test_filters_validate_accepts_valid_regex(tmp_path: Path, capsys) -> None:
    repo = _filters_md_with_regex(tmp_path, "[Xx]")
    rc = cmd_filters_validate(_validate_args(repo))
    out = capsys.readouterr()
    assert rc == 0
    assert "OK" in out.out
