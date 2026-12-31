# The test names carry the case descriptions; pytest prints them in every report.
# The fixture blocks repeat the same workbook setup; the shared fixture module is follow-up work.
# pylint: disable=missing-function-docstring,missing-module-docstring,duplicate-code
"""Tests for rate-plan compose row builders (B column contract)."""

from pathlib import Path

import pytest
from openpyxl import Workbook

from ddrs_compose.er_rate_plan_common import HEADERS, normalize_b
from ddrs_compose.er_rate_plan_compose import (
    CostcodePulseParams,
    RatingBandParams,
    build_costcode_pulse_rows,
    build_rating_band_rows,
)

B_COL = HEADERS.index("B")
A_COL = HEADERS.index("A")


# ---------------------------------------------------------------------------
# normalize_b
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, ""),
        ("", ""),
        ("  ", ""),
        ("1100", "1100"),
        ("+1100", "1100"),
        ("+112", "112"),
        ("MARM3", ""),
        ("MACCT", ""),
        ("++11", ""),  # second '+' leaves non-digit remainder
        ("12A", ""),
        (1100, "1100"),
    ],
)
def test_normalize_b_rules(value, expected):
    assert normalize_b(value) == expected


# ---------------------------------------------------------------------------
# build_costcode_pulse_rows: fre-numbers style (b_use_costcode=True)
# ---------------------------------------------------------------------------


def _write_costcode_workbook(path: Path, codes: list[tuple[str, str]]) -> None:
    """Minimal rate plan with Costcode + RatingElement for 'Voice Charges' /
    'MO Usage' so compose keeps at least one valid rate per band."""
    wb = Workbook()
    wb.remove(wb.active)

    cc = wb.create_sheet("Costcode")
    cc.append(
        [
            "Costcode name",
            "Costcode",
            "Start date",
            "End date",
            "desc",
            "Cost group",
            "Cost band",
            "cat",
            "Banding model",
        ]
    )
    for code, band in codes:
        cc.append(
            [
                "n",
                code,
                None,
                None,
                "",
                "Free Serv number",
                band,
                "MNO",
                "Non-Roaming Banding model",
            ]
        )

    re = wb.create_sheet("RatingElement")
    re.append(["Band"] + [""] * 17 + ["Rate plan"])
    bands_seen: set[str] = set()
    for _, band in codes:
        if band in bands_seen:
            continue
        bands_seen.add(band)
        row = [band] + ["MO Usage"] + [""] * 16 + ["Voice Charges"]
        row[7] = "0.30"  # rate in column 7
        re.append(row)

    cr = wb.create_sheet("Costingrules")
    cr.append(["Name"] + [""] * 4 + ["Scale"])
    cr.append(["Voice National - Pulse 60", "", "", "", "", 60])

    wb.save(path)


def test_costcode_pulse_strips_plus_prefix(tmp_path: Path) -> None:
    rp = tmp_path / "rp.xlsx"
    _write_costcode_workbook(rp, [("+1100", "band-a"), ("800", "band-b")])
    params = CostcodePulseParams(
        usage_type="Voice",
        event_type="voice-mo",
        banding_model_contains="non-roaming",
        cost_groups=("Free Serv number",),
    )
    rows = build_costcode_pulse_rows(rp, params)
    body = rows[1:]
    b_values = sorted(r[B_COL] for r in body)
    assert b_values == ["1100", "800"]


def test_costcode_pulse_drops_nondigit_codes(tmp_path: Path) -> None:
    rp = tmp_path / "rp.xlsx"
    _write_costcode_workbook(
        rp,
        [
            ("+1100", "band-a"),
            ("MARM3", "band-c"),  # letters → must be dropped
            ("800", "band-b"),
        ],
    )
    params = CostcodePulseParams(
        usage_type="Voice",
        event_type="voice-mo",
        banding_model_contains="non-roaming",
        cost_groups=("Free Serv number",),
    )
    rows = build_costcode_pulse_rows(rp, params)
    body = rows[1:]
    assert len(body) == 2
    assert all(r[B_COL].isdigit() for r in body)


# ---------------------------------------------------------------------------
# build_rating_band_rows: roaming / sms style (b_from_subscriber_msisdn)
# ---------------------------------------------------------------------------


def _write_band_workbook(path: Path, bands: list[str], *, rate_plan: str, event_class: str) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    re = wb.create_sheet("RatingElement")
    re.append(["Band"] + [""] * 17 + ["Rate plan"])
    for band in bands:
        row = [band] + [event_class] + [""] * 16 + [rate_plan]
        row[7] = "0.10"
        re.append(row)
    cr = wb.create_sheet("Costingrules")
    cr.append(["Name"] + [""] * 4 + ["Scale"])
    cr.append(["Default Costing Rules", "", "", "", "", 1])
    wb.save(path)


def test_rating_band_b_from_subscriber_msisdn_is_digits(tmp_path: Path) -> None:
    rp = tmp_path / "rp.xlsx"
    _write_band_workbook(rp, ["b1", "b2"], rate_plan="SMS Charges", event_class="MO Usage")
    params = RatingBandParams(
        usage_type="SMS",
        event_type="sms-mo",
        rate_plan="SMS Charges",
        event_class="MO Usage",
        costing_rule_match="Default Costing",
        b_empty=False,
        b_from_subscriber_msisdn=True,
        msisdn="100500000001",
    )
    rows = build_rating_band_rows(rp, params)
    body = rows[1:]
    assert len(body) == 2
    assert all(r[B_COL] == "100500000001" for r in body)
    assert all(r[B_COL].isdigit() for r in body)


def test_rating_band_b_empty_stays_empty(tmp_path: Path) -> None:
    rp = tmp_path / "rp.xlsx"
    _write_band_workbook(rp, ["b1"], rate_plan="SMS Charges", event_class="MO Usage")
    params = RatingBandParams(
        usage_type="SMS",
        event_type="sms-mo",
        rate_plan="SMS Charges",
        event_class="MO Usage",
        costing_rule_match="Default Costing",
        b_empty=True,
    )
    rows = build_rating_band_rows(rp, params)
    body = rows[1:]
    assert body
    assert all(r[B_COL] == "" for r in body)
