"""
Infrastructure Sizing Engine — rule-based BOM and sizing report for presales proposals.

Estimates network infrastructure quantities from confirmed and partial client requirements
without pricing. Outputs align with senior presales engineering practice at Prologic.
"""

from __future__ import annotations

import math
import re
from typing import Any

from services.presales_analysis_service import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DISCOVERY_PHASE_LABEL,
    HARDWARE_SIZING_MAP,
    MISSING_CONFIRMED,
    PRELIMINARY_ONLY_LABEL,
    _is_missing_value,
    _parse_int,
    can_recommend_exact_hardware,
    classify_project,
)

CONFIDENCE_LABELS = (CONFIDENCE_HIGH, CONFIDENCE_MEDIUM, CONFIDENCE_LOW)

PRODUCT_PLATFORMS: dict[str, dict[str, str]] = {
    "Small": {
        "Firewalls": "FortiGate 60F class NGFW",
        "Core Switches": "Cisco Catalyst 9200 series (core/access)",
        "Access Switches": "Cisco Catalyst 9200-24/48P PoE",
        "Wireless Access Points": "Aruba AP-22 / Wi-Fi 6",
        "Routers": "Integrated SD-WAN / router on NGFW",
        "UPS": "APC Smart-UPS 1500VA",
        "Server Racks": "12U–24U wall/rack cabinet",
        "Fiber Modules": "1G/10G SFP+ LR/SR (site-dependent)",
        "Patch Panels": "24-port Cat6A patch panel",
    },
    "Medium": {
        "Firewalls": "FortiGate 100F class NGFW",
        "Core Switches": "Cisco Catalyst 9300 stack (core)",
        "Access Switches": "Cisco Catalyst 9300-48P PoE",
        "Wireless Access Points": "Aruba AP-515 Wi-Fi 6",
        "Routers": "Branch SD-WAN edge / NGFW",
        "UPS": "APC Smart-UPS 2200VA",
        "Server Racks": "42U server rack with PDU",
        "Fiber Modules": "10G SFP+ LR/SR pair per uplink",
        "Patch Panels": "48-port Cat6A patch panel",
    },
    "Large": {
        "Firewalls": "FortiGate 200F class NGFW",
        "Core Switches": "Cisco Catalyst 9400 modular core",
        "Access Switches": "Cisco Catalyst 9300/9400 access PoE",
        "Wireless Access Points": "Aruba AP-635 Wi-Fi 6E",
        "Routers": "Dedicated WAN edge / SD-WAN",
        "UPS": "APC Smart-UPS 3000VA",
        "Server Racks": "42U rack (MDF + IDF)",
        "Fiber Modules": "10G/25G SFP28 LR/SR per fiber run",
        "Patch Panels": "48-port Cat6A patch panel (MDF/IDF)",
    },
    "Enterprise": {
        "Firewalls": "FortiGate 400F+ class NGFW",
        "Core Switches": "Cisco Catalyst 9500 core chassis",
        "Access Switches": "Cisco Catalyst 9400/9500 access PoE",
        "Wireless Access Points": "Aruba AP-655 Wi-Fi 6E",
        "Routers": "Carrier-grade WAN / SD-WAN edge",
        "UPS": "APC Smart-UPS 5000VA / modular UPS",
        "Server Racks": "42U racks (MDF + regional IDFs)",
        "Fiber Modules": "10G/25G/100G optics per validated span",
        "Patch Panels": "48-port Cat6A patch panel (per IDF)",
    },
}


def _parse_growth_factor(analysis: dict[str, Any]) -> float:
    raw = analysis.get("estimated_growth")
    if _is_missing_value(raw):
        return 1.0
    match = re.search(r"(\d{1,3})", str(raw))
    if not match:
        return 1.0
    pct = int(match.group(1))
    return 1.0 + min(pct, 50) / 100.0


