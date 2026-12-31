# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.paths import WORKSPACE_TESTS_DDRS, RepoLayout


def test_promote_target(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    ws_file = layout.workspace_root / "input" / "book.xlsx"
    target = layout.promote_target(ws_file)
    assert target == layout.canonical_root / "input" / "book.xlsx"


def test_ensure_workspace_dirs(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    assert (tmp_path / WORKSPACE_TESTS_DDRS / "input").is_dir()
