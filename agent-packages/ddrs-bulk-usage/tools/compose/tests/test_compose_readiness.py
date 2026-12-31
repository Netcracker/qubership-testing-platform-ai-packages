# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from ddrs_compose.compose_readiness import (
    compose_tooling_metadata,
    draft_staleness_warnings,
    profile_compose_block_reason,
    sync_composable_flags,
)
from ddrs_compose.er_profiles import registered


def test_sync_composable_true_for_registered_strategy() -> None:
    profile = {"type": "rate-plan-intl-voice-pulse-v1"}
    sync_composable_flags(profile)
    assert profile["composable"] is True
    assert profile_compose_block_reason(profile) is None


def test_sync_composable_false_for_unknown_strategy() -> None:
    profile = {"type": "rate-plan-not-implemented-v1"}
    sync_composable_flags(profile)
    assert profile["composable"] is False
    reason = profile_compose_block_reason(profile)
    assert reason is not None
    assert "not registered" in reason


def test_draft_staleness_when_strategies_differ() -> None:
    meta = compose_tooling_metadata()
    raw = {"compose_tooling": {"registered_strategies": ["only-legacy"]}}
    warnings = draft_staleness_warnings(raw)
    assert warnings
    raw_ok = {"compose_tooling": meta}
    assert not draft_staleness_warnings(raw_ok)


def test_tooling_lists_current_registry() -> None:
    meta = compose_tooling_metadata()
    assert set(meta["registered_strategies"]) == set(registered())
