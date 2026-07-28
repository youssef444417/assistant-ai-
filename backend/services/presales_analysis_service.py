"""
Intelligent Presales Analysis Engine.

Runs structured requirement extraction and project classification before proposal
generation, then enriches AI output for consistency across BOM, recommendations,
timeline, and cost sections.
"""

from __future__ import annotations

import json
import re
from typing import Any

MISSING_CONFIRMED = "To Be Confirmed"

DISCOVERY_PHASE_LABEL = "To Be Confirmed (requires discovery phase)"
PRELIMINARY_ONLY_LABEL = "Preliminary Recommendation Only"
MIN_EMPLOYEES_FOR_EXACT_HARDWARE = 50

CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"

CRITICAL_SIZING_FIELDS: tuple[str, ...] = ("employees", "branches", "bandwidth")

PROJECT_CLASSIFICATIONS = ("Small", "Medium", "Large", "Enterprise")

CLASSIFICATION_RANGES: tuple[tuple[str, int, int | None], ...] = (
    ("Small", 1, 50),
    ("Medium", 51, 150),
    ("Large", 151, 500),
    ("Enterprise", 501, None),
)

HARDWARE_SIZING_MAP: dict[str, dict[str, str]] = {
    "Small": {
        "Firewalls": "FortiGate 60F",
        "Switches": "Cisco Catalyst 9200",
        "Wireless": "Aruba AP-22",
        "UPS": "APC Smart-UPS 1500VA",
    },
    "Medium": {
        "Firewalls": "FortiGate 100F",
        "Switches": "Cisco Catalyst 9300",
        "Wireless": "Aruba AP-515",
        "UPS": "APC Smart-UPS 2200VA",
    },
    "Large": {
        "Firewalls": "FortiGate 200F",
        "Switches": "Cisco Catalyst 9400",
        "Wireless": "Aruba AP-635",
        "UPS": "APC Smart-UPS 3000VA",
    },
    "Enterprise": {
        "Firewalls": "FortiGate 400F+",
        "Switches": "Cisco Catalyst 9500",
        "Wireless": "Aruba AP-655",
        "UPS": "APC Smart-UPS 5000VA",
    },
}

DEFAULT_PROJECT_DELIVERABLES: tuple[str, ...] = (
    "Network Design",
    "High-Level Diagram",
    "Low-Level Diagram",
    "IP Plan",
    "VLAN Plan",
    "Firewall Configuration",
    "VPN Configuration",
    "Testing Report",
    "Administrator Guide",
    "Training Session",
    "Acceptance Report",
)

DEFAULT_ACCEPTANCE_CRITERIA: tuple[str, ...] = (
    "VPN operational",
    "Firewall validated",
    "Wi-Fi coverage verified",
    "Redundancy tested",
    "Documentation delivered",
    "User training completed",
)

