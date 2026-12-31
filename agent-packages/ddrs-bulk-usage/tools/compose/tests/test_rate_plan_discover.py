# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.paths import RepoLayout
from ddrs_compose.rate_plan_discover import (
    load_rate_plan_summary,
    propose_suites_from_design,
)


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


def test_propose_multiple_suites_from_rate_plan(tmp_path: Path) -> None:
    RepoLayout.from_repo(tmp_path)
    rate = tmp_path / "Rate_plan_Configuration.xlsx"
    _write_sample_rate_plan(rate)
    proposals, summary, events = propose_suites_from_design(rate)
    assert summary.has_non_roaming_voice
    assert summary.has_roaming_voice
    assert summary.has_sms
    ids = {p.id for p in proposals}
    assert "voice-international" in ids
    assert "voice-roaming" in ids
    assert "sms" in ids
    assert events
    intl = next(p for p in proposals if p.id == "voice-international")
    assert intl.composable is True
    roam = next(p for p in proposals if p.id == "voice-roaming")
    assert roam.composable is True
    assert roam.er_profile_body["type"] == "rate-plan-rating-band-v1"
    assert roam.er_profile_name == "roaming_voice"
    # B column contract: MO roaming / SMS write subscriber MSISDN into B so
    # the runner's `B must be digits` check passes.
    assert roam.er_profile_body["b_empty"] is False
    assert roam.er_profile_body["b_from_subscriber_msisdn"] is True
    sms = next(p for p in proposals if p.id == "sms")
    assert sms.er_profile_body["b_empty"] is False
    assert sms.er_profile_body["b_from_subscriber_msisdn"] is True


def test_load_summary_flags(tmp_path: Path) -> None:
    rate = tmp_path / "rp.xlsx"
    _write_sample_rate_plan(rate)
    s = load_rate_plan_summary(rate)
    assert "MO Usage" in s.event_classes
    assert s.has_intl_cost_groups
