# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.discover import build_draft, discover_to_sandbox
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import project_config_path, sandbox_config_path


def _prepare_canonical_family(repo_root: Path, folder: str, body: dict) -> None:
    bulk_dir = repo_root / "tests-ddrs" / "shared-ddrs" / "bulk" / folder
    bulk_dir.mkdir(parents=True, exist_ok=True)
    (bulk_dir / "family.json").write_text(json.dumps(body), encoding="utf-8")


def test_discovery_family_first_produces_suite(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    _prepare_canonical_family(
        tmp_path,
        "voice-international",
        {
            "kind": "voice",
            "mt": False,
            "variants": {
                "voice-international": {
                    "usage_types": ["International Voice"],
                    "values": {},
                }
            },
        },
    )
    payload, report = build_draft(layout)
    suites = payload["suites"]
    assert len(suites) == 1
    assert suites[0]["id"] == "voice-international"
    assert suites[0]["bulk"]["usage_types"] == ["International Voice"]
    assert suites[0]["er_profile"] == "international_voice"
    assert "international_voice" in payload["er_profiles"]
    assert not report.pending_profile_suites


def test_discovery_marks_unknown_family_as_tbd(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    _prepare_canonical_family(
        tmp_path,
        "new-family",
        {
            "kind": "data",
            "mt": False,
            "variants": {"new-family": {"usage_types": ["New Data"], "values": {}}},
        },
    )
    payload, report = build_draft(layout)
    assert "new-family" in report.pending_profile_suites
    assert payload["suites"][0]["er_profile"] == "TBD"


def test_discovery_does_not_touch_project_config(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    _prepare_canonical_family(
        tmp_path,
        "voice-international",
        {
            "kind": "voice",
            "mt": False,
            "variants": {
                "voice-international": {
                    "usage_types": ["International Voice"],
                    "values": {},
                }
            },
        },
    )
    project_path = project_config_path(layout)
    project_path.write_text(json.dumps({"version": 1, "sentinel": True}), encoding="utf-8")
    mtime_before = project_path.stat().st_mtime
    _payload, report = build_draft(layout)
    assert project_path.stat().st_mtime == mtime_before
    assert project_path.read_text(encoding="utf-8").find("sentinel") >= 0
    assert report.existing_project_config is not None


def _minimal_design_rate_plan(path: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    wb.create_sheet("Eventclass").append(["Event class name", "d", "c", "t"])
    wb["Eventclass"].append(["MO Roaming", None, None, None])
    re = wb.create_sheet("RatingElement")
    re.append(["Cost band"] + [""] * 17 + ["Rate plan"])
    re.append(["x"] + ["MO Roaming"] + [""] * 16 + ["Roaming Voice Charges"])
    wb.save(path)


def test_no_auto_qa_catalog_beside_rate_plan(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    design_dir = tmp_path / "design"
    design_dir.mkdir()
    rate = design_dir / "Rate_plan_Configuration.xlsx"
    _minimal_design_rate_plan(rate)
    qa = design_dir / "Rating catalog TC's.xlsx"
    wb2 = Workbook()
    wb2.save(qa)
    report = discover_to_sandbox(layout, rate_plan=rate, force=True)
    draft = json.loads(sandbox_config_path(layout).read_text(encoding="utf-8"))
    roaming_family = layout.workspace_root / "shared-ddrs" / "bulk" / "voice-roaming" / "family.json"
    assert roaming_family.is_file()
    fam = json.loads(roaming_family.read_text(encoding="utf-8"))
    assert fam["variants"]["voice-roaming"]["usage_types"] == ["Roaming Voice"]
    assert "qa_catalog_workbook" not in draft.get("design_sources", {})
    roaming = next(s for s in draft["suites"] if s["id"] == "voice-roaming")
    assert roaming["er_profile"] == "roaming_voice"
    assert "roaming_voice" in draft.get("er_profiles", {})
    assert roaming["er_profile"] in draft["er_profiles"]
    assert draft["er_profiles"]["roaming_voice"].get("type") == "rate-plan-rating-band-v1"
    assert draft["er_profiles"]["roaming_voice"].get("composable") is True
    assert "voice-roaming" in report.composable_suites