PRESALES_ANALYSIS_ENGINE_INSTRUCTIONS = """
[PRESALES ANALYSIS ENGINE — RUN BEFORE ALL PROPOSAL SECTIONS]

You are an experienced enterprise presales engineer. Every proposal MUST begin with
structured internal analysis. All downstream sections MUST stay consistent with this analysis.

STEP 1 — REQUIREMENT EXTRACTION
Populate `presales_analysis`:

{
  "project_type": "string",
  "employees": "integer OR \\"To Be Confirmed\\" — NEVER use 0 for unknown",
  "branches": "integer OR \\"To Be Confirmed\\" — NEVER use 0 for unknown",
  "bandwidth": "string e.g. 500 Mbps OR \\"To Be Confirmed\\"",
  "wifi_required": false,
  "vpn_required": false,
  "firewall_required": false,
  "active_directory": false,
  "voip": false,
  "redundancy": false,
  "cloud": false,
  "monitoring": false,
  "estimated_growth": "string or To Be Confirmed"
}

CRITICAL: Never invent numeric sizing. Never assume a \\"small office\\". Unknown numbers = \\"To Be Confirmed\\".

STEP 2 — SIZING CONFIDENCE (MANDATORY)
Set `sizing_confidence` internally:
- HIGH → employees > 50 AND branches/sites AND bandwidth confirmed → full BOM with exact hardware models
- MEDIUM → partial sizing (one or two critical fields, or employees ≤ 50) → tier-level guidance only, NO exact SKUs
- LOW → critical sizing missing → preliminary architecture only, NO exact hardware models

When LOW: set project_classification to \\"To Be Confirmed\\".
Set `missing_sizing_fields` listing what is still required (employees, branches/sites, bandwidth).
Set `preliminary_recommendations` true when confidence is LOW or MEDIUM.
Set `recommendation_notice` explaining that client discovery is required before final BOM.

STEP 3 — PROJECT CLASSIFICATION
Only classify (Small/Medium/Large/Enterprise) when employees is a confirmed number.
Otherwise set project_classification to \\"To Be Confirmed\\".

STEP 4 — HARDWARE (CONFIDENCE-GATED)
- HIGH only (employees > 50, branches + bandwidth confirmed): exact models (FortiGate, Catalyst, Aruba AP, UPS SKUs)
- MEDIUM: use \\"To Be Confirmed (requires discovery phase)\\" — \\"Preliminary Recommendation Only\\"
- LOW: preliminary architecture and categories only — \\"To Be Confirmed (requires discovery phase)\\"
NEVER recommend exact hardware when employees ≤ 50 or branches/bandwidth are unconfirmed.

STEP 5 — BILL OF MATERIALS (CONFIDENCE-GATED)
- HIGH: full BOM with models and quantities
- MEDIUM: estimated BOM with \\"To Be Confirmed\\" where sizing is incomplete
- LOW: empty BOM or placeholder rows only — no exact models

STEP 6–8 — Design assumptions, deliverables, acceptance criteria, consistency (unchanged).
All sections must reference sizing_confidence and state when recommendations are preliminary.
"""


def _is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        cleaned = value.strip().lower()
        return not cleaned or cleaned in {"0", "to be confirmed", "tbc", "unknown", "n/a"}
    if isinstance(value, (int, float)):
        return value <= 0
    return False


def _normalize_sizing_number(value: Any, *, confirmed: bool) -> int | str:
    """Return a confirmed integer or To Be Confirmed — never 0 for unknown."""
    if not confirmed:
        return MISSING_CONFIRMED
    parsed = _parse_int(value)
    return parsed if parsed is not None else MISSING_CONFIRMED


def _is_bandwidth_confirmed(value: Any) -> bool:
    if _is_missing_value(value):
        return False
    text = str(value).strip().lower()
    return bool(re.search(r"\d+\s*(mbps|gbps|gbit|mb/s|gb/s)", text)) or text not in {
        "to be confirmed", "tbc", "unknown",
    }


def can_recommend_exact_hardware(analysis: dict[str, Any]) -> bool:
    """
    Exact hardware models allowed only when:
    employees > 50, branches defined, and bandwidth defined.
    """
    employee_count = _parse_int(analysis.get("employees"))
    if employee_count is None or employee_count <= MIN_EMPLOYEES_FOR_EXACT_HARDWARE:
        return False

    branches_ok = bool(analysis.get("_branches_confirmed")) or not _is_missing_value(
        analysis.get("branches")
    )
    bandwidth_ok = bool(analysis.get("_bandwidth_confirmed")) or _is_bandwidth_confirmed(
        analysis.get("bandwidth")
    )
    return branches_ok and bandwidth_ok


