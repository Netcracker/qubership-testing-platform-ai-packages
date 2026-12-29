import json
from pathlib import Path

from openpyxl import Workbook

from ddrs_compose.er_rate_plan_common import HEADERS
from ddrs_compose.paths import RepoLayout
from ddrs_compose.workbook_subscriber import (
    SubscriberBindings,
    SubscriberTriple,
    after_compose_subscriber_step,
    bindings_has_actionable,
    load_subscriber_bindings,
    read_subscriber_from_workbook,
    sync_subscriber_bindings_file,
)


def _write_subscriber_xlsx(
    path: Path, *, calling: str, imsi: str, account: str
) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Usages"
    ws.append(HEADERS)
    row = [""] * len(HEADERS)
    idx = {h: i for i, h in enumerate(HEADERS)}
    row[idx["CALLING NUMBER"]] = calling
    row[idx["IMSI"]] = imsi
    row[idx["ACCOUNT NUMBER"]] = account
    row[idx["TC ID"]] = "TC1"
    ws.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    wb.close()


def test_bindings_has_actionable() -> None:
    empty = SubscriberBindings(
        version=1, default=SubscriberTriple(), workbooks={}, raw={}
    )
    assert not bindings_has_actionable(empty)
    with_default = SubscriberBindings(
        version=1,
        default=SubscriberTriple(calling_number="100"),
        workbooks={},
        raw={},
    )
    assert bindings_has_actionable(with_default)


def test_read_subscriber_from_workbook(tmp_path: Path) -> None:
    xlsx = tmp_path / "a.xlsx"
    _write_subscriber_xlsx(xlsx, calling="100111", imsi="001111", account="200111")
    triple = read_subscriber_from_workbook(xlsx)
    assert triple.calling_number == "100111"
    assert triple.imsi == "001111"
    assert triple.account_number == "200111"


def test_sync_preserves_customer_ref_and_locked(tmp_path: Path) -> None:
    path = tmp_path / "bindings.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "workbooks": {
                    "locked.xlsx": {
                        "calling_number": "100000",
                        "locked": True,
                        "customer_ref": "cust-a",
                    },
                    "open.xlsx": {
                        "calling_number": "100001",
                        "note": "keep me",
                        "customer_ref": "cust-b",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    sync_subscriber_bindings_file(
        path,
        {
            "locked.xlsx": SubscriberTriple(calling_number="100999"),
            "open.xlsx": SubscriberTriple(calling_number="100888", imsi="001888"),
            "new.xlsx": SubscriberTriple(calling_number="100777"),
        },
    )
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["workbooks"]["locked.xlsx"]["calling_number"] == "100000"
    assert raw["workbooks"]["locked.xlsx"]["customer_ref"] == "cust-a"
    assert raw["workbooks"]["open.xlsx"]["calling_number"] == "100888"
    assert raw["workbooks"]["open.xlsx"]["imsi"] == "001888"
    assert raw["workbooks"]["open.xlsx"]["note"] == "keep me"
    assert raw["workbooks"]["new.xlsx"]["calling_number"] == "100777"
    assert "_meta" in raw and "last_synced_from_compose" in raw["_meta"]


def test_load_skips_underscore_workbook_keys(tmp_path: Path) -> None:
    path = tmp_path / "bindings.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "workbooks": {
                    "_internal": {"calling_number": "100"},
                    "a.xlsx": {"calling_number": "1001"},
                },
            }
        ),
        encoding="utf-8",
    )
    b = load_subscriber_bindings(path)
    assert "a.xlsx" in b.workbooks
    assert "_internal" not in b.workbooks


def test_after_compose_subscriber_step_apply_and_sync(tmp_path: Path) -> None:
    layout = RepoLayout.from_repo(tmp_path)
    layout.ensure_workspace_dirs()
    xlsx = layout.workspace_root / "input" / "book.xlsx"
    _write_subscriber_xlsx(xlsx, calling="100plan", imsi="001plan", account="200plan")

    bindings_path = layout.workspace_design("subscriber-bindings.json")
    bindings_path.write_text(
        json.dumps(
            {
                "version": 1,
                "workbooks": {
                    "book.xlsx": {
                        "calling_number": "100override",
                        "imsi": "001override",
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    cfg_path = layout.workspace_design("ddrs-project.json")
    wb_out = xlsx.relative_to(layout.repo_root).as_posix()
    cfg_path.write_text(
        json.dumps(
            {
                "version": 1,
                "suites": [
                    {
                        "id": "s1",
                        "er_profile": "intl_voice",
                        "workbook": {"output": wb_out},
                    }
                ],
                "er_profiles": {"intl_voice": {"type": "intl_voice", "subscriber": {}}},
                "workbook": {"b_from_subscriber_msisdn": False},
            }
        ),
        encoding="utf-8",
    )
    from ddrs_compose.project_config import parse_config

    cfg = parse_config(
        json.loads(cfg_path.read_text(encoding="utf-8")),
        source_path=cfg_path,
        source_kind="sandbox-draft",
        layout=layout,
    )

    result = after_compose_subscriber_step(
        layout,
        cfg,
        [xlsx.resolve()],
        bindings_path=bindings_path,
        sync_bindings=True,
        allow_apply=True,
        persist_plan_on_apply=False,
    )
    assert result.applied
    assert result.synced
    triple = read_subscriber_from_workbook(xlsx)
    assert triple.calling_number == "100override"
    assert triple.imsi == "001override"
    seeded = json.loads(bindings_path.read_text(encoding="utf-8"))
    assert seeded["workbooks"]["book.xlsx"]["calling_number"] == "100override"
