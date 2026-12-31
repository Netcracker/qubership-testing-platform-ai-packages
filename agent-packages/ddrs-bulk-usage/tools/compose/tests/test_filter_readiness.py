# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.bulk_rating_filters import (
    BulkRatingFilters,
    NamedItem,
    parse_bulk_rating_filters,
)
from ddrs_compose.filter_readiness import collect_readiness_issues, is_placeholder_name
from ddrs_compose.persist_compose_policy import persist_compose_policy
from ddrs_compose.row_cap import row_selection_for_suite


def test_is_placeholder() -> None:
    assert is_placeholder_name("Example FUP")
    assert not is_placeholder_name("Voice Charges")


def test_collect_blocks_missing_file() -> None:
    blocks, _ = collect_readiness_issues(None, filters_file_exists=False)
    assert any("Missing" in b for b in blocks)


def test_collect_blocks_placeholder_when_require_filters() -> None:
    f = BulkRatingFilters(
        require_filters=True,
        event_types_allow=["Mobile Voice"],
        event_classes_exclude=[NamedItem("Example Offline", "reason")],
    )
    blocks, _ = collect_readiness_issues(f, filters_file_exists=True)
    assert any("placeholder" in b.lower() for b in blocks)


def test_row_selection_md_ignored_without_persisted_flag() -> None:
    f = BulkRatingFilters(row_selection="shorten", use_persisted_compose_policy=False)
    assert row_selection_for_suite(f, "voice-roaming", cli_selection=None) is None


def test_row_selection_md_honored_when_persisted() -> None:
    f = BulkRatingFilters(row_selection="full", use_persisted_compose_policy=True)
    assert row_selection_for_suite(f, "voice-roaming", cli_selection=None) == "full"


def test_persist_compose_policy(tmp_path: Path) -> None:
    md = tmp_path / "bulk-rating-filters.md"
    md.write_text(
        """## Compose policy

require_filters: true
row_selection:

## Per suite overrides

### voice-roaming
""",
        encoding="utf-8",
    )
    persist_compose_policy(md, row_selection="shorten", suite_ids=["voice-roaming"])
    text = md.read_text(encoding="utf-8")
    assert "use_persisted_compose_policy: true" in text.lower()
    assert "row_selection: shorten" in text.lower()


def test_parse_use_persisted_flag(tmp_path: Path) -> None:
    md = tmp_path / "f.md"
    md.write_text(
        """## Event types
### allow
- Mobile Voice
## Compose policy
require_filters: true
use_persisted_compose_policy: true
row_selection: full
""",
        encoding="utf-8",
    )
    f = parse_bulk_rating_filters(md)
    assert f.use_persisted_compose_policy is True
    assert f.row_selection == "full"