def assess_sizing_confidence(analysis: dict[str, Any]) -> dict[str, Any]:
    """
    Compute internal sizing confidence from confirmed critical fields.

    HIGH   → employees > 50 + branches + bandwidth confirmed (full BOM allowed)
    MEDIUM → partial sizing (estimated / preliminary tiers only)
    LOW    → critical sizing missing (preliminary architecture only)
    """
    employees_ok = bool(analysis.get("_employees_confirmed")) or not _is_missing_value(
        analysis.get("employees")
    )
    branches_ok = bool(analysis.get("_branches_confirmed")) or not _is_missing_value(
        analysis.get("branches")
    )
    bandwidth_ok = bool(analysis.get("_bandwidth_confirmed")) or _is_bandwidth_confirmed(
        analysis.get("bandwidth")
    )

    missing: list[str] = []
    if not employees_ok:
        missing.append("number of employees/users")
    if not branches_ok:
        missing.append("number of branches/sites")
    if not bandwidth_ok:
        missing.append("internet bandwidth")

    any_critical_missing = not employees_ok or not branches_ok or not bandwidth_ok

    if not employees_ok and not branches_ok and not bandwidth_ok:
        confidence = CONFIDENCE_LOW
    elif can_recommend_exact_hardware(analysis):
        confidence = CONFIDENCE_HIGH
    elif employees_ok or branches_ok or bandwidth_ok:
        confidence = CONFIDENCE_MEDIUM
    else:
        confidence = CONFIDENCE_LOW

    if any_critical_missing and confidence != CONFIDENCE_HIGH:
        if employees_ok and _parse_int(analysis.get("employees")) is not None:
            if _parse_int(analysis.get("employees")) <= MIN_EMPLOYEES_FOR_EXACT_HARDWARE:
                missing.append(f"employee count > {MIN_EMPLOYEES_FOR_EXACT_HARDWARE} for exact hardware BOM")

    required_discovery = list(missing)
    preliminary = confidence != CONFIDENCE_HIGH

    notice_parts = [
        f"Sizing confidence: {confidence}.",
    ]
    if preliminary:
        notice_parts.append(f"{PRELIMINARY_ONLY_LABEL} — client discovery is required before final BOM.")
    if missing:
        notice_parts.append(
            "Required discovery information: " + "; ".join(missing) + "."
        )

    return {
        "sizing_confidence": confidence,
        "missing_sizing_fields": missing,
        "preliminary_recommendations": preliminary,
        "recommendation_notice": " ".join(notice_parts),
        "required_discovery_information": required_discovery,
        "force_classification_tbc": any_critical_missing and confidence == CONFIDENCE_LOW,
    }


EXACT_HARDWARE_PATTERN = re.compile(
    r"fortigate\s*\d|forti\s*gate|catalyst\s*\d{3,4}|aruba\s*ap[\-\s]?\d|smart[\-\s]?ups\s*\d|pa[\-\s]?4\d{2}|ex\d{4}",
    re.IGNORECASE,
)


def _is_exact_hardware_model(value: str) -> bool:
    return bool(EXACT_HARDWARE_PATTERN.search(value or ""))


def _preliminary_equipment_row(category: str, *, confidence: str, missing: list[str]) -> dict[str, str]:
    missing_text = ", ".join(missing) if missing else "critical sizing data"
    if confidence == CONFIDENCE_LOW:
        product = f"{category} — {DISCOVERY_PHASE_LABEL}"
        qty = MISSING_CONFIRMED
        justification = (
            f"{PRELIMINARY_ONLY_LABEL}. Exact {category.lower()} model requires confirmed: "
            f"{missing_text}."
        )
    else:
        product = f"{category} — {DISCOVERY_PHASE_LABEL}"
        qty = MISSING_CONFIRMED
        justification = (
            f"{PRELIMINARY_ONLY_LABEL}. Estimated {category.lower()} pending: {missing_text}."
        )
    return {
        "category": category,
        "recommended_product": product,
        "qty": qty,
        "justification": justification,
    }


