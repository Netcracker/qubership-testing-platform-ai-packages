# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
from pathlib import Path

from ddrs_compose.family_workbooks import merge_canonical_runner_assets
from ddrs_compose.paths import RepoLayout


def test_merge_aliases_data_domestic_tpl_from_canonical_data(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    (canon_bulk / "data").mkdir(parents=True)
    (canon_bulk / "data" / "scenario.xml.tpl").write_text("<tpl/>", encoding="utf-8")
    (canon_bulk / "data" / "family.json").write_text("{}", encoding="utf-8")

    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "data-domestic"
    ws_bulk.mkdir(parents=True)
    (ws_bulk / "family.json").write_text('{"family_status":"derived"}', encoding="utf-8")

    merge_canonical_runner_assets(layout)

    assert (ws_bulk / "scenario.xml.tpl").is_file()
    assert (ws_bulk / "family.json").read_text(encoding="utf-8").startswith('{"family_status"')
