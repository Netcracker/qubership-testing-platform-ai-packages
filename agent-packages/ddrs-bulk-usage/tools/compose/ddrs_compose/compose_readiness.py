# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Single gate: when discover and compose agree a suite is buildable.

`composable` on each `er_profiles[*]` entry is derived from whether `type` is
registered in `er_profiles.registry`, not hand-maintained per suite rule.
"""

from __future__ import annotations

from typing import Any

from ddrs_compose import __version__
from ddrs_compose.er_profiles import registered


def sync_composable_flags(profile: dict[str, Any]) -> None:
    """Mutate profile: set `composable` and optional `compose_block_reason`."""
    kind = profile.get("type")
    if not isinstance(kind, str) or not kind:
        profile["composable"] = False
        profile["compose_block_reason"] = "er_profile.type is missing"
        return
    known = set(registered())
    if kind in known:
        profile["composable"] = True
        profile.pop("compose_block_reason", None)
    else:
        profile["composable"] = False
        profile["compose_block_reason"] = (
            f"strategy {kind!r} is not registered in the installed compose package "
            f"(known: {', '.join(sorted(known)) or 'none'})"
        )


def profile_compose_block_reason(profile: dict[str, Any]) -> str | None:
    if profile.get("composable") is True:
        return None
    explicit = profile.get("compose_block_reason")
    if isinstance(explicit, str) and explicit:
        return explicit
    if profile.get("composable") is False:
        return "er_profile.composable is false (re-run discover-suites --force after upgrading compose)"
    sync_composable_flags(profile)
    if profile.get("composable") is True:
        return None
    reason = profile.get("compose_block_reason")
    return str(reason) if reason else "suite is not composable"


def compose_tooling_metadata() -> dict[str, Any]:
    return {
        "compose_package_version": __version__,
        "registered_strategies": registered(),
    }


def draft_staleness_warnings(raw_config: dict[str, Any]) -> list[str]:
    saved = raw_config.get("compose_tooling") or {}
    saved_strategies = saved.get("registered_strategies")
    if not isinstance(saved_strategies, list):
        return [
            (
                "sandbox draft has no compose_tooling block — re-run discover-suites --force "
                "so compose readiness matches the installed package"
            )
        ]
    if set(saved_strategies) != set(registered()):
        return [
            (
                "registered er_profile strategies in the draft differ from the installed compose "
                "package — re-run discover-suites --force before compose-suites"
            )
        ]
    return []
