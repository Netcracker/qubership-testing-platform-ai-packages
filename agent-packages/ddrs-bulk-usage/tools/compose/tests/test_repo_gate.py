from pathlib import Path

from ddrs_compose.repo_gate import check_repo_root


def test_missing_pyz(tmp_path: Path) -> None:
    errs = check_repo_root(tmp_path)
    assert any("ddrs.pyz" in e for e in errs)