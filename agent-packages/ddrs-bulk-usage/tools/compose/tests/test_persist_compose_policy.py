# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
"""Tests for persist_compose_policy suite-override placement."""

from pathlib import Path

from ddrs_compose.bulk_rating_filters import parse_bulk_rating_filters
from ddrs_compose.persist_compose_policy import persist_compose_policy


def _write_filters_md(tmp_path: Path, body: str) -> Path:
    md = tmp_path / "bulk-rating-filters.md"
    md.write_text(body, encoding="utf-8")
    return md


def test_persist_writes_new_suite_override_inside_overrides_section(tmp_path: Path) -> None:
    md = _write_filters_md(
        tmp_path,
        """## Per suite overrides

### voice-domestic

- row_selection: shorten

## Compiled metadata

compiled_at:

## Compose policy

row_selection:
""",
    )
    persist_compose_policy(md, row_selection="full", suite_ids=["voice-international"])
    filters = parse_bulk_rating_filters(md)
    assert filters.suite_overrides["voice-international"].entries["row_selection"] == "full"
    assert filters.suite_overrides["voice-domestic"].entries["row_selection"] == "shorten"


def test_persist_creates_overrides_section_when_missing(tmp_path: Path) -> None:
    md = _write_filters_md(
        tmp_path,
        """## Compose policy

require_filters: true
""",
    )
    persist_compose_policy(md, row_selection="shorten", suite_ids=["voice-international"])
    filters = parse_bulk_rating_filters(md)
    assert filters.suite_overrides["voice-international"].entries["row_selection"] == "shorten"


def test_persist_replaces_existing_suite_override_without_duplicates(tmp_path: Path) -> None:
    md = _write_filters_md(
        tmp_path,
        """## Per suite overrides

### voice-domestic

- row_selection: shorten

## Compiled metadata

compiled_at:
""",
    )
    persist_compose_policy(md, row_selection="full", suite_ids=["voice-domestic"])
    filters = parse_bulk_rating_filters(md)
    assert filters.suite_overrides["voice-domestic"].entries["row_selection"] == "full"


def test_persist_appends_to_overrides_section_at_end_of_file(tmp_path: Path) -> None:
    md = _write_filters_md(
        tmp_path,
        """## Per suite overrides

### voice-domestic

- row_selection: shorten
""",
    )
    persist_compose_policy(md, row_selection="full", suite_ids=["voice-international"])
    filters = parse_bulk_rating_filters(md)
    assert filters.suite_overrides["voice-international"].entries["row_selection"] == "full"
    assert filters.suite_overrides["voice-domestic"].entries["row_selection"] == "shorten"
