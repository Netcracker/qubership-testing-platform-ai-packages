# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

from ddrs_compose.family_workbooks import (
    merge_canonical_family_values,
    prepare_sandbox_runner_contract,
)
from ddrs_compose.paths import RepoLayout


def test_merge_canonical_family_values_fills_empty_sandbox_values(
    tmp_path: Path,
) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk" / "voice-mt"
    canon_bulk.mkdir(parents=True)
    (canon_bulk / "family.json").write_text(
        json.dumps(
            {
                "kind": "voice",
                "mt": True,
                "variants": {
                    "voice-mt": {
                        "usage_types": ["Voice MT", "Domestic Voice MT"],
                        "values": {"USER_NAME": "OCSAC", "MSC_NUMBER": "1005"},
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "voice-mt"
    ws_bulk.mkdir(parents=True)
    (ws_bulk / "family.json").write_text(
        json.dumps(
            {
                "kind": "voice",
                "mt": True,
                "variants": {
                    "voice-mt": {
                        "usage_types": ["Voice MT"],
                        "values": {},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    merged = merge_canonical_family_values(layout)

    assert merged == ["voice-mt"]
    body = json.loads((ws_bulk / "family.json").read_text(encoding="utf-8"))
    values = body["variants"]["voice-mt"]["values"]
    assert values["USER_NAME"] == "OCSAC"
    assert values["MSC_NUMBER"] == "1005"
    assert body["variants"]["voice-mt"]["usage_types"] == [
        "Voice MT",
        "Domestic Voice MT",
    ]


def test_merge_skips_when_sandbox_values_already_set(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk" / "sms"
    canon_bulk.mkdir(parents=True)
    (canon_bulk / "family.json").write_text(
        json.dumps({"variants": {"sms": {"values": {"USER_NAME": "CANON"}}}}),
        encoding="utf-8",
    )
    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "sms"
    ws_bulk.mkdir(parents=True)
    (ws_bulk / "family.json").write_text(
        json.dumps({"variants": {"sms": {"values": {"USER_NAME": "KEEP"}, "usage_types": ["SMS"]}}}),
        encoding="utf-8",
    )

    assert not merge_canonical_family_values(layout)
    body = json.loads((ws_bulk / "family.json").read_text(encoding="utf-8"))
    assert body["variants"]["sms"]["values"]["USER_NAME"] == "KEEP"


def test_prepare_sandbox_runner_contract_aliases_data_domestic(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    canon_bulk = layout.canonical_root / "shared-ddrs" / "bulk" / "data"
    canon_bulk.mkdir(parents=True)
    (canon_bulk / "scenario.xml.tpl").write_text("<data/>", encoding="utf-8")
    (canon_bulk / "family.json").write_text(
        json.dumps(
            {
                "variants": {
                    "data": {
                        "values": {"SGSN_ADDRESS": "1.2.3.4"},
                        "usage_types": ["Data"],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    ws_bulk = layout.workspace_root / "shared-ddrs" / "bulk" / "data-domestic"
    ws_bulk.mkdir(parents=True)
    (ws_bulk / "family.json").write_text(
        json.dumps({"variants": {"data-domestic": {"values": {}, "usage_types": ["Data"]}}}),
        encoding="utf-8",
    )

    merged = prepare_sandbox_runner_contract(layout)

    assert "data-domestic" in merged
    assert (ws_bulk / "scenario.xml.tpl").is_file()
    body = json.loads((ws_bulk / "family.json").read_text(encoding="utf-8"))
    assert body["variants"]["data-domestic"]["values"]["SGSN_ADDRESS"] == "1.2.3.4"