def apply_confidence_based_recommendations(proposal: dict[str, Any]) -> dict[str, Any]:
    """Gate hardware BOM depth by sizing confidence — never emit exact SKUs when LOW."""
    confidence = proposal.get("sizing_confidence", CONFIDENCE_LOW)
    missing = proposal.get("missing_sizing_fields") or []
    notice = proposal.get("recommendation_notice", "")

    if confidence == CONFIDENCE_HIGH:
        return proposal

    tech = proposal.get("technical_recommendations")
    if not isinstance(tech, dict):
        tech = {"equipment": [], "recommendation_rationale": "", "alternatives": []}
        proposal["technical_recommendations"] = tech

    equipment = tech.get("equipment") or []
    sanitized_equipment: list[dict[str, str]] = []
    default_categories = ("Firewalls", "Switches", "Wireless", "UPS")

    if not equipment and confidence == CONFIDENCE_LOW:
        for category in default_categories:
            if proposal.get("presales_analysis", {}).get("wifi_required") is False and category == "Wireless":
                continue
            sanitized_equipment.append(
                _preliminary_equipment_row(category, confidence=confidence, missing=missing)
            )
    else:
        for item in equipment:
            if not isinstance(item, dict):
                continue
            category = str(item.get("category") or "Equipment")
            product = str(item.get("recommended_product") or item.get("product") or "")
            if confidence == CONFIDENCE_LOW or _is_exact_hardware_model(product):
                sanitized_equipment.append(
                    _preliminary_equipment_row(category, confidence=confidence, missing=missing)
                )
            elif confidence == CONFIDENCE_MEDIUM:
                sanitized_equipment.append({
                    "category": category,
                    "recommended_product": DISCOVERY_PHASE_LABEL,
                    "qty": MISSING_CONFIRMED,
                    "justification": str(item.get("justification") or item.get("rationale") or (
                        f"{PRELIMINARY_ONLY_LABEL}. Pending: {', '.join(missing) or 'discovery data'}."
                    )),
                })
            else:
                sanitized_equipment.append({
                    "category": category,
                    "recommended_product": product or MISSING_CONFIRMED,
                    "qty": str(item.get("qty") or MISSING_CONFIRMED),
                    "justification": str(item.get("justification") or item.get("rationale") or ""),
                })

    tech["equipment"] = sanitized_equipment
    if confidence == CONFIDENCE_LOW:
        tech["alternatives"] = []

    preamble = notice or "Preliminary recommendations — client discovery required."
    existing = str(tech.get("recommendation_rationale") or "").strip()
    if preamble.lower() not in existing.lower():
        tech["recommendation_rationale"] = f"{preamble}\n\n{existing}".strip()

    proposal["technical_recommendations"] = tech

    if confidence == CONFIDENCE_LOW:
        proposal["bill_of_materials"] = []
        proposal["recommended_hardware"] = [
            {
                "category": row["category"],
                "product": row["recommended_product"],
                "rationale": row["justification"],
            }
            for row in sanitized_equipment
        ]
    elif confidence == CONFIDENCE_MEDIUM:
        proposal["bill_of_materials"] = [
            {
                "item": row["category"],
                "model": row["recommended_product"],
                "qty": row["qty"],
                "unit": "unit",
                "notes": f"Estimated — {row['justification']}",
            }
            for row in sanitized_equipment
        ]

    summary = str(proposal.get("executive_summary") or "")
    if notice and notice not in summary:
        proposal["executive_summary"] = f"{summary}\n\n{notice}".strip()

    return proposal


def _parse_int(value: Any) -> int | None:
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, float):
        return int(value) if value > 0 else None
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if cleaned.lower() in {"to be confirmed", "tbc", "unknown", "n/a", ""}:
            return None
        if cleaned.isdigit():
            parsed = int(cleaned)
            return parsed if parsed > 0 else None
        match = re.search(r"(\d+)", cleaned)
        if match:
            parsed = int(match.group(1))
            return parsed if parsed > 0 else None
    return None


