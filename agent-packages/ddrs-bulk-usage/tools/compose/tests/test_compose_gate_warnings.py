# The test names carry the case descriptions; pytest prints them in every report.
# The fixture blocks repeat the same workbook setup; the shared fixture module is follow-up work.
# pylint: disable=missing-function-docstring,missing-module-docstring,duplicate-code
"""Warnings when the row-confirmation gate or shorten cannot act on a suite."""

import json
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.cli import run_compose_suites
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import ProjectConfig, parse_config


def _write_sample_rate_plan(path: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    ec = wb.create_sheet("Eventclass")
    ec.append(
        [
            "Event class name",
            "Event class description",
            "Rating Catalogue",
            "Rating Plan type",
        ]
    )
    ec.append(["MO Usage", None, "MNO", "Prepaid"])
    ec.append(["MO Roaming", "MO", "MNO", "Roaming"])
    ec.append(["Roaming Data", None, "MNO", "Roaming"])
    re = wb.create_sheet("RatingElement")
    re.append(["Cost band"] + [""] * 17 + ["Rate plan"])
    re.append(["home"] + ["MO Usage"] + [""] * 16 + ["Voice Charges"])
    re.append(["roam"] + ["MO Roaming"] + [""] * 16 + ["Roaming Voice Charges"])
    re.append(["rd"] + ["Roaming Data"] + [""] * 16 + ["Roaming Data Charges"])
    re.append(["sms"] + ["MO Usage"] + [""] * 16 + ["SMS Charges"])
    cc = wb.create_sheet("Costcode")
    cc.append(
        [
            "Costcode name",
            "Costcode",
            "Start date",
            "End date",
            "desc",
            "Cost group",
            "band",
            "cat",
            "Banding model",
        ]
    )
    cc.append(
        [
            "pk",
            "92",
            None,
            None,
            "",
            "Pakistan",
            "x",
            "MNO",
            "Non-Roaming Banding model",
        ]
    )
    wb.save(path)


def _config_with_suite(
    layout: RepoLayout,
    rate_plan: Path,
    suite_id: str,
    er_profile: dict,
) -> ProjectConfig:
    cfg_path = layout.workspace_design("ddrs-project.json")
    cfg_path.write_text(
        json.dumps(
            {
                "version": 1,
                "design_sources": {"rate_plan_workbook": str(rate_plan.resolve())},
                "suites": [
                    {
                        "id": suite_id,
                        "er_profile": "er",
                        "workbook": {"output": "ddrs-bulk-usage/tests-ddrs/input/out.xlsx"},
                    }
                ],
                "er_profiles": {"er": er_profile},
                "workbook": {"b_from_subscriber_msisdn": False},
            }
        ),
        encoding="utf-8",
    )
    return parse_config(
        json.loads(cfg_path.read_text(encoding="utf-8")),
        source_path=cfg_path,
        source_kind="sandbox-draft",
        layout=layout,
    )


def test_row_confirmation_gate_warns_when_estimate_is_impossible(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    rate_plan = layout.workspace_design("Rate_plan_Configuration.xlsx")
    _write_sample_rate_plan(rate_plan)
    cfg = _config_with_suite(
        layout,
        rate_plan,
        "catalog-section",
        {"type": "qa-catalog-section"},
    )
    run_compose_suites(
        layout,
        cfg,
        use_template=False,
        only=None,
        exclude=None,
        composable_only=False,
        strict=False,
        report_only=True,
        verbose=False,
        row_selection=None,
        approve_scope=True,
        i_know_no_filters=True,
    )
    err = capsys.readouterr().err
    assert "WARNING: cannot estimate rows for suite catalog-section (qa-catalog-section)" in err
    assert "the row confirmation gate does not cover it" in err


def test_shorten_warns_when_strategy_ignores_case_selection(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    rate_plan = layout.workspace_design("Rate_plan_Configuration.xlsx")
    _write_sample_rate_plan(rate_plan)
    cfg = _config_with_suite(
        layout,
        rate_plan,
        "matrix-suite",
        {"type": "matrix-fill"},
    )
    run_compose_suites(
        layout,
        cfg,
        use_template=False,
        only=None,
        exclude=None,
        composable_only=False,
        strict=False,
        report_only=False,
        verbose=False,
        row_selection="shorten",
        approve_scope=True,
        i_know_no_filters=True,
    )
    err = capsys.readouterr().err
    assert "WARNING: shorten has no effect for suite matrix-suite (strategy matrix-fill" in err
    assert "ignores case_selection" in err


def test_rate_plan_suite_estimate_leaves_no_gate_warning(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    rate_plan = layout.workspace_design("Rate_plan_Configuration.xlsx")
    _write_sample_rate_plan(rate_plan)
    cfg = _config_with_suite(
        layout,
        rate_plan,
        "voice-international",
        {"type": "rate-plan-intl-voice-pulse-v1"},
    )
    run_compose_suites(
        layout,
        cfg,
        use_template=False,
        only=None,
        exclude=None,
        composable_only=False,
        strict=False,
        report_only=True,
        verbose=False,
        row_selection=None,
        approve_scope=True,
        i_know_no_filters=True,
    )
    err = capsys.readouterr().err
    assert "cannot estimate rows" not in err
    assert "shorten has no effect" not in err


def test_shorten_on_case_selection_strategy_prints_no_warning(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    rate_plan = layout.workspace_design("Rate_plan_Configuration.xlsx")
    _write_sample_rate_plan(rate_plan)
    cfg = _config_with_suite(
        layout,
        rate_plan,
        "voice-international",
        {"type": "rate-plan-intl-voice-pulse-v1"},
    )
    run_compose_suites(
        layout,
        cfg,
        use_template=False,
        only=None,
        exclude=None,
        composable_only=False,
        strict=False,
        report_only=False,
        verbose=False,
        row_selection="shorten",
        approve_scope=True,
        i_know_no_filters=True,
    )
    err = capsys.readouterr().err
    assert "shorten has no effect" not in err
