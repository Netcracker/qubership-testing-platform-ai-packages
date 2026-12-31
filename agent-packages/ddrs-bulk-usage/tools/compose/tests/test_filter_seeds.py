# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.bulk_rating_filters import FILTER_SEEDS, resolve_filters_init_source


def test_regression_seed_file_exists() -> None:
    path = FILTER_SEEDS["regression"]
    assert path.is_file()
    text = path.read_text(encoding="utf-8").lower()
    assert "## per suite overrides" in text
    assert "zain" not in text
    assert "ksa" not in text


def test_resolve_seed_regression() -> None:
    p = resolve_filters_init_source(seed="regression")
    assert p == FILTER_SEEDS["regression"]


def test_template_overrides_seed() -> None:
    custom = Path(__file__).resolve().parents[3] / "docs" / "bulk-rating-filters.template.md"
    p = resolve_filters_init_source(template=custom, seed="regression")
    assert p == custom.resolve()
