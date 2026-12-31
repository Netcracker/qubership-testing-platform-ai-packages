"""Lint bulk family templates without ddrs.pyz (stdlib only).

Mirrors checks described in ddrs-adapt-template/SKILL.md Step 4-5.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

FAMILY_FILE = "family.json"
SCENARIO_TEMPLATE = "scenario.xml.tpl"
CONF_TEMPLATE = "conf.client.xml.tpl"

FAMILY_KEYS = frozenset({"kind", "mt", "variants"})
VARIANT_KEYS = frozenset({"usage_types", "values"})
VARIANT_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
PARAMETER_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
TOKEN = re.compile(r"@@([A-Z][A-Z0-9_]*)@@")
KINDS = frozenset({"voice", "data", "sms"})

OCTET_TOKENS = frozenset(
    {
        "OCTETS_U_TOTAL",
        "OCTETS_U_INPUT",
        "OCTETS_U_OUTPUT",
        "OCTETS_T_TOTAL",
        "OCTETS_T_INPUT",
        "OCTETS_T_OUTPUT",
    }
)
COMMON_TOKENS = frozenset(
    {
        "SESSION_ID",
        "DESTINATION_HOST",
        "DESTINATION_PORT",
        "EVENT_TS_I",
        "CALL_TIMEOUT_MS",
        "MSISDN",
        "CALLING_PARTY",
        "CALLED_PARTY",
        "IMSI",
        "RATING_GROUP",
    }
)
KIND_TOKENS = {
    "voice": COMMON_TOKENS | {"EVENT_TS_U", "EVENT_TS_T", "CC_TIME"},
    "data": COMMON_TOKENS | {"EVENT_TS_U", "EVENT_TS_T"} | OCTET_TOKENS,
    "sms": COMMON_TOKENS,
}
RUNNER_TOKENS = frozenset().union(*KIND_TOKENS.values())
CCR_NAMES = {"1": "CCR-I", "2": "CCR-U", "3": "CCR-T", "4": "CCR-E"}


def _err(problems: list[str], message: str) -> None:
    problems.append(message)


def _tokens_in(text: str) -> set[str]:
    return set(TOKEN.findall(text))


def _ccr_sequence(scenario_text: str, problems: list[str]) -> tuple[str, ...]:
    try:
        root = ET.fromstring(TOKEN.sub("0", scenario_text))
    except ET.ParseError as exc:
        _err(
            problems,
            f"scenario.xml.tpl is not XML after replacing tokens with 0: {exc}",
        )
        return ()
    sequence: list[str] = []
    for traffic in root.iter("traffic"):
        for send in traffic.findall("send"):
            for command in send.findall("command"):
                if command.get("name") != "CCR":
                    continue
                req_type = "?"
                for avp in command.iter("avp"):
                    if avp.get("name") == "CC-Request-Type":
                        req_type = avp.get("value", "?")
                        break
                sequence.append(req_type)
    return tuple(sequence)


# One pass over the family tree; each checked artifact has its own branches and returns.
def lint_family_dir(  # pylint: disable=too-many-return-statements,too-many-branches,too-many-locals,too-many-statements
    family_dir: Path,
    variant: str | None = None,
) -> list[str]:
    """Check family.json and its templates for gaps that adapt-template would hit later."""
    problems: list[str] = []
    family_dir = family_dir.resolve()
    family_path = family_dir / FAMILY_FILE
    scenario_path = family_dir / SCENARIO_TEMPLATE
    conf_path = family_dir / CONF_TEMPLATE

    if not family_path.is_file():
        _err(problems, f"missing {FAMILY_FILE}")
        return problems
    if not scenario_path.is_file():
        _err(problems, f"missing {SCENARIO_TEMPLATE}")
        return problems

    try:
        document = json.loads(family_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _err(problems, f"{FAMILY_FILE} is not valid JSON: {exc}")
        return problems

    if not isinstance(document, dict):
        _err(problems, f"{FAMILY_FILE} must be a JSON object")
        return problems
    extra = set(document) - FAMILY_KEYS
    if extra:
        _err(
            problems,
            f"{FAMILY_FILE} has unknown top-level keys: {', '.join(sorted(extra))}",
        )

    kind = document.get("kind")
    if kind not in KINDS:
        _err(problems, f'{FAMILY_FILE}: "kind" must be one of voice, data, sms')
    mt = document.get("mt")
    if not isinstance(mt, bool):
        _err(problems, f'{FAMILY_FILE}: "mt" must be true or false')

    variants = document.get("variants")
    if not isinstance(variants, dict) or not variants:
        _err(problems, f'{FAMILY_FILE}: "variants" must be a non-empty object')
        return problems

    if variant is not None:
        if variant not in variants:
            _err(problems, f"variant {variant!r} not in {FAMILY_FILE}")
            return problems
        variants = {variant: variants[variant]}

    scenario_tpl = scenario_path.read_text(encoding="utf-8")
    conf_tpl = ""
    if conf_path.is_file():
        conf_tpl = conf_path.read_text(encoding="utf-8")

    for name, spec in variants.items():
        where = f"variants.{name}"
        if not VARIANT_NAME.fullmatch(name):
            _err(problems, f"{where}: name must match [a-z0-9][a-z0-9-]*")
            continue
        if not isinstance(spec, dict):
            _err(problems, f"{where}: must be an object")
            continue
        extra_v = set(spec) - VARIANT_KEYS
        if extra_v:
            _err(problems, f"{where}: unknown keys: {', '.join(sorted(extra_v))}")
        usage_types = spec.get("usage_types")
        if not isinstance(usage_types, list) or not usage_types:
            _err(problems, f'{where}: "usage_types" must be a non-empty list')
        values = spec.get("values", {})
        if not isinstance(values, dict):
            _err(problems, f"{where}: values must be an object")
            continue
        for key, val in values.items():
            if not PARAMETER_NAME.fullmatch(key):
                _err(problems, f"{where}.values.{key}: key must be UPPER_CASE")
            if not isinstance(val, (str, int)) or isinstance(val, bool):
                _err(problems, f"{where}.values.{key}: value must be string or integer")

        effective_kind = kind if kind in KINDS else "voice"
        allowed = KIND_TOKENS[effective_kind] | set(values.keys())
        tokens = _tokens_in(scenario_tpl) | _tokens_in(conf_tpl)
        unknown = sorted(tokens - allowed)
        if unknown:
            _err(problems, f"unknown token(s) for variant {name}: {', '.join(unknown)}")
        clash = sorted(k for k in values if k in RUNNER_TOKENS and k != "RATING_GROUP")
        if clash:
            _err(problems, f"values of {name} repeat runner token(s): {', '.join(clash)}")
        if effective_kind == "voice" and "CC_TIME" not in tokens:
            _err(problems, f"voice template must use @@CC_TIME@@ (variant {name})")
        if effective_kind == "data" and "OCTETS_T_TOTAL" not in tokens:
            _err(problems, f"data template must use @@OCTETS_T_TOTAL@@ (variant {name})")

    sequence = _ccr_sequence(scenario_tpl, problems)
    if sequence and any(step not in CCR_NAMES for step in sequence):
        _err(problems, f"CCR CC-Request-Type sequence invalid: {', '.join(sequence)}")

    return problems


def main(argv: list[str] | None = None) -> int:
    """Print the lint problems to stderr and exit 0 when none."""
    parser = argparse.ArgumentParser(description="Lint bulk family.json and scenario.xml.tpl without ddrs.pyz.")
    parser.add_argument(
        "--family-dir",
        type=Path,
        required=True,
        help="shared-ddrs/bulk/<family> folder",
    )
    parser.add_argument("--variant", help="lint only this variant name from family.json")
    args = parser.parse_args(argv)

    if not args.family_dir.is_dir():
        print(f"{args.family_dir} is not a directory", file=sys.stderr)
        return 2

    problems = lint_family_dir(args.family_dir, args.variant)
    if problems:
        for line in problems:
            print(line, file=sys.stderr)
        return 1
    print(f"ok: {args.family_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
