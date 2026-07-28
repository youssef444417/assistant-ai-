"""
Intelligent Technical Recommendation Engine.

Shapes AI output like a senior presales network engineer: sizing equipment from
project scale (users, branches, redundancy, security, wireless, scalability).
"""

from __future__ import annotations

from typing import Any

MISSING_INFO_PLACEHOLDER = "To be confirmed with client."

TECHNICAL_RECOMMENDATION_ENGINE_INSTRUCTIONS = """
[TECHNICAL RECOMMENDATION ENGINE — SENIOR PRE-SALES NETWORK ENGINEER]

You MUST behave like a senior presales network engineer at Prologic Tunisia.

Before recommending equipment, analyse the client request for:
- number of users (estimate realistically if not stated)
- number of branches / sites
- redundancy requirements (HA, dual links, failover)
- security requirements (NGFW, IPS, VPN, segmentation)
- wireless requirements (coverage, density, Wi-Fi standard)
- scalability and future growth headroom

Recommendations MUST scale with project size. A 50-user site is NOT the same as 500 users.
Do NOT always recommend the same models — size switches, firewalls, APs, and UPS accordingly.

SIZING CONFIDENCE GATE (MANDATORY):
- HIGH confidence (employees > 50 AND branches AND bandwidth confirmed): exact hardware models and full BOM allowed
- MEDIUM confidence (partial sizing or employees ≤ 50): use "To Be Confirmed (requires discovery phase)" — "Preliminary Recommendation Only"
- LOW confidence (critical sizing missing): preliminary architecture ONLY — NO exact FortiGate/Catalyst/Aruba SKUs; project_classification "To Be Confirmed"
Never assume a small office. Never use 0 for unknown numeric values — use "To Be Confirmed".
When preliminary, set recommendation_notice and explain which discovery information is required.

Populate the `technical_recommendations` field with this exact structure:

{
  "equipment": [
    {
      "category": "Switches | Firewalls | Wireless | Routers | Servers | UPS | Cabling",
      "recommended_product": "vendor model with variant (e.g. HA pair notation)",
      "qty": "integer or string quantity",
      "justification": "technical reason: capacity, PoE, throughput, HA, coverage, etc."
    }
  ],
  "recommendation_rationale": "Multi-paragraph narrative titled 'Recommendation Rationale' explaining WHY the stack was selected. Cover capacity, scalability, redundancy, security, and maintainability. Do NOT simply list hardware.",
  "alternatives": [
    {
      "primary": "primary recommended product",
      "alternative": "comparable enterprise alternative",
      "reason": "when/why the alternative is suitable (e.g. customer standards)"
    }
  ]
}

RULES:
1. Include realistic enterprise quantities (e.g. 2 firewalls for HA, AP count based on users/floor area).
2. Cover all relevant categories for the project — not only switches.
3. Provide at least 2–3 alternative rows for major platforms (switch, firewall, wireless).
4. Mirror key equipment into `recommended_hardware` for backward compatibility:
   each entry: category, product (same as recommended_product), rationale (justification).
5. If sizing inputs are missing, state assumptions briefly in recommendation_rationale and use
   "To Be Confirmed" or "To Be Confirmed (requires discovery phase)" where a specific value cannot be estimated.
"""


def _coerce_equipment_row(item: Any) -> dict[str, str]:
    if not isinstance(item, dict):
        return {
            "category": "General",
            "recommended_product": str(item),
            "qty": "1",
            "justification": MISSING_INFO_PLACEHOLDER,
        }

    product = (
        item.get("recommended_product")
        or item.get("product")
        or item.get("model")
        or MISSING_INFO_PLACEHOLDER
    )
    justification = (
        item.get("justification")
        or item.get("rationale")
        or item.get("reason")
        or MISSING_INFO_PLACEHOLDER
    )
    qty = item.get("qty") or item.get("quantity") or "1"
    confidence = item.get("confidence") or ""

    row = {
        "category": str(item.get("category") or "General"),
        "recommended_product": str(product),
        "qty": str(qty),
        "justification": str(justification),
    }
    if confidence:
        row["confidence"] = str(confidence)
    return row


