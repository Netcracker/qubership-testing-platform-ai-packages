"""Design-first suite discovery from rate plan (+ optional EventType catalog)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from openpyxl import load_workbook

from ddrs_compose.compose_readiness import sync_composable_flags
from ddrs_compose.defaults import (
    DEFAULT_SOURCE_COUNTRY,
    DEFAULT_SUBSCRIBER_ACCOUNT,
    DEFAULT_SUBSCRIBER_ACCOUNT_ALT_A,
    DEFAULT_SUBSCRIBER_IMSI,
    DEFAULT_SUBSCRIBER_IMSI_ALT_A,
    DEFAULT_SUBSCRIBER_MSISDN,
    DEFAULT_SUBSCRIBER_MSISDN_ALT_A,
)
from ddrs_compose.er_intl_voice import DEFAULT_GROUPS
from ddrs_compose.paths import RepoLayout

EVENT_CLASS_SHEET = "Eventclass"
RATING_ELEMENT_SHEET = "RatingElement"
COSTCODE_SHEET = "Costcode"


@dataclass
class RatePlanSummary:
    event_classes: set[str] = field(default_factory=set)
    rate_plans: set[str] = field(default_factory=set)
    charge_segments: set[str] = field(default_factory=set)
    banding_models: set[str] = field(default_factory=set)
    has_intl_cost_groups: bool = False

    @property
    def has_non_roaming_voice(self) -> bool:
        return any(
            ec.strip().lower() == "mo usage" for ec in self.event_classes
        ) and any("voice charges" in rp.lower() for rp in self.rate_plans)

    @property
    def has_roaming_voice(self) -> bool:
        return any(
            "roaming" in ec.lower() and "mo" in ec.lower() for ec in self.event_classes
        ) and any("roaming voice" in rp.lower() for rp in self.rate_plans)

    @property
    def has_roaming_data(self) -> bool:
        return any("roaming data" in ec.lower() for ec in self.event_classes) or any(
            "roaming data charges" in rp.lower() for rp in self.rate_plans
        )

    @property
    def has_domestic_data(self) -> bool:
        return any("mo data" in ec.lower() for ec in self.event_classes) or any(
            rp.lower().strip() == "data charges" for rp in self.rate_plans
        )

    @property
    def has_sms(self) -> bool:
        return any("sms charges" in rp.lower() for rp in self.rate_plans)

    @property
    def has_mt_voice(self) -> bool:
        return any(ec.strip().lower() == "mt usage" for ec in self.event_classes)


@dataclass
class DesignSuiteProposal:
    id: str
    bulk_folder: str
    variant: str
    kind: str
    mt: bool
    usage_types: list[str]
    event_type_names: list[str]
    design_filter: dict[str, Any]
    workbook_name: str
    er_profile_name: str
    er_profile_body: dict[str, Any]
    composable: bool
    family_status: str
    notes: str = ""

    def suite_bulk(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "mt": self.mt,
            "usage_types": self.usage_types,
            "family_folder": self.bulk_folder,
            "variant": self.variant,
            "family_status": self.family_status,
            "design_event_types": self.event_type_names,
        }


def auto_event_catalog_path(rate_plan: Path) -> Path | None:
    parent = rate_plan.resolve().parent
    for pattern in ("EventTypeDefinition*.xlsx", "EventType*.xlsx", "Event_Type*.xlsx"):
        hits = sorted(parent.glob(pattern))
        if hits:
            return hits[0]
    return None


def _txt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _parse_date(v: Any) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return int(
            datetime(v.year, v.month, v.day, tzinfo=timezone.utc).timestamp() * 1000
        )
    return None


def _is_active(end_val: Any, today_ms: int) -> bool:
    end_ms = _parse_date(end_val)
    if end_ms is None:
        return True
    return end_ms >= today_ms


def list_event_classes(rate_plan: Path) -> list[str]:
    path = rate_plan.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    names: list[str] = []
    seen: set[str] = set()
    if EVENT_CLASS_SHEET in wb.sheetnames:
        for row in wb[EVENT_CLASS_SHEET].iter_rows(min_row=2, values_only=True):
            if not row:
                continue
            name = _txt(row[0])
            if name and name.lower() not in seen:
                seen.add(name.lower())
                names.append(name)
    wb.close()
    return names


def load_rate_plan_summary(rate_plan: Path) -> RatePlanSummary:
    path = rate_plan.resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    summary = RatePlanSummary()
    today_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    try:
        if RATING_ELEMENT_SHEET in wb.sheetnames:
            for row in wb[RATING_ELEMENT_SHEET].iter_rows(min_row=2, values_only=True):
                if not row or not _txt(row[0]):
                    continue
                if len(row) > 3 and not _is_active(row[3], today_ms):
                    continue
                ec = _txt(row[1])
                if ec:
                    summary.event_classes.add(ec)
                if len(row) > 6:
                    seg = _txt(row[6])
                    if seg:
                        summary.charge_segments.add(seg)
                if len(row) > 18:
                    rp = _txt(row[18])
                    if rp:
                        summary.rate_plans.add(rp)
        if COSTCODE_SHEET in wb.sheetnames:
            want = {g.lower() for g in DEFAULT_GROUPS}
            for row in wb[COSTCODE_SHEET].iter_rows(min_row=2, values_only=True):
                if not row:
                    continue
                if len(row) > 8:
                    bm = _txt(row[8])
                    if bm:
                        summary.banding_models.add(bm)
                if len(row) > 5:
                    grp = _txt(row[5]).lower()
                    if grp in want:
                        summary.has_intl_cost_groups = True
    finally:
        wb.close()
    return summary


def _merge_event_labels(
    rate_plan_events: list[str],
    catalog_events: list[str] | None,
) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for source in (catalog_events or [], rate_plan_events):
        for name in source:
            key = name.lower()
            if key not in seen:
                seen.add(key)
                out.append(name)
    return out


def _intl_voice_profile_body() -> dict[str, Any]:
    return {
        "type": "rate-plan-intl-voice-pulse-v1",
        "rate_plan_workbook": "$design_sources.rate_plan_workbook",
        "source_country": DEFAULT_SOURCE_COUNTRY,
        "event_class": "MO Usage",
        "rate_plan": "Voice Charges",
        "costing_rule_match": "Voice International - Pulse",
        "scaling_units_divisor": 30,
        "usage_type": "International Voice",
        "event_type": "Voice",
        "direction": "MO",
        "subscriber": {
            "msisdn": DEFAULT_SUBSCRIBER_MSISDN,
            "imsi": DEFAULT_SUBSCRIBER_IMSI,
            "account": DEFAULT_SUBSCRIBER_ACCOUNT,
        },
        "groups": list(DEFAULT_GROUPS),
    }


def _costcode_profile_body(
    design_filter: dict[str, Any], **fields: Any
) -> dict[str, Any]:
    return {
        "type": "rate-plan-costcode-pulse-v1",
        "rate_plan_workbook": "$design_sources.rate_plan_workbook",
        "design_filter": design_filter,
        **fields,
    }


def _rating_band_profile_body(
    design_filter: dict[str, Any], **fields: Any
) -> dict[str, Any]:
    return {
        "type": "rate-plan-rating-band-v1",
        "rate_plan_workbook": "$design_sources.rate_plan_workbook",
        "design_filter": design_filter,
        **fields,
    }


@dataclass(frozen=True)
class _SuiteRule:
    id: str
    bulk_folder: str
    variant: str
    kind: str
    mt: bool
    default_usage_types: list[str]
    product_event_types: list[str]
    design_filter: dict[str, Any]
    workbook_name: str
    er_profile_name: str
    composable: bool
    profile_factory: Callable[[dict[str, Any]], dict[str, Any]]
    match: Callable[[RatePlanSummary], bool]

    def applies(self, summary: RatePlanSummary) -> bool:
        return self.match(summary)


_SUITE_RULES: list[_SuiteRule] = [
    _SuiteRule(
        id="voice-international",
        bulk_folder="voice-international",
        variant="voice-international",
        kind="voice",
        mt=False,
        default_usage_types=["International Voice"],
        product_event_types=["Mobile Voice", "Voice"],
        design_filter={
            "event_class": "MO Usage",
            "rate_plan": "Voice Charges",
            "banding_model": "Non-Roaming Banding model",
            "costing_rule_match": "Voice International - Pulse",
        },
        workbook_name="international-voice.xlsx",
        er_profile_name="international_voice",
        composable=True,
        profile_factory=lambda df: {**_intl_voice_profile_body(), "design_filter": df},
        match=lambda s: s.has_non_roaming_voice and s.has_intl_cost_groups,
    ),
    _SuiteRule(
        id="voice-domestic",
        bulk_folder="voice-domestic",
        variant="voice-domestic",
        kind="voice",
        mt=False,
        default_usage_types=["Voice"],
        product_event_types=["Mobile Voice", "Voice"],
        design_filter={
            "event_class": "MO Usage",
            "rate_plan": "Voice Charges",
            "banding_model": "Non-Roaming Banding model",
        },
        workbook_name="fre-numbers-voice.xlsx",
        er_profile_name="domestic_voice",
        composable=True,
        profile_factory=lambda df: _costcode_profile_body(
            df,
            usage_type="Voice",
            event_type="Voice",
            direction="MO",
            event_class="MO Usage",
            rate_plan="Voice Charges",
            banding_model_contains="Non-Roaming",
            cost_groups=["Free Serv number", "Free Serv Number"],
            default_cost_band="Special numbers 9200XXXXX",
            costing_rule_match="Voice National - Pulse",
            scaling_units_divisor=30,
            default_pulse=30,
            tc_id_prefix="FRE_VMO_",
            case_selection={
                "exclude_b_regex": "[Xx]",
                "sample_mode": "spread",
            },
            subscriber={
                "msisdn": DEFAULT_SUBSCRIBER_MSISDN,
                "imsi": DEFAULT_SUBSCRIBER_IMSI,
                "account": DEFAULT_SUBSCRIBER_ACCOUNT,
            },
        ),
        match=lambda s: s.has_non_roaming_voice,
    ),
    _SuiteRule(
        id="voice-roaming",
        bulk_folder="voice-roaming",
        variant="voice-roaming",
        kind="voice",
        mt=False,
        default_usage_types=["Roaming Voice"],
        product_event_types=["Roaming Voice"],
        design_filter={
            "event_class": "MO Roaming",
            "rate_plan": "Roaming Voice Charges",
            "banding_model": "Roaming Banding model",
        },
        workbook_name="roaming-voice.xlsx",
        er_profile_name="roaming_voice",
        composable=True,
        profile_factory=lambda df: _rating_band_profile_body(
            df,
            usage_type="Roaming Voice",
            event_type="Voice",
            direction="MO",
            event_class="MO Roaming",
            rate_plan="Roaming Voice Charges",
            costing_rule_match="Voice Roaming",
            scaling_units_divisor=30,
            default_pulse=60,
            tc_id_prefix="ROAM_VMO_",
            b_empty=False,
            b_from_subscriber_msisdn=True,
            subscriber={
                "msisdn": DEFAULT_SUBSCRIBER_MSISDN_ALT_A,
                "imsi": DEFAULT_SUBSCRIBER_IMSI_ALT_A,
                "account": DEFAULT_SUBSCRIBER_ACCOUNT_ALT_A,
            },
        ),
        match=lambda s: s.has_roaming_voice,
    ),
    _SuiteRule(
        id="voice-mt",
        bulk_folder="voice-mt",
        variant="voice-mt",
        kind="voice",
        mt=True,
        default_usage_types=["Voice MT"],
        product_event_types=["Mobile Voice", "Voice"],
        design_filter={"event_class": "MT Usage", "rate_plan": "Voice Charges"},
        workbook_name="voice-mt.xlsx",
        er_profile_name="voice_mt",
        composable=True,
        profile_factory=lambda df: _rating_band_profile_body(
            df,
            usage_type="Voice MT",
            event_type="Voice",
            direction="MT",
            event_class="MT Usage",
            rate_plan="Voice Charges",
            costing_rule_match="Voice National - Pulse",
            scaling_units_divisor=30,
            default_pulse=30,
            tc_id_prefix="MT_V_",
            b_empty=False,
            b_from_subscriber_msisdn=True,
        ),
        match=lambda s: s.has_mt_voice,
    ),
    _SuiteRule(
        id="data-domestic",
        bulk_folder="data-domestic",
        variant="data-domestic",
        kind="data",
        mt=False,
        default_usage_types=["Data"],
        product_event_types=["Mobile Data", "Data"],
        design_filter={"event_class": "MO Data", "rate_plan": "Data Charges"},
        workbook_name="data-domestic.xlsx",
        er_profile_name="data_domestic",
        composable=True,
        profile_factory=lambda df: _rating_band_profile_body(
            df,
            usage_type="Data",
            event_type="Data",
            direction="MO",
            event_class="MO Data",
            rate_plan="Data Charges",
            costing_rule_match="Data - Costing",
            scaling_units_divisor=131072,
            default_pulse=131072,
            tc_id_prefix="DATA_",
            b_empty=True,
        ),
        match=lambda s: s.has_domestic_data,
    ),
    _SuiteRule(
        id="data-roaming",
        bulk_folder="data-roaming",
        variant="data-roaming",
        kind="data",
        mt=False,
        default_usage_types=["Roaming Data"],
        product_event_types=["Roaming Data", "Mobile Data"],
        design_filter={
            "event_class": "Roaming Data",
            "rate_plan": "Roaming Data Charges",
        },
        workbook_name="data-roaming.xlsx",
        er_profile_name="data_roaming",
        composable=True,
        profile_factory=lambda df: _rating_band_profile_body(
            df,
            usage_type="Roaming Data",
            event_type="Data",
            direction="MO",
            event_class="Roaming Data",
            rate_plan="Roaming Data Charges",
            costing_rule_match="Data Roaming",
            scaling_units_divisor=131072,
            default_pulse=131072,
            tc_id_prefix="RDATA_",
            b_empty=True,
        ),
        match=lambda s: s.has_roaming_data,
    ),
    _SuiteRule(
        id="sms",
        bulk_folder="sms",
        variant="sms",
        kind="sms",
        mt=False,
        default_usage_types=["SMS"],
        product_event_types=["SMS"],
        design_filter={"rate_plan": "SMS Charges"},
        workbook_name="sms-usages.xlsx",
        er_profile_name="sms_national",
        composable=True,
        profile_factory=lambda df: _rating_band_profile_body(
            df,
            usage_type="SMS",
            event_type="SMS",
            direction="MO",
            event_class="MO Usage",
            rate_plan="SMS Charges",
            costing_rule_match="Default  Costing",
            scaling_units_divisor=1,
            default_pulse=1,
            tc_id_prefix="SMS_",
            b_empty=False,
            b_from_subscriber_msisdn=True,
        ),
        match=lambda s: s.has_sms,
    ),
]


def propose_suites_from_design(
    rate_plan: Path,
    *,
    catalog_event_types: list[str] | None = None,
) -> tuple[list[DesignSuiteProposal], RatePlanSummary, list[str]]:
    """Return suites implied by the rate plan (not from pre-existing family.json)."""
    summary = load_rate_plan_summary(rate_plan)
    rate_events = list_event_classes(rate_plan)
    event_labels = _merge_event_labels(rate_events, catalog_event_types)

    proposals: list[DesignSuiteProposal] = []
    for rule in _SUITE_RULES:
        if not rule.applies(summary):
            continue
        usage_types = list(rule.default_usage_types)
        event_names = [e for e in rule.product_event_types if e]
        if catalog_event_types:
            extra = [
                e
                for e in catalog_event_types
                if any(token in e.lower() for token in ("voice", "data", "sms", "roam"))
            ]
            for e in extra:
                if e not in event_names:
                    event_names.append(e)

        body = rule.profile_factory(dict(rule.design_filter))
        proposals.append(
            DesignSuiteProposal(
                id=rule.id,
                bulk_folder=rule.bulk_folder,
                variant=rule.variant,
                kind=rule.kind,
                mt=rule.mt,
                usage_types=usage_types,
                event_type_names=event_names,
                design_filter=dict(rule.design_filter),
                workbook_name=rule.workbook_name,
                er_profile_name=rule.er_profile_name,
                er_profile_body=body,
                composable=rule.composable,
                family_status="derived",
                notes="" if rule.composable else f"compose pending: {body['type']}",
            )
        )
    return proposals, summary, event_labels


def proposals_to_draft_payload(
    layout: RepoLayout,
    proposals: list[DesignSuiteProposal],
    *,
    design_sources: dict[str, Any],
    event_labels: list[str],
    summary: RatePlanSummary,
) -> tuple[
    list[dict[str, Any]], dict[str, dict[str, Any]], list[str], list[str], list[str]
]:
    suites: list[dict[str, Any]] = []
    er_profiles: dict[str, dict[str, Any]] = {}
    pending_compose: list[str] = []
    composable: list[str] = []
    notes: list[str] = []

    if not proposals:
        notes.append(
            "Rate plan did not match any suite rules — check RatingElement / Costcode sheets "
            "or extend rate_plan_discover._SUITE_RULES"
        )

    notes.append(
        f"Design scan: {len(summary.event_classes)} event classes, "
        f"{len(summary.rate_plans)} rate plan names in active RatingElement rows"
    )
    if event_labels:
        preview = ", ".join(event_labels[:12])
        if len(event_labels) > 12:
            preview += ", …"
        notes.append(f"Event types (catalog + Eventclass): {preview}")

    for p in proposals:
        body = dict(p.er_profile_body)
        sync_composable_flags(body)
        er_profiles[p.er_profile_name] = body
        if body.get("composable"):
            composable.append(p.id)
        else:
            pending_compose.append(p.id)
            reason = (
                body.get("compose_block_reason")
                or f"compose pending: {body.get('type')}"
            )
            notes.append(f"{p.id}: {reason}")
        rel_wb = (
            layout.workspace_input(p.workbook_name)
            .relative_to(layout.repo_root)
            .as_posix()
        )
        suites.append(
            {
                "id": p.id,
                "row_identity": "tc_id",
                "design_filter": p.design_filter,
                "bulk": p.suite_bulk(),
                "er_profile": p.er_profile_name,
                "workbook": {"output": rel_wb, "on_update_default": "full_replace"},
            }
        )
        if p.notes and p.id not in pending_compose:
            notes.append(f"{p.id}: {p.notes}")

    return suites, er_profiles, composable, pending_compose, notes
