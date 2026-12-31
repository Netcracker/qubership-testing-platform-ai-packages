# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from ddrs_compose.row_filter import RowFilterSpec, rating_element_row_ok


def test_global_event_class_exclude() -> None:
    spec = RowFilterSpec(event_classes_exclude=("BLIND_MO_MF_USAGE",))
    row = (
        "Band1",
        "BLIND_MO_MF_USAGE",
        "",
        0,
        "",
        "",
        "Default",
        "1.0",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "Voice Charges",
    )
    assert rating_element_row_ok(row, spec, rate_plan="Voice Charges", event_class="MO Usage") is False
    row_ok = (
        "Band1",
        "MO Usage",
        "",
        0,
        "",
        "",
        "Default",
        "1.0",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "Voice Charges",
    )
    assert rating_element_row_ok(row_ok, spec, rate_plan="Voice Charges", event_class="MO Usage") is True


def test_band_allow_patterns() -> None:
    spec = RowFilterSpec(band_allow_patterns=("Home->Region*",), band_deny_patterns=("FUP",))
    assert rating_element_row_ok(
        (
            "Home->Region Mobile",
            "MO Roaming",
            "",
            0,
            "",
            "",
            "Roaming",
            "1",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "Roaming Voice Charges",
        ),
        spec,
        rate_plan="Roaming Voice Charges",
        event_class="MO Roaming",
    )
    assert not rating_element_row_ok(
        (
            "Other->Band",
            "MO Roaming",
            "",
            0,
            "",
            "",
            "Roaming",
            "1",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "Roaming Voice Charges",
        ),
        spec,
        rate_plan="Roaming Voice Charges",
        event_class="MO Roaming",
    )
