# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

from ddrs_compose.family_blueprint import write_suite_family_blueprints
from ddrs_compose.rate_plan_discover import DesignSuiteProposal


def test_writes_family_json_per_suite(tmp_path: Path) -> None:
    bulk = tmp_path / "bulk"
    proposal = DesignSuiteProposal(
        id="voice-roaming",
        bulk_folder="voice-roaming",
        variant="voice-roaming",
        kind="voice",
        mt=False,
        usage_types=["Roaming Voice"],
        event_type_names=["Roaming Voice"],
        design_filter={},
        workbook_name="roaming-voice.xlsx",
        er_profile_name="roaming_voice",
        er_profile_body={},
        composable=False,
        family_status="derived",
    )
    paths = write_suite_family_blueprints(bulk, [proposal], force=True)
    assert len(paths) == 1
    body = json.loads(paths[0].read_text(encoding="utf-8"))
    assert body["kind"] == "voice"
    assert body["variants"]["voice-roaming"]["usage_types"] == ["Roaming Voice"]
