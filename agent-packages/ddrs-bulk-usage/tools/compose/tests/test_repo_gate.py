from pathlib import Path

import pytest

from ddrs_compose.repo_gate import apply_repo_gate, check_repo_root


def test_missing_pyz(tmp_path: Path) -> None:
    errs = check_repo_root(tmp_path)
    assert any("ddrs.pyz" in e for e in errs)


def test_soft_gate_does_not_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    warnings = apply_repo_gate(tmp_path, soft=True, require_canonical=True)
    assert warnings
    captured = capsys.readouterr()
    assert "WARNING: repo gate:" in captured.err


def test_hard_gate_exits(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="DDRS compose repo gate failed"):
        apply_repo_gate(tmp_path, soft=False)


def test_no_canonical_skips_bulk_check(tmp_path: Path) -> None:
    pyz_dir = tmp_path / "tools" / "ddrs"
    pyz_dir.mkdir(parents=True)
    (pyz_dir / "ddrs.pyz").write_bytes(b"zip")
    errs = check_repo_root(tmp_path, require_canonical=False)
    assert errs == []


def test_check_repo_cli_soft_exit_zero(tmp_path: Path) -> None:
    import subprocess
    import sys

    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "ddrs_compose",
            "check-repo",
            "--repo-root",
            str(tmp_path),
            "--soft-repo-gate",
            "--no-canonical",
        ],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "WARNING:" in proc.stderr
