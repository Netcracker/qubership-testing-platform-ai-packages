# The package documents behavior in its docs/ pages and SKILL.md files, not per-function docstrings.
# pylint: disable=missing-class-docstring,missing-function-docstring
"""Extract QA natural-language intent from bulk-rating-filters.md and maintain compiled metadata."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ddrs_compose.bulk_rating_filters import FILTERS_FILENAME

QA_INTENT_SCOPE_SECTION = "qa intent — scope"
QA_INTENT_ER_SECTION = "qa intent — er"
COMPILED_METADATA_SECTION = "compiled metadata"
PER_SUITE_OVERRIDES_SECTION = "per suite overrides"


@dataclass
class QaIntent:
    scope_lines: list[str] = field(default_factory=list)
    suite_er: dict[str, list[str]] = field(default_factory=dict)
    raw_scope: str = ""
    raw_er: str = ""


@dataclass
class CompiledMetadata:
    intent_scope_sha256: str = ""
    intent_er_sha256: str = ""
    compiled_at: str = ""

    def is_empty(self) -> bool:
        return not self.intent_scope_sha256 and not self.intent_er_sha256


def _norm_section(title: str) -> str:
    return title.strip().lower()


def extract_qa_intent(path: Path) -> QaIntent:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    out = QaIntent()
    section: str | None = None
    current_suite: str | None = None
    scope_buf: list[str] = []
    er_bufs: dict[str, list[str]] = {}

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("###"):
            section = _norm_section(stripped[3:])
            current_suite = None
            continue
        if stripped.startswith("### ") and section == QA_INTENT_ER_SECTION:
            current_suite = stripped[4:].strip()
            er_bufs.setdefault(current_suite, [])
            continue
        if section == QA_INTENT_SCOPE_SECTION:
            if stripped:
                scope_buf.append(stripped)
        elif section == QA_INTENT_ER_SECTION and current_suite and stripped:
            er_bufs[current_suite].append(stripped)

    out.scope_lines = scope_buf
    out.suite_er = er_bufs
    out.raw_scope = "\n".join(scope_buf)
    parts = [f"### {k}\n" + "\n".join(v) for k, v in sorted(er_bufs.items())]
    out.raw_er = "\n".join(parts)
    return out


def intent_fingerprints(intent: QaIntent) -> tuple[str, str]:
    scope_sha = hashlib.sha256(intent.raw_scope.encode("utf-8")).hexdigest()[:16]
    er_sha = hashlib.sha256(intent.raw_er.encode("utf-8")).hexdigest()[:16]
    return scope_sha, er_sha


def read_compiled_metadata(path: Path) -> CompiledMetadata:
    meta = CompiledMetadata()
    if not path.is_file():
        return meta
    text = path.read_text(encoding="utf-8")
    section: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("###"):
            section = _norm_section(stripped[3:])
            continue
        if section != COMPILED_METADATA_SECTION:
            continue
        if ":" not in stripped:
            continue
        k, v = stripped.split(":", 1)
        key = k.strip().lower()
        val = v.strip()
        if key == "intent_scope_sha256":
            meta.intent_scope_sha256 = val
        elif key == "intent_er_sha256":
            meta.intent_er_sha256 = val
        elif key == "compiled_at":
            meta.compiled_at = val
    return meta


def write_compiled_metadata(
    path: Path,
    *,
    intent_scope_sha256: str,
    intent_er_sha256: str,
    compiled_at: str | None = None,
) -> None:
    when = compiled_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = path.read_text(encoding="utf-8")
    block = "\n".join(
        [
            "## Compiled metadata",
            "",
            "Agent-maintained; QA does not edit. Re-stamp after updating compiled sections.",
            "",
            f"intent_scope_sha256: {intent_scope_sha256}",
            f"intent_er_sha256: {intent_er_sha256}",
            f"compiled_at: {when}",
            "",
        ]
    )
    pattern = re.compile(
        r"^## Compiled metadata\s*$[\s\S]*?(?=^## |\Z)",
        re.MULTILINE | re.IGNORECASE,
    )
    if pattern.search(text):
        text = pattern.sub(block, text, count=1)
    else:
        if not text.endswith("\n"):
            text += "\n"
        text += "\n" + block
    path.write_text(text, encoding="utf-8")


def intent_staleness_warnings(path: Path) -> list[str]:
    if not path.is_file():
        return []
    intent = extract_qa_intent(path)
    meta = read_compiled_metadata(path)
    if not intent.raw_scope and not intent.raw_er:
        return []
    if meta.is_empty():
        return [
            "QA intent is present but Compiled metadata is empty — agent must compile executable sections in this run"
        ]
    scope_sha, er_sha = intent_fingerprints(intent)
    warns: list[str] = []
    if intent.raw_scope and meta.intent_scope_sha256 and meta.intent_scope_sha256 != scope_sha:
        warns.append("QA intent — scope changed since last compile — agent must refresh compiled layer 1")
    if intent.raw_er and meta.intent_er_sha256 and meta.intent_er_sha256 != er_sha:
        warns.append("QA intent — ER changed since last compile — agent must refresh per-suite overrides")
    return warns


def _merge_suite_bullets(existing: list[str], patch: dict[str, Any]) -> list[str]:
    keyed: dict[str, str] = {}
    for line in existing:
        if line.strip().startswith("- ") and ":" in line:
            raw = line.strip().lstrip("-").strip()
            k, v = raw.split(":", 1)
            keyed[k.strip()] = v.strip()
    for k, v in patch.items():
        if v is None:
            keyed.pop(k, None)
        else:
            keyed[k] = str(v).strip()
    return [f"- {k}: {keyed[k]}" for k in sorted(keyed.keys())]


def _find_suite_override_range(lines: list[str], suite_id: str) -> tuple[int, int, list[str]]:
    section: str | None = None
    header_idx: int | None = None
    body_lines: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("## ") and not stripped.startswith("###"):
            if header_idx is not None:
                return header_idx, i, body_lines
            section = _norm_section(stripped[3:])
            continue
        if section != PER_SUITE_OVERRIDES_SECTION:
            continue
        if stripped.startswith("### "):
            if header_idx is not None:
                return header_idx, i, body_lines
            if stripped[4:].strip() == suite_id:
                header_idx = i
                body_lines = []
            continue
        if header_idx is not None:
            if stripped.startswith(("|", "---")) or not stripped:
                continue
            if stripped.startswith("- "):
                body_lines.append(stripped)
    if header_idx is not None:
        return header_idx, len(lines), body_lines
    raise ValueError(f"suite {suite_id!r} not found under Per suite overrides")


def apply_suite_compiled_patch(path: Path, suite_id: str, entries: dict[str, Any]) -> None:
    """Merge keys into ### suite_id under Per suite overrides."""
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        header_idx, end_idx, suite_lines = _find_suite_override_range(lines, suite_id)
    except ValueError:
        ensure_suite_override_section(path, suite_id)
        lines = path.read_text(encoding="utf-8").splitlines()
        header_idx, end_idx, suite_lines = _find_suite_override_range(lines, suite_id)
    new_bullets = _merge_suite_bullets(suite_lines, entries)
    new_block = [f"### {suite_id}", ""] + new_bullets + [""]
    new_lines = lines[:header_idx] + new_block + lines[end_idx:]
    path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def ensure_suite_override_section(path: Path, suite_id: str) -> None:
    """Append empty ### suite under Per suite overrides if missing."""
    text = path.read_text(encoding="utf-8")
    marker = f"### {suite_id}"
    if any(line.strip() == marker for line in text.splitlines()):
        return
    idx = text.lower().find("## per suite overrides")
    if idx < 0:
        raise ValueError("Per suite overrides section not found")
    insertion = f"\n### {suite_id}\n\n"
    rest = text[idx:]
    end = rest.find("\n## ", 1)
    if end < 0:
        text = text.rstrip() + insertion
    else:
        pos = idx + end
        text = text[:pos] + insertion + text[pos:]
    path.write_text(text, encoding="utf-8")


def filters_path_from_repo(repo_root: Path) -> Path:
    return repo_root / "ddrs-bulk-usage" / "tests-ddrs" / "design" / FILTERS_FILENAME
