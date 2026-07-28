"""
Normalize and validate AI proposal JSON before Pydantic schema validation.

Coerces common AI output variations (e.g. list values where strings are expected)
without changing prompts or the StructuredProposal schema contract.
"""

from __future__ import annotations

import logging
from typing import Any

from core.exceptions import AIGenerationError

logger = logging.getLogger(__name__)

# Fields that must be strings in StructuredProposal but the model sometimes returns as lists.
_STRING_FIELDS: tuple[str, ...] = (
    "executive_summary",
    "client_requirements",
    "problem_analysis",
    "objectives",
    "proposed_solution",
    "network_architecture",
    "network_topology",
    "ip_addressing_strategy",
    "vlan_design",
    "testing_validation",
    "documentation",
    "training",
    "maintenance_support",
    "conclusion",
    "recommendation_notice",
)

# Minimum top-level keys expected from the AI layer.
_REQUIRED_FIELDS: tuple[str, ...] = (
    "title",
    "executive_summary",
    "client_requirements",
    "proposed_solution",
    "technical_recommendations",
)


def _coerce_to_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        lines: list[str] = []
        for item in value:
            text = str(item).strip()
            if not text:
                continue
            lines.append(text if text.startswith("•") else f"• {text}")
        return "\n".join(lines)
    if isinstance(value, dict):
        return "\n".join(f"{key}: {val}" for key, val in value.items())
    return str(value).strip()


def validate_proposal_json_structure(data: Any) -> dict[str, Any]:
    """Ensure parsed AI output is a JSON object with required fields."""
    if not isinstance(data, dict):
        raise AIGenerationError(
            f"AI JSON must be an object, received {type(data).__name__}."
        )

    missing = [field for field in _REQUIRED_FIELDS if not data.get(field)]
    if missing:
        raise AIGenerationError(
            "AI JSON missing required fields: "
            + ", ".join(missing)
            + "."
        )

    return data


def normalize_structured_proposal_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Coerce AI payload shapes to match StructuredProposal expectations."""
    normalized = dict(data)

    for field in _STRING_FIELDS:
        if field in normalized and normalized[field] is not None:
            coerced = _coerce_to_str(normalized[field])
            if coerced != normalized[field]:
                logger.info(
                    "Normalized AI field %r from %s to string (%d chars)",
                    field,
                    type(normalized[field]).__name__,
                    len(coerced),
                )
            normalized[field] = coerced

    return normalized


def prepare_structured_proposal_payload(data: Any) -> dict[str, Any]:
    """Validate and normalize parsed AI JSON before schema validation."""
    validated = validate_proposal_json_structure(data)
    return normalize_structured_proposal_payload(validated)
