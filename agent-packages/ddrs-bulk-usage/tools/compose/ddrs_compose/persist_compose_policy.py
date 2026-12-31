# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-function-docstring
"""Persist compose row policy into bulk-rating-filters.md after user confirmation."""

from __future__ import annotations

import re
from pathlib import Path

VALID_ROW_SELECTION = frozenset({"shorten", "full"})


def _set_compose_policy_line(lines: list[str], key: str, value: str) -> list[str]:
    key_lower = key.lower()
    out: list[str] = []
    in_policy = False
    replaced = False
    for line in lines:
        stripped = line.strip().lower()
        if stripped.startswith("## compose policy"):
            in_policy = True
            out.append(line)
            continue
        if in_policy and stripped.startswith("## "):
            if not replaced:
                out.append(f"{key}: {value}")
                replaced = True
            in_policy = False
        if in_policy and stripped.startswith(f"{key_lower}:"):
            out.append(f"{key}: {value}")
            replaced = True
            continue
        out.append(line)
    if not replaced:
        if not any(ln.strip().lower().startswith("## compose policy") for ln in out):
            out.extend(["", "## Compose policy", ""])
        else:
            idx = next(i for i, ln in enumerate(out) if ln.strip().lower().startswith("## compose policy"))
            out.insert(idx + 1, "")
        out.append(f"{key}: {value}")
    return out


# One pass over the markdown lines; the suite block and the key have their branches.
def _set_suite_override(  # pylint: disable=too-many-branches,too-many-locals,too-many-statements
    lines: list[str],
    suite_id: str,
    key: str,
    value: str,
) -> list[str]:
    header = f"### {suite_id}"
    out: list[str] = []
    in_overrides = False
    in_suite = False
    suite_replaced = False
    entry = f"- {key}: {value}"
    i = 0
    while i < len(lines):
        line = lines[i]
        low = line.strip().lower()
        if low.startswith("## per suite overrides"):
            in_overrides = True
            out.append(line)
            i += 1
            continue
        if in_overrides and low.startswith("## ") and not low.startswith("###"):
            if in_suite and not suite_replaced:
                out.append(entry)
            in_overrides = False
            in_suite = False
        if in_overrides and line.strip() == header:
            in_suite = True
            suite_replaced = False
            out.append(line)
            i += 1
            continue
        if in_suite:
            if re.match(r"^-\s*row_selection\s*:", line.strip(), re.IGNORECASE):
                out.append(entry)
                suite_replaced = True
                i += 1
                continue
            if line.strip().startswith("### "):
                if not suite_replaced:
                    out.append(entry)
                in_suite = line.strip() == header
                suite_replaced = False
                if in_suite:
                    out.append(line)
                    i += 1
                    continue
        out.append(line)
        i += 1
    if in_suite and not suite_replaced:
        out.append(entry)

    if not any(ln.strip() == header for ln in out):
        if not any(ln.strip().lower().startswith("## per suite overrides") for ln in out):
            out.extend(["", "## Per suite overrides", "", header, entry, ""])
        else:
            # Insert at the end of the overrides section: before the next "## "
            # section that follows the overrides header, else at end of file.
            idx = len(out)
            seen_overrides = False
            for j, ln in enumerate(out):
                low = ln.strip().lower()
                if low.startswith("## per suite overrides"):
                    seen_overrides = True
                    continue
                if seen_overrides and low.startswith("## ") and not low.startswith("###"):
                    idx = j
                    break
            block = [header, "", entry]
            if idx > 0 and out[idx - 1].strip():
                block.insert(0, "")
            if idx < len(out):
                block.append("")
            out[idx:idx] = block
    return out


def persist_compose_policy(
    filters_path: Path,
    *,
    row_selection: str,
    suite_ids: list[str] | None = None,
    enable_persisted_flag: bool = True,
) -> None:
    if row_selection not in VALID_ROW_SELECTION:
        raise ValueError(f"row_selection must be shorten or full, got {row_selection!r}")

    text = filters_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    lines = _set_compose_policy_line(lines, "row_selection", row_selection)
    if enable_persisted_flag:
        lines = _set_compose_policy_line(lines, "use_persisted_compose_policy", "true")

    targets = suite_ids or []
    for sid in targets:
        lines = _set_suite_override(lines, sid, "row_selection", row_selection)

    filters_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
