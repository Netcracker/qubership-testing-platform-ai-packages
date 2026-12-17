from pathlib import Path

import pytest

from ddrs_compose.bulk_rating_filters import (
    BulkRatingFiltersError,
    FILTER_SEEDS,
    resolve_filters_init_source,
)


def test_zain_seed_file_exists() -> None:
    path = FILTER_SEEDS["zain"]
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "fre_numbers_voice_mo" in text
    assert "sampling_preset: roaming_voice_ksa_bands" in text


def test_resolve_seed_zain() -> None:
    p = resolve_filters_init_source(seed="zain")
    assert p == FILTER_SEEDS["zain"]


def test_resolve_unknown_seed_raises() -> None:
    with pytest.raises(BulkRatingFiltersError):
        resolve_filters_init_source(seed="unknown")


def test_template_overrides_seed() -> None:
    custom = Path(__file__).resolve().parent / "test_bulk_rating_filters.py"
    p = resolve_filters_init_source(template=custom, seed="zain")
    assert p == custom