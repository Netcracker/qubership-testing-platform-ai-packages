# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from ddrs_compose.er_profiles import registered
from ddrs_compose.suite_discover import discover_suites


def test_discover_voice_intl() -> None:
    drafts = discover_suites(event_type_names=["Mobile Voice", "SMS"])
    ids = {d.id for d in drafts}
    assert "voice-intl-mo" in ids
    assert "sms" in ids


def test_draft_er_profiles_are_registered_or_tbd() -> None:
    drafts = discover_suites()
    for d in drafts:
        assert d.er_profile == "TBD" or d.er_profile in registered()