def _complexity_score(analysis: dict[str, Any], employees: int | None, branches: int | None) -> int:
    score = 0
    if employees is not None:
        if employees > 1000:
            score += 4
        elif employees > 250:
            score += 3
        elif employees > 50:
            score += 2
        elif employees > 0:
            score += 1
    if branches is not None and branches > 1:
        score += min(branches, 5)
    for flag in (
        "vpn_required",
        "voip",
        "wifi_required",
        "firewall_required",
        "cloud",
        "monitoring",
        "redundancy",
        "active_directory",
        "microsoft_365",
    ):
        if analysis.get(flag):
            score += 1
    return score


def _complexity_label(score: int) -> str:
    if score >= 14:
        return "Very High"
    if score >= 9:
        return "High"
    if score >= 5:
        return "Medium"
    return "Low"


def _resolve_tier(classification: str, employees: int | None) -> str:
    if classification in PRODUCT_PLATFORMS:
        return classification
    if employees is None:
        return "Medium"
    if employees <= 50:
        return "Small"
    if employees <= 250:
        return "Medium"
    if employees <= 1000:
        return "Large"
    return "Enterprise"


def _qty_exact(value: int, *, confidence: str) -> str:
    if confidence == CONFIDENCE_LOW:
        return f"{value} (est.)"
    return str(value)


def _qty_range(low: int, high: int) -> str:
    return f"{low}–{high} (est.)"


def _discovery_qty() -> str:
    return "Discovery required"


def _item_confidence(
    *,
    global_confidence: str,
    employees: int | None,
    branches: int | None,
    category_needs_scale: bool = True,
) -> str:
    if global_confidence == CONFIDENCE_LOW:
        return CONFIDENCE_LOW
    if category_needs_scale and employees is None:
        return CONFIDENCE_LOW
    if category_needs_scale and branches is None:
        return CONFIDENCE_MEDIUM
    if global_confidence == CONFIDENCE_MEDIUM:
        return CONFIDENCE_MEDIUM
    return CONFIDENCE_HIGH


def _product_label(
    category: str,
    *,
    tier: str,
    global_confidence: str,
    employees: int | None,
    can_exact: bool,
) -> str:
    tier_map = PRODUCT_PLATFORMS.get(tier, PRODUCT_PLATFORMS["Medium"])
    platform = tier_map.get(category, f"Enterprise {category}")

    if global_confidence == CONFIDENCE_LOW or employees is None:
        return f"{category} — {DISCOVERY_PHASE_LABEL}"

    if global_confidence == CONFIDENCE_MEDIUM or not can_exact:
        if tier in HARDWARE_SIZING_MAP and category in ("Firewalls", "Access Switches", "Wireless Access Points", "UPS"):
            key_map = {
                "Firewalls": "Firewalls",
                "Access Switches": "Switches",
                "Wireless Access Points": "Wireless",
                "UPS": "UPS",
            }
            ref = HARDWARE_SIZING_MAP.get(tier, {}).get(key_map.get(category, ""), "")
            if ref:
                return f"{ref} — {PRELIMINARY_ONLY_LABEL}"
        return f"{platform} — {PRELIMINARY_ONLY_LABEL}"

    if tier in HARDWARE_SIZING_MAP:
        key_map = {
            "Firewalls": "Firewalls",
            "Access Switches": "Switches",
            "Wireless Access Points": "Wireless",
            "UPS": "UPS",
        }
        ref = HARDWARE_SIZING_MAP.get(tier, {}).get(key_map.get(category, ""), "")
        if ref:
            return ref

    return platform


