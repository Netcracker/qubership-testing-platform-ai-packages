# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Generalised rating-catalog section reader.

Reads a rectangular section of a QA rating catalog (shape of legacy
`Rating catalog TC's.xlsx`) under a column-B section header, and emits
schema-v2 bulk input rows. The mapping is entirely parameterised — the package
does **not** hardcode "voice-roaming" vs "data" vs "sms". A project declares
these via `er_profile.type == "qa-catalog-section"` in `ddrs-project.json`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from ddrs_compose.defaults import (
    DEFAULT_CATALOG_TC_PREFIX,
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_MSISDN,
)
from ddrs_compose.er_intl_voice import HEADERS as STD_HEADERS

STD_HEADERS_FALLBACK = STD_HEADERS


@dataclass
class CatalogSubscriberParams:
    msisdn: str = DEFAULT_SUBSCRIBER_MSISDN
    imsi: str = DEFAULT_SUBSCRIBER_IMSI
    account: str = DEFAULT_SUBSCRIBER_ACCOUNT


def _txt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _sheet_rows(path: Path, sheet: str) -> list[list[Any]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise ValueError(f"sheet {sheet!r} not found in {path}")
        ws = wb[sheet]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _get(row: list[Any], idx: int | None) -> str:
    if idx is None:
        return ""
    if not isinstance(idx, int):
        raise TypeError(f"column index must be int, got {idx!r}")
    if idx < 0 or idx >= len(row):
        return ""
    return _txt(row[idx])


# Each section shape ends the scan with its own return.
def _section_bounds(  # pylint: disable=too-many-return-statements,too-many-branches
    rows: list[list[Any]],
    section: str,
    end: dict[str, Any],
    header_col: int = 1,
) -> tuple[int, int]:
    start = -1
    for i, r in enumerate(rows):
        if _get(r, header_col) == section:
            start = i
            break
    if start < 0:
        raise ValueError(f'section header "{section}" not found in column index {header_col}')

    mode = end.get("mode") or "empty_rest"
    if mode == "section_header":
        target = end.get("section_header")
        if not isinstance(target, str) or not target:
            raise ValueError('section_end.mode="section_header" requires `section_header`')
        for i in range(start + 1, len(rows)):
            if _get(rows[i], header_col) == target:
                return start, i
        return start, len(rows)
    if mode == "next_fre_numbers":
        for i in range(start + 1, len(rows)):
            if _get(rows[i], header_col).startswith("Fre Numbers "):
                return start, i
        return start, len(rows)
    if mode == "col_b_not_tc_prefix":
        tc_prefix = end.get("tc_prefix")
        if tc_prefix is None:
            tc_prefix = DEFAULT_CATALOG_TC_PREFIX
        for i in range(start + 1, len(rows)):
            b = _get(rows[i], header_col)
            if not b:
                continue
            if not b.startswith(str(tc_prefix)):
                return start, i
        return start, len(rows)
    if mode == "empty_rest":
        trailing_start = end.get("trailing_col_start", 2)
        trailing_end = end.get("trailing_col_end", 10)
        for i in range(start + 1, len(rows)):
            r = rows[i]
            b = _get(r, header_col)
            if not b:
                continue
            rest = "".join(_txt(x) for x in r[trailing_start:trailing_end])
            if rest == "":
                return start, i
        return start, len(rows)
    raise ValueError(f"unknown section_end.mode: {mode!r}")


TADIG_DIAL: dict[str, str] = {
    "BHR": "973",
    "KWT": "965",
    "OMN": "968",
    "QAT": "974",
    "ARE": "971",
    "BGD": "880",
    "EGY": "20",
    "IND": "91",
    "JOR": "962",
    "NPL": "977",
    "PAK": "92",
    "PHL": "63",
    "SDN": "249",
    "SUD": "249",
    "SYR": "963",
    "YEM": "967",
    "ETH": "251",
    "AFG": "93",
    "TUN": "216",
    "TUR": "90",
    "NGA": "234",
    "LKA": "94",
    "IDN": "62",
    "SOM": "252",
    "KEN": "254",
    "MAR": "212",
    "NER": "227",
    "UGA": "256",
    "TCD": "235",
    "DZA": "213",
    "GAB": "241",
    "JPN": "81",
    "ARM": "374",
    "CHE": "41",
    "BEL": "32",
    "PRT": "351",
    "CIV": "225",
    "GHA": "233",
    "IRQ": "964",
    "ZAF": "27",
    "SEN": "221",
    "ZWE": "263",
    "ROM": "40",
    "MRT": "222",
    "ZMB": "260",
    "LIE": "423",
    "ARG": "54",
    "SLE": "232",
    "COG": "242",
    "COD": "243",
    "MYS": "60",
    "CMR": "237",
    "KGZ": "996",
    "NLD": "31",
    "ALB": "355",
    "RUS": "7",
}
VLR_DIGITS = 15


def _vlr_for_tadig(tadig: str) -> str:
    prefix = (tadig or "")[:3].upper()
    dial = TADIG_DIAL.get(prefix, "")
    if not dial:
        return ""
    h = 0
    for ch in tadig:
        h = (h * 31 + ord(ch)) % 100_000_000
    tail = str(h).zfill(max(0, VLR_DIGITS - len(dial)))
    return dial + tail


_EXTRA_SOURCES = {
    "catalog_col": "catalog_col",
    "tadig_vlr": "tadig_vlr",
    "constant": "constant",
}


def _extra_value(column: dict[str, Any], row: list[Any]) -> str:
    source = column.get("source")
    if source == "catalog_col":
        return _get(row, column.get("catalog_col"))
    if source == "tadig_vlr":
        return _vlr_for_tadig(_get(row, column.get("catalog_col")))
    if source == "constant":
        return _txt(column.get("value"))
    raise ValueError(f"unknown extra_columns source: {source!r}")


# One keyword per catalog column; the section builds in one pass.
def build_catalog_section_rows(  # pylint: disable=too-many-arguments,too-many-locals
    *,
    catalog_path: Path,
    sheet: str,
    section_header: str,
    columns: dict[str, Any],
    usage_type: str,
    section_end: dict[str, Any] | None = None,
    direction: str | None = None,
    subscriber: CatalogSubscriberParams | None = None,
    b_override: str | None = None,
    tc_id_prefix_filter: str | None = None,
    extra_columns: list[dict[str, Any]] | None = None,
) -> list[list[Any]]:
    """Build schema-v2 AoA from one section of the QA rating catalog.

    `columns` maps logical field → 0-based catalog column index (or None):
    `tc_id` (required), `event_type`, `direction`, `rg`, `a`, `b`, `duration`,
    `price`.
    """
    end_cfg = section_end or {"mode": "empty_rest"}
    rows = _sheet_rows(catalog_path, sheet)
    start, end = _section_bounds(rows, section_header, end_cfg)
    subs = subscriber or CatalogSubscriberParams()
    extras = list(extra_columns or [])

    header = list(STD_HEADERS)
    # Insert extra columns before STATUS (index 12 in the standard header set).
    insert_at = header.index("STATUS")
    for col in extras:
        header.insert(insert_at, str(col["name"]))
        insert_at += 1

    out: list[list[Any]] = [header]
    row_id = 0
    tc_idx = columns["tc_id"]
    for i in range(start + 1, end):
        r = rows[i] if i < len(rows) else []
        tc_id = _get(r, tc_idx)
        if tc_id_prefix_filter and not tc_id.startswith(tc_id_prefix_filter):
            continue
        if not tc_id:
            continue
        b_val = b_override if b_override is not None else _get(r, columns.get("b"))
        if columns.get("b") is not None and b_override is None:
            if not b_val:
                continue
            if "X" in b_val or "x" in b_val:
                continue
        row_id += 1
        dir_value = direction if direction is not None else _get(r, columns.get("direction"))
        price = _get(r, columns.get("price"))
        base = [
            str(row_id),
            tc_id,
            subs.msisdn,
            subs.imsi,
            subs.account,
            usage_type,
            _get(r, columns.get("event_type")),
            dir_value or "",
            _get(r, columns.get("rg")),
            _get(r, columns.get("a")),
            b_val or "",
            _get(r, columns.get("duration")),
        ]
        extras_values = [_extra_value(col, r) for col in extras]
        tail = [
            "",  # STATUS
            "",  # ERROR DESC
            "",  # SESSION ID
            "",  # BUCKET
            price,  # EVENT COST ER
            "",  # EVENT COST AR
            "",  # EVENT COST AR (ND)
            "",  # TC STATUS
        ]
        out.append(base + extras_values + tail)
    if len(out) < 2:
        raise ValueError(f'no cases under section "{section_header}" in {sheet}')
    return out
