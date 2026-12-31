# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
"""Tests that canonical-to-sandbox sync fills missing files without clobbering."""

from pathlib import Path

from ddrs_compose.family_workbooks import (
    prepare_sandbox_runner_contract,
    sync_shared_ddrs_to_workspace,
)
from ddrs_compose.paths import RepoLayout


def test_compose_sync_keeps_adapted_tpl_and_sandbox_only_files(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    (canon_bulk / "data").mkdir(parents=True)
    (canon_bulk / "data" / "scenario.xml.tpl").write_text("<tpl canonical/>", encoding="utf-8")
    (canon_bulk / "data" / "new-file.xml").write_text("<new/>", encoding="utf-8")

    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "data-domestic"
    ws_bulk.mkdir(parents=True)
    (ws_bulk / "scenario.xml.tpl").write_text("<tpl adapted/>", encoding="utf-8")
    (ws_bulk / "sandbox-only.xml").write_text("<adapted-only/>", encoding="utf-8")

    prepare_sandbox_runner_contract(layout)

    assert (ws_bulk / "scenario.xml.tpl").read_text(encoding="utf-8") == "<tpl adapted/>"
    assert (ws_bulk / "new-file.xml").read_text(encoding="utf-8") == "<new/>"
    assert (ws_bulk / "sandbox-only.xml").read_text(encoding="utf-8") == "<adapted-only/>"


def test_compose_sync_fills_missing_files_inside_existing_subdirectory(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    (canon_bulk / "data" / "values").mkdir(parents=True)
    (canon_bulk / "data" / "values" / "ocs.xml").write_text("<ocs/>", encoding="utf-8")

    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "data-domestic"
    (ws_bulk / "values").mkdir(parents=True)
    (ws_bulk / "values" / "adapted.xml").write_text("<adapted/>", encoding="utf-8")

    prepare_sandbox_runner_contract(layout)

    assert (ws_bulk / "values" / "ocs.xml").read_text(encoding="utf-8") == "<ocs/>"
    assert (ws_bulk / "values" / "adapted.xml").read_text(encoding="utf-8") == "<adapted/>"


def test_sync_shared_ddrs_keeps_sandbox_only_files_on_repeat(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    src = layout.canonical_root / "shared-ddrs"
    (src / "bulk" / "data").mkdir(parents=True)
    (src / "bulk" / "data" / "family.json").write_text("{}", encoding="utf-8")

    dst = layout.workspace_root / "shared-ddrs"
    (dst / "bulk" / "data").mkdir(parents=True)
    (dst / "bulk" / "data" / "family.json").write_text('{"family_status":"adapted"}', encoding="utf-8")
    (dst / "bulk" / "data" / "adapted-notes.md").write_text("keep me", encoding="utf-8")

    sync_shared_ddrs_to_workspace(layout)

    assert (dst / "bulk" / "data" / "adapted-notes.md").read_text(encoding="utf-8") == "keep me"
    assert (dst / "bulk" / "data" / "family.json").read_text(encoding="utf-8").startswith('{"family_status"')
    err = capsys.readouterr().err
    assert "NOTE: sandbox shared-ddrs already contained files" in err
    assert "only missing canonical files were added" in err


def test_sync_shared_ddrs_into_empty_sandbox_prints_no_note(tmp_path: Path, capsys) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    src = layout.canonical_root / "shared-ddrs"
    (src / "bulk" / "data").mkdir(parents=True)
    (src / "bulk" / "data" / "family.json").write_text("{}", encoding="utf-8")

    sync_shared_ddrs_to_workspace(layout)

    assert (layout.workspace_root / "shared-ddrs" / "bulk" / "data" / "family.json").is_file()
    assert "NOTE: sandbox shared-ddrs already contained files" not in capsys.readouterr().err


def test_prepare_runner_contract_keeps_adapted_profile_json(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk"
    (canon_bulk / "data").mkdir(parents=True)
    (canon_bulk / "data" / "scenario.xml.tpl").write_text("<tpl canonical/>", encoding="utf-8")
    (layout.canonical_root / "shared-ddrs" / "ddrs-profile.json").write_text('{"kind":"canonical"}', encoding="utf-8")

    ws_shared = layout.workspace_root / "shared-ddrs"
    ws_bulk = ws_shared / "bulk" / "data-domestic"
    ws_bulk.mkdir(parents=True)
    (ws_shared / "ddrs-profile.json").write_text('{"kind":"adapted"}', encoding="utf-8")

    prepare_sandbox_runner_contract(layout)

    assert (ws_shared / "ddrs-profile.json").read_text(encoding="utf-8") == '{"kind":"adapted"}'
    assert (ws_bulk / "scenario.xml.tpl").read_text(encoding="utf-8") == "<tpl canonical/>"
