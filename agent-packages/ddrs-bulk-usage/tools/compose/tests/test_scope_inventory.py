# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.bulk_rating_filters import (
    BulkRatingFilters,
    parse_bulk_rating_filters,
)
from ddrs_compose.paths import RepoLayout
from ddrs_compose.scope_inventory import preview_to_json


def test_preview_json_shape(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    layout = RepoLayout.from_repo(repo)
    layout.ensure_workspace_dirs()
    filters_md = layout.workspace_design("bulk-rating-filters.md")
    filters_md.write_text(
        """## Rate plans\n\n### deny_patterns\n\n- `*FUP*`\n\n## Compose policy\n\nwarn_row_threshold: 100\n""",
        encoding="utf-8",
    )
    filters = parse_bulk_rating_filters(filters_md)
    assert isinstance(filters, BulkRatingFilters)
    # No rate plan — skip heavy test; preview_to_json structure only
    data = preview_to_json([])
    assert "suites" in data
