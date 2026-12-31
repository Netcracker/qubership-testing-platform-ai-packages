# The test names carry the case descriptions; pytest prints them in every report.
# pylint: disable=missing-function-docstring,missing-module-docstring
import json
from pathlib import Path

from openpyxl import Workbook, load_workbook

from ddrs_compose.er_rate_plan_common import HEADERS
from ddrs_compose.paths import RepoLayout
from ddrs_compose.project_config import read_config
from ddrs_compose.workbook_subscriber import (
    SubscriberBindings,
    SubscriberTriple,
    load_subscriber_bindings,
    normalize_subscriber_bindings_file,
    patch_workbook_subscriber,
    persist_subscribers_to_plan,
    suite_update_b_for_workbook,
)


def _write_mini_xlsx(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Usages"
    ws.append(HEADERS)
    ws.append(
        [
            "1",
            "TC001",
            "100111",
            "001111",
            "200111",
            "International Voice",
            "Voice",
            "MO",
            "",
            "HM",
            "441234",
            "60",
            "",
            "",
            "",
            "",
            "0.5",
            "",
            "",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    wb.close()


def test_load_bindings_utf8_bom(tmp_path: Path) -> None:
    path = tmp_path / "subscriber-bindings.json"
    body = b"\xef\xbb\xbf" + (
        b'{\n  "version": 1,\n  "workbooks": {\n    "a.xlsx": {"calling_number": "100111"}\n  }\n}\n'
    )
    path.write_bytes(body)
    b = load_subscriber_bindings(path)
    assert b.for_workbook("a.xlsx").calling_number == "100111"


def test_normalize_subscriber_bindings_strips_bom(tmp_path: Path) -> None:
    path = tmp_path / "subscriber-bindings.json"
    path.write_bytes(b"\xef\xbb\xbf" + b'{"version":1,"workbooks":{"a.xlsx":{"calling_number":"100222"}}}\n')
    assert normalize_subscriber_bindings_file(path) is True
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")
    b = load_subscriber_bindings(path)
    assert b.for_workbook("a.xlsx").calling_number == "100222"


def test_bindings_merge_default_and_workbook(tmp_path: Path) -> None:
    data = {
        "version": 1,
        "default": {
            "calling_number": "100000",
            "imsi": "001000",
            "account_number": "1",
        },
        "workbooks": {"a.xlsx": {"calling_number": "100999"}},
    }
    path = tmp_path / "bindings.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    b = load_subscriber_bindings(path)
    triple = b.for_workbook("a.xlsx")
    assert triple.calling_number == "100999"
    assert triple.imsi == "001000"
    assert triple.account_number == "1"
    assert b.for_workbook("other.xlsx").calling_number != "100999"
    assert b.for_workbook("other.xlsx").calling_number == "100000"


def test_patch_updates_columns_and_b(tmp_path: Path) -> None:
    xlsx = tmp_path / "book.xlsx"
    _write_mini_xlsx(xlsx)
    sub = SubscriberTriple(calling_number="100500000001", imsi="001000000001", account_number="2000000001")
    report = patch_workbook_subscriber(xlsx, sub, update_b=True, clear_result_columns=False)
    assert report.rows_patched == 1
    wb = load_workbook(xlsx)
    ws = wb.active
    headers = {str(ws.cell(1, c).value): c for c in range(1, ws.max_column + 1)}
    assert ws.cell(2, headers["CALLING NUMBER"]).value == "100500000001"
    assert ws.cell(2, headers["IMSI"]).value == "001000000001"
    assert ws.cell(2, headers["ACCOUNT NUMBER"]).value == "2000000001"
    assert ws.cell(2, headers["B"]).value == "100500000001"
    assert ws.cell(2, headers["CALLING NUMBER"]).number_format == "@"
    assert ws.cell(2, headers["IMSI"]).number_format == "@"
    assert ws.cell(2, headers["ACCOUNT NUMBER"]).number_format == "@"
    wb.close()


def test_patch_dry_run_does_not_write(tmp_path: Path) -> None:
    xlsx = tmp_path / "book.xlsx"
    _write_mini_xlsx(xlsx)
    sub = SubscriberTriple(calling_number="100222")
    patch_workbook_subscriber(xlsx, sub, dry_run=True)
    wb = load_workbook(xlsx)
    ws = wb.active
    headers = {str(ws.cell(1, c).value): c for c in range(1, ws.max_column + 1)}
    assert ws.cell(2, headers["CALLING NUMBER"]).value == "100111"
    wb.close()


def test_suite_update_b_flag(tmp_path: Path) -> None:
    root = tmp_path
    layout = RepoLayout.from_repo(root)
    layout.ensure_workspace_dirs()
    plan = {
        "version": 1,
        "suites": [
            {
                "id": "sms-mo",
                "er_profile": "sms",
                "workbook": {"output": "ddrs-bulk-usage/tests-ddrs/input/sms.xlsx"},
            }
        ],
        "er_profiles": {
            "sms": {
                "type": "rate-plan-rating-band-v1",
                "b_from_subscriber_msisdn": True,
            }
        },
    }
    plan_path = layout.workspace_design("ddrs-project.json")
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    cfg = read_config(layout, prefer="sandbox")
    assert suite_update_b_for_workbook(cfg, Path("sms.xlsx")) is True
    assert suite_update_b_for_workbook(cfg, Path("other.xlsx")) is False


def test_persist_plan_updates_subscriber(tmp_path: Path) -> None:
    root = tmp_path
    layout = RepoLayout.from_repo(root)
    layout.ensure_workspace_dirs()
    plan = {
        "version": 1,
        "workbook": {},
        "suites": [
            {
                "id": "v1",
                "er_profile": "intl",
                "workbook": {"output": "ddrs-bulk-usage/tests-ddrs/input/intl.xlsx"},
            }
        ],
        "er_profiles": {"intl": {"type": "rate-plan-intl-voice-pulse-v1"}},
    }
    plan_path = layout.workspace_design("ddrs-project.json")
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    bindings = SubscriberBindings(
        version=1,
        default=SubscriberTriple(calling_number="100000", imsi="001000", account_number="1"),
        workbooks={"intl.xlsx": SubscriberTriple(calling_number="100111", imsi="001111", account_number="2")},
    )
    out = persist_subscribers_to_plan(layout, bindings, workbook_basenames={"intl.xlsx"})
    raw = json.loads(out.read_text(encoding="utf-8"))
    assert raw["workbook"]["subscriber_defaults"]["calling_number"] == "100000"
    assert raw["er_profiles"]["intl"]["subscriber"]["msisdn"] == "100111"
    assert raw["er_profiles"]["intl"]["subscriber"]["account"] == "2"