def compute_infrastructure_sizing(
    analysis: dict[str, Any],
    *,
    sizing_confidence: str = CONFIDENCE_LOW,
    project_classification: str = MISSING_CONFIRMED,
) -> dict[str, Any]:
    """Compute sizing metrics, BOM rows, report, and engineering notes."""
    employees = _parse_int(analysis.get("employees"))
    branches = _parse_int(analysis.get("branches"))
    growth = _parse_growth_factor(analysis)
    complexity_score = _complexity_score(analysis, employees, branches)
    complexity = _complexity_label(complexity_score)

    classification = project_classification
    if classification == MISSING_CONFIRMED:
        classification = classify_project(employees) if employees else MISSING_CONFIRMED
    tier = _resolve_tier(classification, employees)

    wifi = bool(analysis.get("wifi_required"))
    vpn = bool(analysis.get("vpn_required"))
    voip = bool(analysis.get("voip"))
    firewall = bool(analysis.get("firewall_required")) or vpn
    redundancy = bool(analysis.get("redundancy"))
    ad = bool(analysis.get("active_directory"))
    m365 = bool(analysis.get("microsoft_365"))
    monitoring = bool(analysis.get("monitoring"))

    site_count = branches if branches is not None else (1 if employees is not None else None)

    # --- Port and device estimates ---
    network_ports: int | None = None
    poe_ports: int | None = None
    access_switches: int | None = None
    core_switches: int | None = None
    wireless_aps: int | None = None
    firewalls: int | None = None
    routers: int | None = None
    ups_units: int | None = None
    server_racks: int | None = None
    fiber_modules: int | None = None
    patch_panels: int | None = None
    network_devices: int | None = None

    if employees is not None:
        network_ports = math.ceil(employees * 1.25 * growth) + (12 if ad or m365 else 8)
        voip_ports = math.ceil(employees * 0.85) if voip else 0
        if wifi:
            wireless_aps = max(2, math.ceil(employees / 20 * growth))
        poe_ports = (wireless_aps or 0) * 1 + voip_ports
        data_ports = max(network_ports - poe_ports, math.ceil(employees * 0.4))
        ports_per_site = network_ports
        if site_count and site_count > 1:
            hq_share = 0.55
            ports_per_site = max(math.ceil(network_ports * hq_share), math.ceil(network_ports / site_count))

        switches_per_site = max(1, math.ceil((data_ports + poe_ports) / 40))
        access_switches = switches_per_site * (site_count or 1)

        if tier == "Small":
            core_switches = 2 if redundancy else 1
        elif tier == "Medium":
            core_switches = 2
        elif tier == "Large":
            core_switches = 2 if not redundancy else 4
        else:
            core_switches = 4 if redundancy else 2

        if site_count and site_count > 3:
            core_switches = max(core_switches, min(site_count, 4))

        hq_firewalls = 2 if redundancy else 1
        branch_firewalls = max(0, (site_count or 1) - 1)
        firewalls = hq_firewalls + branch_firewalls if firewall else 0

        if vpn or (site_count and site_count > 1):
            routers = max(1, branch_firewalls) + (1 if redundancy else 0)
        else:
            routers = 1 if redundancy else 0

        ups_units = (site_count or 1) + (1 if tier in ("Large", "Enterprise") else 0)
        server_racks = 1 if tier == "Small" else (2 if tier in ("Large", "Enterprise") else 1)
        if site_count and site_count > 2:
            server_racks = min(site_count, server_racks + 1)

        uplinks = core_switches * 2
        if redundancy:
            uplinks *= 2
        fiber_modules = uplinks + max(0, (site_count or 1) - 1) * 4

        patch_panels = math.ceil(access_switches / 2) + (site_count or 1)

        network_devices = (
            (firewalls or 0)
            + (core_switches or 0)
            + (access_switches or 0)
            + (wireless_aps or 0)
            + (routers or 0)
            + (ups_units or 0)
        )

    elif wifi or firewall or vpn:
        wireless_aps = 4 if wifi else None
        access_switches = 2 if wifi or voip else 1
        core_switches = 2 if redundancy else 1
        firewalls = 2 if redundancy else 1
        routers = 1 if vpn else 0
        ups_units = 2
        server_racks = 1
        fiber_modules = 4
        patch_panels = 2
        network_ports = 48
        poe_ports = 24 if wifi else None
        network_devices = sum(
            x for x in (firewalls, core_switches, access_switches, wireless_aps, routers, ups_units) if x
        )

    if firewall:
        firewall_mode = "HA Active/Passive pair" if redundancy else "Single appliance (HA recommended for production)"
    else:
        firewall_mode = "Not in scope — validation required"

    if redundancy:
        internet_redundancy = "Dual ISP with automatic failover (design target)"
    elif not _is_missing_value(analysis.get("bandwidth")):
        internet_redundancy = "Single ISP — secondary link validation recommended"
    else:
        internet_redundancy = "Unknown — bandwidth and ISP diversity validation required"

    report_confidence = sizing_confidence
    if employees is None or branches is None:
        report_confidence = CONFIDENCE_LOW if employees is None else CONFIDENCE_MEDIUM

    def fmt_metric(value: int | None, *, low: int | None = None, high: int | None = None) -> str:
        if value is not None:
            if report_confidence == CONFIDENCE_LOW:
                return _qty_exact(value, confidence=CONFIDENCE_LOW)
            return str(value)
        if low is not None and high is not None:
            return _qty_range(low, high)
        return MISSING_CONFIRMED

    sizing_report = {
        "employees": str(employees) if employees is not None else MISSING_CONFIRMED,
        "branches": str(branches) if branches is not None else MISSING_CONFIRMED,
        "estimated_network_ports": fmt_metric(network_ports, low=24, high=96) if network_ports is None else fmt_metric(network_ports),
        "estimated_poe_ports": fmt_metric(poe_ports, low=8, high=48) if poe_ports is None else fmt_metric(poe_ports),
        "estimated_access_switches": fmt_metric(access_switches, low=1, high=8) if access_switches is None else fmt_metric(access_switches),
        "estimated_core_switches": fmt_metric(core_switches, low=1, high=4) if core_switches is None else fmt_metric(core_switches),
        "estimated_wireless_aps": fmt_metric(wireless_aps, low=2, high=24) if wireless_aps is None else fmt_metric(wireless_aps),
        "estimated_ups": fmt_metric(ups_units, low=1, high=4) if ups_units is None else fmt_metric(ups_units),
        "estimated_fiber_links": fmt_metric(
            max(1, (fiber_modules or 4) // 2) if fiber_modules else None,
            low=1,
            high=6,
        ),
        "estimated_network_devices": fmt_metric(network_devices, low=4, high=32) if network_devices is None else fmt_metric(network_devices),
        "firewall_mode": firewall_mode,
        "internet_redundancy": internet_redundancy,
        "sizing_confidence": report_confidence,
        "project_complexity": complexity,
    }

    can_exact = can_recommend_exact_hardware(analysis)

    equipment = _build_equipment_rows(
        analysis=analysis,
        tier=tier,
        sizing_confidence=sizing_confidence,
        employees=employees,
        branches=branches,
        site_count=site_count,
        complexity=complexity,
        can_exact=can_exact,
        counts={
            "firewalls": firewalls,
            "core_switches": core_switches,
            "access_switches": access_switches,
            "wireless_aps": wireless_aps,
            "routers": routers,
            "ups_units": ups_units,
            "server_racks": server_racks,
            "fiber_modules": fiber_modules,
            "patch_panels": patch_panels,
        },
        flags={
            "wifi": wifi,
            "vpn": vpn,
            "voip": voip,
            "firewall": firewall,
            "redundancy": redundancy,
            "ad": ad,
            "m365": m365,
            "monitoring": monitoring,
        },
        growth=growth,
    )

    engineering_notes = _build_engineering_notes(
        analysis=analysis,
        sizing_report=sizing_report,
        employees=employees,
        branches=branches,
        tier=tier,
        complexity=complexity,
        sizing_confidence=report_confidence,
        equipment=equipment,
    )

    rationale = _build_recommendation_rationale(
        tier=tier,
        employees=employees,
        branches=branches,
        complexity=complexity,
        sizing_confidence=report_confidence,
        sizing_report=sizing_report,
    )

    return {
        "infrastructure_sizing_report": sizing_report,
        "engineering_notes": engineering_notes,
        "equipment": equipment,
        "recommendation_rationale": rationale,
    }


def _build_equipment_rows(
    *,
    analysis: dict[str, Any],
    tier: str,
    sizing_confidence: str,
    employees: int | None,
    branches: int | None,
    site_count: int | None,
    complexity: str,
    can_exact: bool,
    counts: dict[str, int | None],
    flags: dict[str, bool],
    growth: float,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    def add_row(
        category: str,
        qty: int | None,
        *,
        justification: str,
        optional: bool = False,
        needs_scale: bool = True,
    ) -> None:
        if optional and qty == 0:
            return
        conf = _item_confidence(
            global_confidence=sizing_confidence,
            employees=employees,
            branches=branches,
            category_needs_scale=needs_scale,
        )
        if qty is None or (employees is None and needs_scale):
            qty_str = _discovery_qty() if conf == CONFIDENCE_LOW else _qty_range(max(1, (qty or 2) - 2), (qty or 4) + 2)
        elif conf == CONFIDENCE_LOW:
            qty_str = _qty_exact(qty, confidence=CONFIDENCE_LOW)
        else:
            qty_str = _qty_exact(qty, confidence=conf)

        rows.append({
            "category": category,
            "recommended_product": _product_label(
                category,
                tier=tier,
                global_confidence=sizing_confidence,
                employees=employees,
                can_exact=can_exact,
            ),
            "qty": qty_str,
            "confidence": conf,
            "justification": justification,
        })

    if flags["firewall"]:
        ha_note = "active/passive HA pair at HQ" if flags["redundancy"] else "single perimeter appliance (HA recommended)"
        branch_note = f" plus {max(0, (site_count or 1) - 1)} branch edge appliance(s)" if site_count and site_count > 1 else ""
        add_row(
            "Firewalls",
            counts["firewalls"],
            justification=(
                f"NGFW sized for {complexity} complexity — {ha_note}{branch_note}. "
                f"Throughput must align with validated internet bandwidth and VPN session count."
            ),
        )

    add_row(
        "Core Switches",
        counts["core_switches"],
        justification=(
            f"Core layer provides L3 services, inter-VLAN routing, and uplink aggregation for "
            f"{tier.lower()} campus design. {'Dual-core redundancy for failover.' if flags['redundancy'] else 'Single core — confirm acceptance of non-redundant core during discovery.'}"
        ),
    )

    add_row(
        "Access Switches",
        counts["access_switches"],
        justification=(
            f"Access layer sized at ~40 usable ports per switch including PoE budget for "
            f"{'Wi-Fi and ' if flags['wifi'] else ''}{'VoIP endpoints' if flags['voip'] else 'end-user devices'}. "
            f"{f'Spread across {site_count} site(s).' if site_count else 'Site count pending validation.'} "
            f"Growth headroom factor: {int((growth - 1) * 100)}%."
        ),
    )

    if flags["wifi"]:
        add_row(
            "Wireless Access Points",
            counts["wireless_aps"],
            justification=(
                f"Wi-Fi density based on ~20 users per AP (office environment) with {int((growth - 1) * 100)}% growth allowance. "
                "Final count requires site survey for coverage, ceiling height, and interference."
            ),
        )

    if flags["vpn"] or (site_count and site_count > 1):
        add_row(
            "Routers",
            counts["routers"],
            justification=(
                "WAN edge routing for branch connectivity, SD-WAN orchestration, or secondary path termination. "
                "Quantity depends on validated ISP handoff and branch count."
            ),
            optional=True,
        )

    add_row(
        "UPS",
        counts["ups_units"],
        justification=(
            "Battery backup for MDF/IDF active equipment — minimum runtime 15 minutes for graceful shutdown "
            "or generator transfer. One unit per communications closet."
        ),
    )

    add_row(
        "Server Racks",
        counts["server_racks"],
        justification=(
            f"Physical infrastructure for network aggregation, {'Active Directory / identity' if flags['ad'] else 'network services'}, "
            f"and patch field. Capacity and thermal load require on-site validation."
        ),
    )

    add_row(
        "Fiber Modules",
        counts["fiber_modules"],
        justification=(
            "Optics for core uplinks and inter-switch stacking. Type (SR/LR/ER) and count depend on "
            "fiber plant distance and validated cable inventory."
        ),
        needs_scale=employees is not None or branches is not None,
    )

    add_row(
        "Patch Panels",
        counts["patch_panels"],
        justification=(
            "Structured cabling termination for horizontal runs to access switches. "
            "One panel per ~48 ports deployed, plus MDF consolidation."
        ),
    )

    if flags["monitoring"]:
        rows.append({
            "category": "Monitoring",
            "recommended_product": (
                _product_label(
                    "Monitoring",
                    tier=tier,
                    global_confidence=sizing_confidence,
                    employees=employees,
                    can_exact=can_exact,
                )
                if employees
                else f"Network Monitoring Platform — {DISCOVERY_PHASE_LABEL}"
            ),
            "qty": "1" if employees else _discovery_qty(),
            "confidence": _item_confidence(
                global_confidence=sizing_confidence,
                employees=employees,
                branches=branches,
            ),
            "justification": (
                "Centralized SNMP/syslog/flow collection for proactive fault detection and SLA reporting. "
                "Integrates with firewall, switches, and AP controllers."
            ),
        })

    return rows


def _build_engineering_notes(
    *,
    analysis: dict[str, Any],
    sizing_report: dict[str, Any],
    employees: int | None,
    branches: int | None,
    tier: str,
    complexity: str,
    sizing_confidence: str,
    equipment: list[dict[str, str]],
) -> list[str]:
    notes: list[str] = [
        "Quantities are derived from Prologic presales sizing rules: ~1.25 wired ports per user, "
        "~20 users per wireless AP in standard office density, ~40 usable ports per access switch, "
        "and dedicated core/firewall tiers by project classification.",
        f"Project complexity assessed as {complexity} based on scale, branch count, and enabled services "
        f"(VPN, Wi-Fi, VoIP, cloud, monitoring, redundancy).",
        f"Reference platform tier: {tier}. Final vendor SKU selection occurs after discovery workshop.",
    ]

    if employees is None:
        notes.append(
            "Employee count is not confirmed — all port, switch, and AP quantities are indicative ranges "
            "and must not be used for commercial ordering without validation."
        )
    if branches is None:
        notes.append(
            "Branch/site count is unknown — distributed WAN, edge firewall, and UPS counts assume a single "
            "site until the client confirms the location inventory."
        )
    if _is_missing_value(analysis.get("bandwidth")):
        notes.append(
            "Internet bandwidth is not validated — firewall throughput, VPN capacity, and ISP redundancy "
            "design cannot be finalized."
        )
    if analysis.get("wifi_required"):
        notes.append(
            "Wireless AP count assumes open-office density. A physical site survey is mandatory before "
            "locking AP quantities and cabling scope."
        )
    if analysis.get("redundancy"):
        notes.append(
            "High availability is required — dual firewalls, dual core paths, and secondary ISP are "
            "reflected in quantities; failover testing must be included in acceptance criteria."
        )

    validation_items = [
        row["category"]
        for row in equipment
        if row.get("confidence") in (CONFIDENCE_LOW, CONFIDENCE_MEDIUM)
    ]
    if validation_items:
        notes.append(
            "Client validation required before BOM finalization: "
            + ", ".join(sorted(set(validation_items)))
            + f". Overall sizing confidence: {sizing_confidence}."
        )
    else:
        notes.append(
            f"Confirmed sizing inputs support a {sizing_confidence} confidence preliminary BOM. "
            "Commercial offer remains subject to site survey and rack/power audit."
        )

    return notes


def _build_recommendation_rationale(
    *,
    tier: str,
    employees: int | None,
    branches: int | None,
    complexity: str,
    sizing_confidence: str,
    sizing_report: dict[str, Any],
) -> str:
    scale = (
        f"{employees} users across {branches} branch(es)"
        if employees is not None and branches is not None
        else (
            f"{employees} users"
            if employees is not None
            else "scale pending client discovery"
        )
    )
    return (
        f"Infrastructure sizing for a {tier} deployment ({scale}) with {complexity} complexity. "
        f"The bill of materials reflects layered campus architecture: perimeter NGFW, redundant core where "
        f"required, PoE-enabled access switching, and structured cabling termination. "
        f"Sizing confidence is {sizing_report.get('sizing_confidence', sizing_confidence)} — "
        f"{PRELIMINARY_ONLY_LABEL if sizing_confidence != CONFIDENCE_HIGH else 'quantities are ready for technical proposal inclusion'} "
        f"pending validation of bandwidth, rack capacity, and wireless coverage."
    )


def _build_bom_from_equipment(equipment: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {
            "item": row["category"],
            "model": row["recommended_product"],
            "qty": row["qty"],
            "unit": "unit",
            "notes": f"[{row.get('confidence', CONFIDENCE_MEDIUM)}] {row['justification']}",
            "confidence": row.get("confidence", CONFIDENCE_MEDIUM),
        }
        for row in equipment
    ]


def _sync_recommended_hardware(equipment: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {
            "category": row["category"],
            "product": row["recommended_product"],
            "qty": row["qty"],
            "confidence": row.get("confidence", CONFIDENCE_MEDIUM),
            "rationale": row["justification"],
        }
        for row in equipment
    ]


def enrich_infrastructure_sizing(proposal: dict[str, Any]) -> dict[str, Any]:
    """Apply rule-based infrastructure sizing, BOM, and engineering report to a proposal."""
    enriched = dict(proposal)
    analysis = enriched.get("presales_analysis") or {}
    if not isinstance(analysis, dict):
        analysis = {}

    sizing_confidence = str(enriched.get("sizing_confidence") or CONFIDENCE_LOW).upper()
    if sizing_confidence not in CONFIDENCE_LABELS:
        sizing_confidence = CONFIDENCE_LOW

    classification = enriched.get("project_classification") or MISSING_CONFIRMED

    result = compute_infrastructure_sizing(
        analysis,
        sizing_confidence=sizing_confidence,
        project_classification=str(classification),
    )

    enriched["infrastructure_sizing_report"] = result["infrastructure_sizing_report"]
    enriched["engineering_notes"] = result["engineering_notes"]

    tech = enriched.get("technical_recommendations")
    if not isinstance(tech, dict):
        tech = {"equipment": [], "recommendation_rationale": "", "alternatives": []}

    tech["equipment"] = result["equipment"]
    existing_rationale = str(tech.get("recommendation_rationale") or "").strip()
    new_rationale = result["recommendation_rationale"]
    if existing_rationale and existing_rationale != MISSING_CONFIRMED:
        tech["recommendation_rationale"] = f"{new_rationale}\n\n{existing_rationale}".strip()
    else:
        tech["recommendation_rationale"] = new_rationale

    if sizing_confidence == CONFIDENCE_LOW:
        tech["alternatives"] = []

    enriched["technical_recommendations"] = tech
    enriched["bill_of_materials"] = _build_bom_from_equipment(result["equipment"])
    enriched["recommended_hardware"] = _sync_recommended_hardware(result["equipment"])

    return enriched