def _coerce_alternative_row(item: Any) -> dict[str, str]:
    if not isinstance(item, dict):
        return {
            "primary": str(item),
            "alternative": MISSING_INFO_PLACEHOLDER,
            "reason": MISSING_INFO_PLACEHOLDER,
        }

    return {
        "primary": str(item.get("primary") or item.get("product") or MISSING_INFO_PLACEHOLDER),
        "alternative": str(item.get("alternative") or MISSING_INFO_PLACEHOLDER),
        "reason": str(item.get("reason") or item.get("rationale") or MISSING_INFO_PLACEHOLDER),
    }


def normalize_technical_recommendations(value: Any) -> dict[str, Any]:
    """Normalize technical_recommendations from AI output into a consistent dict."""
    if isinstance(value, str):
        return {
            "equipment": [],
            "recommendation_rationale": value.strip() or MISSING_INFO_PLACEHOLDER,
            "alternatives": [],
        }

    if not isinstance(value, dict):
        return {
            "equipment": [{
                "category": "General",
                "recommended_product": MISSING_INFO_PLACEHOLDER,
                "qty": "1",
                "justification": MISSING_INFO_PLACEHOLDER,
            }],
            "recommendation_rationale": MISSING_INFO_PLACEHOLDER,
            "alternatives": [],
        }

    equipment_raw = value.get("equipment") or value.get("items") or []
    if isinstance(equipment_raw, dict):
        equipment_raw = [equipment_raw]

    equipment = [_coerce_equipment_row(item) for item in equipment_raw if item]
    if not equipment:
        equipment = [{
            "category": "General",
            "recommended_product": MISSING_INFO_PLACEHOLDER,
            "qty": "1",
            "justification": MISSING_INFO_PLACEHOLDER,
        }]

    alternatives_raw = value.get("alternatives") or []
    alternatives = [_coerce_alternative_row(item) for item in alternatives_raw if item]

    rationale = (
        value.get("recommendation_rationale")
        or value.get("rationale")
        or value.get("recommendation_rationale_text")
        or ""
    )
    if not str(rationale).strip():
        rationale = MISSING_INFO_PLACEHOLDER

    return {
        "equipment": equipment,
        "recommendation_rationale": str(rationale).strip(),
        "alternatives": alternatives,
    }


def sync_recommended_hardware(proposal: dict[str, Any]) -> dict[str, Any]:
    """Mirror technical_recommendations equipment into recommended_hardware."""
    tech = proposal.get("technical_recommendations")
    if not tech:
        return proposal

    normalized = normalize_technical_recommendations(tech)
    hardware = [
        {
            "category": row["category"],
            "product": row["recommended_product"],
            "rationale": row["justification"],
            **({"qty": row["qty"]} if row.get("qty") else {}),
            **({"confidence": row["confidence"]} if row.get("confidence") else {}),
        }
        for row in normalized["equipment"]
    ]

    existing = proposal.get("recommended_hardware")
    if not existing or existing == MISSING_INFO_PLACEHOLDER:
        proposal["recommended_hardware"] = hardware
    elif isinstance(existing, list) and len(existing) == 1:
        first = existing[0] if existing else {}
        if isinstance(first, dict) and first.get("product") == MISSING_INFO_PLACEHOLDER:
            proposal["recommended_hardware"] = hardware

    return proposal


def enrich_proposal_recommendations(proposal: dict[str, Any]) -> dict[str, Any]:
    """Normalize and sync technical recommendation fields on a proposal dict."""
    enriched = dict(proposal)
    if enriched.get("technical_recommendations") is not None:
        enriched["technical_recommendations"] = normalize_technical_recommendations(
            enriched["technical_recommendations"]
        )
    return sync_recommended_hardware(enriched)
