"""
Build a presales validation snapshot from generated proposal JSON for database persistence.

Mirrors the key fields consumed by the frontend Presales Validation component so
history records remain useful after page refresh without recomputing client-side only.
"""

from __future__ import annotations

from typing import Any


def build_presales_validation_snapshot(proposal: dict[str, Any]) -> dict[str, Any]:
    """Extract presales validation data from a structured proposal dict."""
    analysis = proposal.get("presales_analysis") or {}
    sizing_report = proposal.get("infrastructure_sizing_report") or {}

    if not isinstance(analysis, dict):
        analysis = {}
    if not isinstance(sizing_report, dict):
        sizing_report = {}

    sizing_confidence = (
        proposal.get("sizing_confidence")
        or sizing_report.get("sizing_confidence")
        or "LOW"
    )
    project_size = proposal.get("project_classification") or _infer_project_size(analysis)
    complexity = sizing_report.get("project_complexity") or _infer_complexity(analysis)
    engineering_score = _compute_engineering_score(proposal, analysis, sizing_confidence)
    readiness_status = _readiness_from_score(engineering_score)

    return {
        "projectAnalysis": {
            "projectSize": project_size,
            "complexity": complexity,
            "sizingConfidence": sizing_confidence,
        },
        "weightedScoring": {
            "totalScore": engineering_score,
            "color": _score_color(engineering_score),
        },
        "presales_analysis": analysis,
        "infrastructure_sizing_report": sizing_report,
        "missing_sizing_fields": proposal.get("missing_sizing_fields") or [],
        "engineering_notes": proposal.get("engineering_notes") or [],
        "preliminary_recommendations": proposal.get("preliminary_recommendations"),
        "recommendation_notice": proposal.get("recommendation_notice") or "",
        "projectReadiness": {
            "percentage": engineering_score,
            "color": _score_color(engineering_score),
            "status": readiness_status,
            "sizingConfidence": sizing_confidence,
        },
    }


def extract_proposal_metadata(
    proposal: dict[str, Any],
    presales_validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Derive indexed proposal metadata for database storage and history lists."""
    snapshot = presales_validation or build_presales_validation_snapshot(proposal)
    project_analysis = snapshot.get("projectAnalysis") or {}
    readiness = snapshot.get("projectReadiness") or {}
    weighted = snapshot.get("weightedScoring") or {}

    return {
        "project_size": str(project_analysis.get("projectSize") or "Unknown"),
        "complexity": str(project_analysis.get("complexity") or "Medium"),
        "engineering_score": int(weighted.get("totalScore") or readiness.get("percentage") or 0),
        "readiness": str(readiness.get("status") or _readiness_from_confidence(
            project_analysis.get("sizingConfidence") or "LOW"
        )),
    }


def _infer_project_size(analysis: dict[str, Any]) -> str:
    employees = analysis.get("employees")
    try:
        count = int(employees)
    except (TypeError, ValueError):
        return "Unknown"
    if count >= 500:
        return "Large"
    if count >= 100:
        return "Medium"
    if count > 0:
        return "Small"
    return "Unknown"


def _infer_complexity(analysis: dict[str, Any]) -> str:
    flags = sum(
        1
        for key in ("wifi_required", "vpn_required", "firewall_required", "redundancy", "voip", "cloud")
        if analysis.get(key)
    )
    if flags >= 5:
        return "High"
    if flags >= 3:
        return "Medium"
    return "Low"


def _compute_engineering_score(
    proposal: dict[str, Any],
    analysis: dict[str, Any],
    sizing_confidence: str,
) -> int:
    checks = [
        bool(str(proposal.get("executive_summary") or "").strip()),
        bool(str(proposal.get("client_requirements") or "").strip()),
        bool(str(proposal.get("proposed_solution") or "").strip()),
        bool(str(proposal.get("network_architecture") or "").strip()),
        bool(proposal.get("recommended_hardware")) or bool(
            (proposal.get("technical_recommendations") or {}).get("equipment")
        ),
        bool(analysis),
        str(sizing_confidence).upper() == "HIGH",
        not bool(proposal.get("missing_sizing_fields")),
    ]
    if not checks:
        return 0
    return round(sum(1 for item in checks if item) / len(checks) * 100)


def _score_color(score: int) -> str:
    if score >= 80:
        return "green"
    if score >= 60:
        return "amber"
    return "red"


def _readiness_from_score(score: int) -> str:
    if score >= 80:
        return "READY FOR TECHNICAL PROPOSAL"
    if score >= 60:
        return "PRELIMINARY DESIGN"
    return "CLIENT DISCOVERY REQUIRED"


def _readiness_from_confidence(confidence: str) -> str:
    normalized = str(confidence or "LOW").upper()
    if normalized == "HIGH":
        return "READY FOR TECHNICAL PROPOSAL"
    if normalized == "MEDIUM":
        return "PRELIMINARY DESIGN"
    return "CLIENT DISCOVERY REQUIRED"
