# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

import pytest

from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import (
    ProjectConfigError,
    parse_config,
    read_config,
    sandbox_config_path,
    write_sandbox_draft,
)


def _layout(repo_root: Path) -> RepoLayout:
    layout = RepoLayout.from_repo(repo_root)
    layout.ensure_workspace_dirs()
    (repo_root / "tests-ddrs").mkdir(exist_ok=True)
    return layout


def _valid_payload(
    output: str = "ddrs-bulk-usage/tests-ddrs/input/international-voice.xlsx",
) -> dict:
    return {
        "version": 1,
        "design_sources": {"rate_plan_workbook": "input/rate.xlsx"},
        "suites": [
            {
                "id": "voice-intl",
                "er_profile": "international_voice",
                "workbook": {"output": output},
            }
        ],
        "er_profiles": {
            "international_voice": {
                "type": "rate-plan-intl-voice-pulse-v1",
                "rate_plan_workbook": "$design_sources.rate_plan_workbook",
            }
        },
    }


def test_valid_config_parses(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    cfg = parse_config(
        _valid_payload(),
        source_path=tmp_path / "ddrs-project.json",
        source_kind="project",
        layout=layout,
    )
    assert cfg.version == 1
    assert cfg.suites[0].id == "voice-intl"
    resolved = cfg.resolve_profile(cfg.suites[0])
    assert resolved["rate_plan_workbook"] == "input/rate.xlsx"


def test_output_outside_sandbox_is_rejected(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    payload = _valid_payload(output="tests-ddrs/input/intl.xlsx")
    with pytest.raises(ProjectConfigError):
        parse_config(
            payload,
            source_path=tmp_path / "x.json",
            source_kind="project",
            layout=layout,
        )


def test_duplicate_suite_id_rejected(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    payload = _valid_payload()
    payload["suites"].append(dict(payload["suites"][0]))
    with pytest.raises(ProjectConfigError):
        parse_config(
            payload,
            source_path=tmp_path / "x.json",
            source_kind="project",
            layout=layout,
        )


def test_read_config_prefers_sandbox_over_project(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    project_payload = _valid_payload()
    project_payload["design_sources"] = {"design_tag": "promoted"}
    project_path = tmp_path / "tests-ddrs" / "ddrs-project.json"
    project_path.write_text(json.dumps(project_payload), encoding="utf-8")
    sandbox_payload = _valid_payload()
    sandbox_payload["design_sources"] = {"design_tag": "from-discover"}
    write_sandbox_draft(layout, sandbox_payload, force=True)
    cfg = read_config(layout)
    assert cfg.source_kind == "sandbox-draft"
    assert cfg.design_sources.get("design_tag") == "from-discover"


def test_read_config_falls_back_to_sandbox(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    write_sandbox_draft(layout, _valid_payload(), force=True)
    cfg = read_config(layout)
    assert cfg.source_kind == "sandbox-draft"


def test_read_config_errors_when_absent(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    with pytest.raises(ProjectConfigError):
        read_config(layout)


def test_write_sandbox_draft_refuses_overwrite(tmp_path: Path) -> None:
    layout = _layout(tmp_path)
    write_sandbox_draft(layout, _valid_payload())
    assert sandbox_config_path(layout).is_file()
    with pytest.raises(ProjectConfigError):
        write_sandbox_draft(layout, _valid_payload())
    write_sandbox_draft(layout, _valid_payload(), force=True)
