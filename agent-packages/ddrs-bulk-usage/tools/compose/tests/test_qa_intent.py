# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.qa_intent import (
    apply_suite_compiled_patch,
    ensure_suite_override_section,
    extract_qa_intent,
    intent_fingerprints,
    intent_staleness_warnings,
    read_compiled_metadata,
    write_compiled_metadata,
)


def test_extract_qa_intent_and_fingerprints(tmp_path: Path) -> None:
    md = tmp_path / "bulk-rating-filters.md"
    md.write_text(
        """# filters

## QA intent — scope

- Online voice only

## QA intent — ER

### voice-domestic

- National fre numbers, cap 89

## Per suite overrides

### voice-domestic

- max_rows: 10
""",
        encoding="utf-8",
    )
    intent = extract_qa_intent(md)
    assert "Online voice only" in intent.raw_scope
    assert "voice-domestic" in intent.suite_er
    scope_sha, er_sha = intent_fingerprints(intent)
    assert len(scope_sha) == 16
    assert len(er_sha) == 16


def test_apply_patch_and_stale_warning(tmp_path: Path) -> None:
    md = tmp_path / "bulk-rating-filters.md"
    md.write_text(
        """## QA intent — scope

- Scope A

## QA intent — ER

### voice-intl

- intl pulse

## Per suite overrides

### voice-intl

- max_rows: 5

## Compiled metadata

intent_scope_sha256: old
intent_er_sha256: old
compiled_at: 2020-01-01T00:00:00Z
""",
        encoding="utf-8",
    )
    apply_suite_compiled_patch(md, "voice-intl", {"er_preset": "intl_voice_pulse_60_divisor_30"})
    text = md.read_text(encoding="utf-8")
    assert "er_preset: intl_voice_pulse_60_divisor_30" in text
    warns = intent_staleness_warnings(md)
    assert any("scope changed" in w or "ER changed" in w for w in warns)
    intent = extract_qa_intent(md)
    s, e = intent_fingerprints(intent)
    write_compiled_metadata(md, intent_scope_sha256=s, intent_er_sha256=e)
    meta = read_compiled_metadata(md)
    assert meta.intent_scope_sha256 == s
    assert not intent_staleness_warnings(md)


def test_ensure_suite_section_does_not_treat_prefix_as_existing(tmp_path: Path) -> None:
    md = tmp_path / "bulk-rating-filters.md"
    md.write_text(
        """## Per suite overrides

### voice-domestic

- max_rows: 5
""",
        encoding="utf-8",
    )
    ensure_suite_override_section(md, "voice")
    text = md.read_text(encoding="utf-8")
    assert "### voice-domestic" in text
    assert "### voice\n" in text
    apply_suite_compiled_patch(md, "voice", {"max_rows": 9})
    text = md.read_text(encoding="utf-8")
    assert "- max_rows: 5" in text
    assert "- max_rows: 9" in text