def extract_requirements_from_text(document_text: str) -> dict[str, Any]:
    """Extract structured presales requirements from client description (local heuristics)."""
    text = (document_text or "").strip()
    lowered = text.lower()

    employees = None
    for pattern in (
        r"(\d{1,5})\s*(?:users|user|employees|employee|utilisateurs|postes|seats)",
        r"(?:users|employees|utilisateurs|postes)\s*[:\-]?\s*(\d{1,5})",
        r"(\d{1,5})\s*(?:personnes|collaborateurs)",
    ):
        match = re.search(pattern, lowered)
        if match:
            employees = int(match.group(1))
            break

    branches = None
    for pattern in (
        r"(\d{1,3})\s*(?:branches|branch|sites|site|succursales|agences|locations)",
        r"(?:branches|sites)\s*[:\-]?\s*(\d{1,3})",
    ):
        match = re.search(pattern, lowered)
        if match:
            branches = int(match.group(1))
            break

    bandwidth = None
    gbps_match = re.search(r"(\d{1,3})\s*(?:gbps|gb/s|gbit)", lowered)
    mbps_match = re.search(r"(\d{1,5})\s*(?:mbps|mb/s|megabit)", lowered)
    bw_match = re.search(r"bandwidth[^.\n]{0,40}(\d{1,5})\s*(mbps|gbps)", lowered)
    if gbps_match:
        bandwidth = f"{gbps_match.group(1)} Gbps"
    elif mbps_match:
        bandwidth = f"{mbps_match.group(1)} Mbps"
    elif bw_match:
        bandwidth = f"{bw_match.group(1)} {bw_match.group(2).upper()}"

    def flag(*keywords: str) -> bool:
        return any(keyword in lowered for keyword in keywords)

    project_type = MISSING_CONFIRMED
    type_rules: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("Network Infrastructure Upgrade", ("network upgrade", "network refresh", "campus network", "réseau")),
        ("Cybersecurity Deployment", ("cybersecurity", "security", "firewall", "ngfw", "sécurité")),
        ("Wireless Deployment", ("wireless", "wi-fi", "wifi", "access point")),
        ("Cloud & Hybrid Infrastructure", ("cloud", "hybrid", "azure", "aws")),
        ("VoIP & Unified Communications", ("voip", "telephony", "téléphonie", "unified communication")),
        ("Datacenter Modernization", ("datacenter", "data center", "server room")),
    )
    for label, keywords in type_rules:
        if flag(*keywords):
            project_type = label
            break

    growth = MISSING_CONFIRMED
    growth_match = re.search(
        r"(?:growth|croissance|expansion)[^.;\n]{0,80}(\d{1,3}\s*%)",
        lowered,
    )
    if growth_match:
        growth = growth_match.group(1).strip()

    return {
        "project_type": project_type,
        "employees": _normalize_sizing_number(employees, confirmed=employees is not None),
        "branches": _normalize_sizing_number(branches, confirmed=branches is not None),
        "bandwidth": bandwidth if bandwidth else MISSING_CONFIRMED,
        "wifi_required": flag("wifi", "wi-fi", "wireless", "access point"),
        "vpn_required": flag("vpn", "remote access", "ipsec", "ssl vpn", "site-to-site"),
        "firewall_required": flag("firewall", "ngfw", "perimeter security", "fortigate", "palo alto"),
        "active_directory": flag("active directory", "ad ", "entra id", "azure ad"),
        "voip": flag("voip", "telephony", "téléphonie", "pbx"),
        "redundancy": flag("redundan", "high availability", "ha ", "failover", "dual "),
        "cloud": flag("cloud", "hybrid", "saas", "iaas"),
        "monitoring": flag("monitoring", "siem", "snmp", "nms", "observability"),
        "microsoft_365": flag("microsoft 365", "m365", "office 365", "o365", "microsoft365"),
        "estimated_growth": growth,
        "_employees_confirmed": employees is not None,
        "_branches_confirmed": branches is not None,
        "_bandwidth_confirmed": bandwidth is not None,
    }


def classify_project(employees: Any) -> str:
    """Classify project size from employee count."""
    count = _parse_int(employees)
    if count is None:
        return MISSING_CONFIRMED

    for label, lower, upper in CLASSIFICATION_RANGES:
        if upper is None and count >= lower:
            return label
        if upper is not None and lower <= count <= upper:
            return label

    return MISSING_CONFIRMED


def get_hardware_sizing_guidance(classification: str) -> dict[str, str]:
    """Return recommended hardware families for a project classification."""
    if classification in HARDWARE_SIZING_MAP:
        return dict(HARDWARE_SIZING_MAP[classification])
    return {}


def build_presales_analysis_context(document_text: str) -> str:
    """Build pre-extracted analysis context injected into the generation prompt."""
    extracted = extract_requirements_from_text(document_text)
    confidence_meta = assess_sizing_confidence(extracted)
    employees = extracted.get("employees")
    classification = classify_project(employees)
    sizing = (
        get_hardware_sizing_guidance(classification)
        if can_recommend_exact_hardware(extracted)
        else {}
    )

    public_extracted = {
        key: value
        for key, value in extracted.items()
        if not str(key).startswith("_")
    }

    payload = {
        "pre_extracted_requirements": public_extracted,
        "project_classification": classification,
        "sizing_confidence": confidence_meta["sizing_confidence"],
        "missing_sizing_fields": confidence_meta["missing_sizing_fields"],
        "preliminary_recommendations": confidence_meta["preliminary_recommendations"],
        "recommended_hardware_tier": sizing if sizing else "Preliminary only — exact models gated until discovery",
    }
    return (
        "[PRE-SALES ANALYSIS — PRE-EXTRACTED REQUIREMENTS]\n"
        "Use these as starting points. Do not invent missing sizing. Never assume small office.\n"
        "Unknown numeric values must be \"To Be Confirmed\" — never 0.\n"
        f"{json.dumps(payload, indent=2)}"
    )


