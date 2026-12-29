from ddrs_compose.suite_discover import discover_suites


def test_discover_voice_intl() -> None:
    drafts = discover_suites(event_type_names=["Mobile Voice", "SMS"])
    ids = {d.id for d in drafts}
    assert "voice-intl-mo" in ids
    assert "sms" in ids
