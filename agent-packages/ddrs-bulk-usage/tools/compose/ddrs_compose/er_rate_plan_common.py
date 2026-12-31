# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# The similar blocks across the rate-plan helper copies are follow-up dedup work.
# pylint: disable=missing-function-docstring,duplicate-code
"""Shared rate-plan workbook parsing for compose strategies."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

HEADERS = [
    "ID",
    "TC ID",
    "CALLING NUMBER",
    "IMSI",
    "ACCOUNT NUMBER",
    "USAGE TYPE",
    "EVENT TYPE",
    "DIRECTION",
    "RG",
    "A",
    "B",
    "DURATION",
    "STATUS",
    "ERROR DESC",
    "SESSION ID",
    "BUCKET",
    "EVENT COST ER",
    "EVENT COST AR",
    "EVENT COST AR (ND)",
    "TC STATUS",
]


def today_utc_ms() -> int:
    now = datetime.now(timezone.utc)
    return int(datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp() * 1000)


def parse_date(v: Any) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return int(datetime(v.year, v.month, v.day, tzinfo=timezone.utc).timestamp() * 1000)
    s = str(v).strip()
    if not s:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s[:10] if fmt == "%Y-%m-%d" else s, fmt)
            return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
        except ValueError:
            continue
    return None


def is_active(end_val: Any, today_ms: int) -> bool:
    end_ms = parse_date(end_val)
    if end_ms is None:
        return True
    return end_ms >= today_ms


def txt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def rows_of(wb: Any, name: str) -> list[list[Any]]:
    if name not in wb.sheetnames:
        raise ValueError(f"sheet {name!r} not found")
    ws = wb[name]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def pulse_from_costing(costing_rows: list[list[Any]], match: str, default: int = 60) -> int:
    needle = match.lower()
    for r in costing_rows[1:]:
        if needle in txt(r[0]).lower():
            if len(r) > 5:
                n = int(float(txt(r[5]) or "0"))
                if n > 0:
                    return n
            break
    return default


def normalize_b(value: Any) -> str:
    r"""Return a digits-only string suitable for workbook column `B`.

    Runner contract (atp3-ddrs-runner/README.md: "Workbook columns"): when the
    bulk family template uses ``CALLED_PARTY`` or ``CALLING_PARTY`` the value
    of ``B`` must match ``\\d+``. Costcodes in rate plans often carry a leading
    ``+`` for short-number ranges; alphanumeric codes (intl group codes like
    ``MARM3``) are valid rate-plan identifiers but cannot be a Diameter party.

    Rules:
      - ``None``/empty -> ``""``
      - strip surrounding whitespace, strip single leading ``+``
      - if the remainder is non-empty and purely digits -> return it
      - otherwise -> ``""`` (caller decides to drop or substitute)
    """
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    text = text.removeprefix("+")
    return text if text.isdigit() else ""


def normalise_er(catalog_rate: Any, *, pulse: int, scaling_units_divisor: int) -> str:
    raw = str(catalog_rate).replace(",", "")
    try:
        n = float(raw)
    except ValueError:
        return ""
    factor = pulse / scaling_units_divisor
    return str(round(n * factor, 6)).rstrip("0").rstrip(".") or "0"