def _default_presales_analysis() -> dict[str, Any]:
    return {
        "project_type": MISSING_CONFIRMED,
        "employees": MISSING_CONFIRMED,
        "branches": MISSING_CONFIRMED,
        "bandwidth": MISSING_CONFIRMED,
        "wifi_required": False,
        "vpn_required": False,
        "firewall_required": False,
        "active_directory": False,
        "voip": False,
        "redundancy": False,
        "cloud": False,
        "monitoring": False,
        "microsoft_365": False,
        "estimated_growth": MISSING_CONFIRMED,
    }


def normalize_presales_analysis(value: Any, *, pre_extracted: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize presales_analysis from AI output, merging with pre-extracted hints."""
    base = _default_presales_analysis()
    if pre_extracted:
        for key in base:
            if key in pre_extracted and not str(key).startswith("_"):
                base[key] = pre_extracted[key]
        for flag_key in ("_employees_confirmed", "_branches_confirmed", "_bandwidth_confirmed"):
            if flag_key in pre_extracted:
                base[flag_key] = pre_extracted[flag_key]

    if not isinstance(value, dict):
        return base

    for key in base:
        if key in value and value[key] is not None:
            base[key] = value[key]

    if _is_missing_value(base.get("employees")):
        base["employees"] = MISSING_CONFIRMED
        base["_employees_confirmed"] = False
    elif isinstance(base.get("employees"), int):
        base["_employees_confirmed"] = True

    if _is_missing_value(base.get("branches")):
        base["branches"] = MISSING_CONFIRMED
        base["_branches_confirmed"] = False
    elif isinstance(base.get("branches"), int) or (
        isinstance(base.get("branches"), str) and str(base.get("branches")).isdigit()
    ):
        base["_branches_confirmed"] = True

    if not _is_bandwidth_confirmed(base.get("bandwidth")):
        base["bandwidth"] = MISSING_CONFIRMED
        base["_bandwidth_confirmed"] = False
    else:
        base["_bandwidth_confirmed"] = True

    if not str(base.get("project_type", "")).strip():
        base["project_type"] = MISSING_CONFIRMED
    if not str(base.get("estimated_growth", "")).strip():
        base["estimated_growth"] = MISSING_CONFIRMED

    return base


def normalize_bill_of_materials(value: Any) -> list[dict[str, str]]:
    """Normalize bill of materials rows."""
    if not value:
        return []

    items: list[Any]
    if isinstance(value, list):
        items = value
    elif isinstance(value, dict):
        items = value.get("items") or value.get("rows") or []
    else:
        return []

    rows: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        rows.append({
            "item": str(item.get("item") or item.get("category") or MISSING_CONFIRMED),
            "model": str(item.get("model") or item.get("product") or item.get("recommended_product") or MISSING_CONFIRMED),
            "qty": str(item.get("qty") or item.get("quantity") or "1"),
            "unit": str(item.get("unit") or "unit"),
            "notes": str(item.get("notes") or item.get("justification") or item.get("rationale") or ""),
        })
    return rows


def normalize_design_assumptions(value: Any, analysis: dict[str, Any]) -> str | list[str]:
    """Normalize design assumptions; add safe defaults when sparse."""
    defaults = [
        "Office dimensions assumed to be standard corporate offices.",
        "Existing cabling infrastructure condition to be confirmed during site survey.",
        "Internet bandwidth and ISP contract to be confirmed with client.",
        "Average Wi-Fi density applied unless floor plans are provided.",
    ]

    if analysis.get("active_directory"):
        defaults.append("Existing Active Directory / identity platform retained unless stated otherwise.")
    if analysis.get("redundancy"):
        defaults.append("Redundant paths and failover capabilities assumed for critical services.")
    if not analysis.get("_employees_confirmed", False):
        defaults.insert(0, f"Number of employees/users: {MISSING_CONFIRMED} — required for hardware sizing.")
    if not analysis.get("_branches_confirmed", False):
        defaults.insert(1, f"Number of branches/sites: {MISSING_CONFIRMED} — required for distributed architecture.")
    if not analysis.get("_bandwidth_confirmed", False):
        defaults.insert(2, f"Internet bandwidth: {MISSING_CONFIRMED} — required for WAN/VPN sizing.")

    if isinstance(value, list):
        merged = [str(item).strip() for item in value if str(item).strip()]
        return merged or defaults
    if isinstance(value, str) and value.strip():
        lines = [line.strip(" •\t") for line in value.splitlines() if line.strip()]
        return lines or [value.strip()]

    return defaults


def normalize_project_deliverables(value: Any) -> list[str]:
    """Normalize project deliverables list."""
    if isinstance(value, list) and value:
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        lines = [line.strip(" •\t") for line in value.splitlines() if line.strip()]
        return lines or [value.strip()]
    return list(DEFAULT_PROJECT_DELIVERABLES)


def normalize_acceptance_criteria(value: Any, analysis: dict[str, Any]) -> list[str]:
    """Normalize acceptance criteria checklist, tailored to requirements."""
    criteria: list[str] = []

    if isinstance(value, list) and value:
        criteria = [str(item).strip().lstrip("☑✓✔-• ") for item in value if str(item).strip()]
    elif isinstance(value, str) and value.strip():
        criteria = [
            line.strip().lstrip("☑✓✔-• ")
            for line in value.splitlines()
            if line.strip()
        ]

    if not criteria:
        criteria = list(DEFAULT_ACCEPTANCE_CRITERIA)

    if analysis.get("vpn_required") and not any("vpn" in c.lower() for c in criteria):
        criteria.insert(0, "VPN operational")
    if analysis.get("wifi_required") and not any("wi-fi" in c.lower() or "wifi" in c.lower() for c in criteria):
        criteria.append("Wi-Fi coverage verified")
    if analysis.get("redundancy") and not any("redundan" in c.lower() for c in criteria):
        criteria.append("Redundancy tested")
    if analysis.get("firewall_required") and not any("firewall" in c.lower() for c in criteria):
        criteria.insert(0, "Firewall validated")

    return criteria


def build_bom_from_technical_recommendations(proposal: dict[str, Any]) -> list[dict[str, str]]:
    """Build BOM rows from technical_recommendations when AI omitted bill_of_materials."""
    tech = proposal.get("technical_recommendations")
    if not isinstance(tech, dict):
        return []

    equipment = tech.get("equipment") or []
    rows: list[dict[str, str]] = []
    for item in equipment:
        if not isinstance(item, dict):
            continue
        rows.append({
            "item": str(item.get("category") or "Item"),
            "model": str(item.get("recommended_product") or item.get("product") or MISSING_CONFIRMED),
            "qty": str(item.get("qty") or item.get("quantity") or "1"),
            "unit": "unit",
            "notes": str(item.get("justification") or item.get("rationale") or ""),
        })
    return rows


def _category_key(category: str) -> str | None:
    lowered = category.lower()
    if "firewall" in lowered:
        return "Firewalls"
    if "switch" in lowered:
        return "Switches"
    if "wireless" in lowered or "ap" in lowered:
        return "Wireless"
    if "ups" in lowered:
        return "UPS"
    return None


def apply_hardware_sizing_rules(proposal: dict[str, Any]) -> dict[str, Any]:
    """Align technical recommendation models with project classification tier (exact hardware gate only)."""
    analysis = proposal.get("presales_analysis") or {}
    if not isinstance(analysis, dict) or not can_recommend_exact_hardware(analysis):
        return proposal

    if proposal.get("sizing_confidence") != CONFIDENCE_HIGH:
        return proposal

    classification = proposal.get("project_classification")
    if classification not in HARDWARE_SIZING_MAP:
        return proposal

    sizing = HARDWARE_SIZING_MAP[classification]
    tech = proposal.get("technical_recommendations")
    if not isinstance(tech, dict):
        return proposal

    equipment = tech.get("equipment")
    if not isinstance(equipment, list):
        return proposal

    updated_equipment = []
    for item in equipment:
        if not isinstance(item, dict):
            updated_equipment.append(item)
            continue

        row = dict(item)
        category = str(row.get("category") or "")
        key = _category_key(category)
        if key and key in sizing:
            target = sizing[key]
            current = str(row.get("recommended_product") or row.get("product") or "")
            if not current or current == MISSING_CONFIRMED or key.lower() not in current.lower():
                row["recommended_product"] = target
                if not str(row.get("justification") or "").strip():
                    row["justification"] = (
                        f"Sized for {classification} deployment ({classification} tier reference model)."
                    )
        updated_equipment.append(row)

    tech["equipment"] = updated_equipment
    proposal["technical_recommendations"] = tech
    return proposal


def _scale_hint(classification: str) -> str:
    hints = {
        "Small": "compact phased delivery (4–8 weeks)",
        "Medium": "standard enterprise rollout (8–12 weeks)",
        "Large": "multi-phase deployment (12–20 weeks)",
        "Enterprise": "program-level delivery (20+ weeks)",
    }
    return hints.get(classification, "timeline subject to discovery")


def ensure_proposal_consistency(proposal: dict[str, Any]) -> dict[str, Any]:
    """Ensure classification, confidence, BOM, and recommendations reflect the same scale."""
    analysis = proposal.get("presales_analysis") or {}
    if not isinstance(analysis, dict):
        analysis = normalize_presales_analysis(None)

    confidence_meta = assess_sizing_confidence(analysis)
    proposal.update(confidence_meta)
    proposal["presales_analysis"] = analysis

    employees = analysis.get("employees")
    if confidence_meta.get("force_classification_tbc"):
        classification = MISSING_CONFIRMED
        proposal["project_classification"] = classification
    else:
        classification = proposal.get("project_classification") or classify_project(employees)
        proposal["project_classification"] = classification

    proposal = apply_confidence_based_recommendations(proposal)
    proposal = apply_hardware_sizing_rules(proposal)
    from services.infrastructure_sizing_service import enrich_infrastructure_sizing

    proposal = enrich_infrastructure_sizing(proposal)

    bom = normalize_bill_of_materials(proposal.get("bill_of_materials"))
    if not bom:
        bom = build_bom_from_technical_recommendations(proposal)
    proposal["bill_of_materials"] = bom

    if classification != MISSING_CONFIRMED and proposal.get("sizing_confidence") == CONFIDENCE_HIGH:
        scale_hint = _scale_hint(classification)
        rationale = ""
        tech = proposal.get("technical_recommendations")
        if isinstance(tech, dict):
            rationale = str(tech.get("recommendation_rationale") or "")
            if classification.lower() not in rationale.lower():
                tech["recommendation_rationale"] = (
                    f"{rationale}\n\nClassification: {classification} ({employees} users). "
                    f"Hardware and quantities sized accordingly."
                ).strip()
                proposal["technical_recommendations"] = tech

        summary = str(proposal.get("executive_summary") or "")
        emp_display = employees if not _is_missing_value(employees) else MISSING_CONFIRMED
        branch_display = analysis.get("branches") if not _is_missing_value(analysis.get("branches")) else MISSING_CONFIRMED
        if emp_display != MISSING_CONFIRMED and str(emp_display) not in summary and classification not in summary:
            proposal["executive_summary"] = (
                f"{summary}\n\nProject scale: {classification} "
                f"({emp_display} users, {branch_display} branches)."
            ).strip()

        timeline = proposal.get("project_timeline")
        if isinstance(timeline, list) and timeline and scale_hint:
            first = timeline[0]
            if isinstance(first, dict) and not str(first.get("activities") or "").strip():
                first["activities"] = f"Discovery and design — {scale_hint}"

    return proposal


def enrich_proposal_presales_analysis(
    proposal: dict[str, Any],
    *,
    document_text: str = "",
    pre_extracted: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize presales analysis fields and enforce cross-section consistency."""
    extracted = pre_extracted or extract_requirements_from_text(document_text)

    enriched = dict(proposal)
    enriched["presales_analysis"] = normalize_presales_analysis(
        enriched.get("presales_analysis"),
        pre_extracted=extracted,
    )

    employees = enriched["presales_analysis"].get("employees")
    if not enriched.get("project_classification"):
        enriched["project_classification"] = classify_project(employees)

    confidence_meta = assess_sizing_confidence(enriched["presales_analysis"])
    enriched.update(confidence_meta)

    enriched["design_assumptions"] = normalize_design_assumptions(
        enriched.get("design_assumptions"),
        enriched["presales_analysis"],
    )
    enriched["project_deliverables"] = normalize_project_deliverables(
        enriched.get("project_deliverables")
    )
    enriched["acceptance_criteria"] = normalize_acceptance_criteria(
        enriched.get("acceptance_criteria"),
        enriched["presales_analysis"],
    )

    enriched["bill_of_materials"] = normalize_bill_of_materials(enriched.get("bill_of_materials"))

    return ensure_proposal_consistency(enriched)
