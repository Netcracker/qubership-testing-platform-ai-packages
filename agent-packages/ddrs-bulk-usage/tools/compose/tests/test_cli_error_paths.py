# The test names carry the case descriptions; pytest prints them in every report.
# The fixture blocks repeat the same workbook setup; the shared fixture module is follow-up work.
# pylint: disable=missing-function-docstring,missing-module-docstring,duplicate-code
"""CLI paths that must exit with a readable message instead of a raw traceback."""

import argparse
import json
from pathlib import Path

import pytest

from ddrs_compose.cli import (
    cmd_apply_compiled,
    cmd_apply_subscribers,
    cmd_family_propose,
    cmd_workbook_diff,
)
from ddrs_compose.paths import WORKSPACE_TESTS_DDRS, RepoLayout


def _layout_with_config(tmp_path: Path) -> RepoLayout:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    cfg_path = layout.workspace_design("ddrs-project.json")
    cfg_path.write_text(
        json.dumps(
            {
                "version": 1,
                "suites": [
                    {
                        "id": "s1",
                        "er_profile": "intl_voice",
                        "workbook": {"output": "ddrs-bulk-usage/tests-ddrs/input/book.xlsx"},
                    }
                ],
                "er_profiles": {"intl_voice": {"type": "intl_voice", "subscriber": {}}},
            }
        ),
        encoding="utf-8",
    )
    return layout


def _common_args(layout: RepoLayout) -> dict[str, object]:
    return {
        "repo_root": str(layout.repo_root),
        "workspace_root": WORKSPACE_TESTS_DDRS,
        "canonical_root": "tests-ddrs",
    }


def _apply_args(layout: RepoLayout, suite: str) -> argparse.Namespace:
    return argparse.Namespace(
        **_common_args(layout),
        bindings_file="",
        suite=[suite],
        workbook=[],
        apply_all=False,
        calling_number="",
        imsi="",
        account_number="",
        dry_run=False,
        no_clear_results=True,
        persist_plan=False,
        update_b=None,
    )


def test_apply_subscribers_unknown_suite_exits_with_text(tmp_path: Path) -> None:
    layout = _layout_with_config(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        cmd_apply_subscribers(_apply_args(layout, "no-such"))
    assert "suite not found: 'no-such'" in str(excinfo.value)


def test_workbook_diff_missing_rate_plan_exits_with_text(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    args = argparse.Namespace(
        **_common_args(layout),
        existing="",
        rate_plan=str(layout.canonical_root / "missing.xlsx"),
    )
    with pytest.raises(SystemExit) as excinfo:
        cmd_workbook_diff(args)
    assert "workbook-diff failed" in str(excinfo.value)


def test_apply_compiled_missing_section_exits_with_text(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    filters = layout.workspace_design("bulk-rating-filters.md")
    filters.write_text("## Compose policy\n\nrequire_filters: false\n", encoding="utf-8")
    json_file = tmp_path / "patch.json"
    json_file.write_text(json.dumps({"er_preset": "intl_voice_pulse_60_divisor_30"}), encoding="utf-8")
    args = argparse.Namespace(
        **_common_args(layout),
        json_file=str(json_file),
        suite="voice-intl",
    )
    with pytest.raises(SystemExit) as excinfo:
        cmd_apply_compiled(args)
    assert "apply-compiled failed for voice-intl" in str(excinfo.value)
    assert "Per suite overrides section not found" in str(excinfo.value)


def test_family_propose_bad_family_json_exits_with_text(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    broken = layout.canonical_root / "shared-ddrs" / "bulk" / "data"
    broken.mkdir(parents=True)
    (broken / "family.json").write_text("{not json", encoding="utf-8")
    args = argparse.Namespace(
        **_common_args(layout),
        event_catalog="",
        write_skeletons=False,
    )
    with pytest.raises(SystemExit) as excinfo:
        cmd_family_propose(args)
    assert "invalid family.json" in str(excinfo.value)
