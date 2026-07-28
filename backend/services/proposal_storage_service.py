"""
Proposal persistence helpers built on the SQLite proposals store.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from app.storage.proposals_store import (
    delete_proposal as delete_stored_proposal,
    get_all_proposals,
    get_proposal_by_id,
    save_proposal,
    save_proposal_status_audit,
    update_proposal_record,
)
from db.session import SessionLocal
from core.exceptions import AppError, ProposalNotFoundError
from models.proposal import ProposalStatus
from models.user import User, UserRole
from services.activity_service import (
    ActivityAction,
    ActivityEntityType,
    log_activity_for_user,
)
from services.presales_validation_service import build_presales_validation_snapshot
from services.user_service import AuthorizationError, get_user_by_id


def _is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN


def _owner_id(record: dict[str, Any]) -> str | None:
    return record.get("engineerId") or record.get("engineer_id") or record.get("createdBy") or record.get("created_by")


def _assert_can_access(record: dict[str, Any], user: User) -> None:
    if _is_admin(user):
        return
    owner = _owner_id(record)
    if owner != user.id:
        raise AuthorizationError("You do not have access to this proposal.")


def _assert_can_modify(record: dict[str, Any], user: User) -> None:
    if _is_admin(user):
        return
    owner = _owner_id(record)
    if owner != user.id:
        raise AuthorizationError("You do not have permission to modify this proposal.")


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def list_proposals(
    *,
    user: User,
    scope: str = "mine",
    query: str | None = None,
    status: str | None = None,
    project_size: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[dict[str, Any]]:
    """Return proposals visible to the user, newest first."""
    admin_view = _is_admin(user) and scope == "all"
    records = get_all_proposals(
        created_by=user.id,
        admin=admin_view,
        query=query,
        status=status,
        project_size=project_size,
        date_from=_parse_datetime(date_from),
        date_to=_parse_datetime(date_to),
    )
    return list(reversed(records))


def get_proposal(proposal_id: str, *, user: User) -> dict[str, Any]:
    """Return one stored proposal or raise if missing or forbidden."""
    record = get_proposal_by_id(proposal_id)
    if record is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
    _assert_can_access(record, user)
    return record


def update_proposal(
    proposal_id: str,
    *,
    user: User,
    proposal: dict[str, Any] | None = None,
    status: str | None = None,
    title: str | None = None,
    client: str | None = None,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Update proposal content and/or workflow status."""
    record = get_proposal_by_id(proposal_id)
    if record is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
    _assert_can_modify(record, user)

    if status is not None:
        _validate_proposal_status(status)

    presales_validation = None
    if proposal is not None:
        presales_validation = build_presales_validation_snapshot(proposal)

    updated = update_proposal_record(
        proposal_id,
        proposal=proposal,
        presales_validation=presales_validation,
        status=status,
        title=title,
        client=client,
    )
    if updated is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")

    if proposal is not None or title is not None or client is not None:
        client_name = updated.get("client") or updated.get("clientName") or "Client"
        log_activity_for_user(
            user,
            action=ActivityAction.UPDATE_PROPOSAL,
            entity_type=ActivityEntityType.PROPOSAL,
            entity_id=proposal_id,
            description=f'{user.full_name} updated proposal for {client_name}',
            ip_address=ip_address,
            metadata={
                "proposalId": proposal_id,
                "client": client_name,
                "title": updated.get("title"),
            },
        )
    return updated


def update_proposal_status(
    proposal_id: str,
    *,
    user: User,
    status: str,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Update only the workflow status for a stored proposal."""
    record = get_proposal_by_id(proposal_id)
    if record is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
    _assert_can_modify(record, user)

    current_status = record.get("status") or ProposalStatus.DRAFT
    _validate_proposal_status(status)

    if status == current_status:
        return record

    _validate_status_transition(current_status, status)

    updated = update_proposal_record(proposal_id, status=status)
    if updated is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")

    save_proposal_status_audit(
        proposal_id,
        previous_status=current_status,
        new_status=status,
        updated_by=user.id,
    )

    client_name = updated.get("client") or updated.get("clientName") or "Client"
    log_activity_for_user(
        user,
        action=ActivityAction.STATUS_CHANGED,
        entity_type=ActivityEntityType.PROPOSAL,
        entity_id=proposal_id,
        description=(
            f"Proposal status changed for {client_name}: "
            f"{current_status} → {status}"
        ),
        ip_address=ip_address,
        metadata={
            "proposalId": proposal_id,
            "client": client_name,
            "title": updated.get("title"),
            "previousStatus": current_status,
            "newStatus": status,
        },
    )
    return updated


def _validate_proposal_status(status: str) -> None:
    if status not in ProposalStatus.ALL:
        raise AppError(
            f"Invalid proposal status. Allowed values: {', '.join(ProposalStatus.ALL)}.",
            status_code=400,
            code="INVALID_STATUS",
        )


def _validate_status_transition(current_status: str, new_status: str) -> None:
    if ProposalStatus.is_valid_transition(current_status, new_status):
        return
    allowed = ProposalStatus.allowed_transitions_from(current_status)
    if allowed:
        allowed_text = ", ".join(allowed)
        message = (
            f"Invalid status transition from '{current_status}' to '{new_status}'. "
            f"Allowed next statuses: {allowed_text}."
        )
    else:
        message = f"Status '{current_status}' is terminal and cannot be changed."
    raise AppError(message, status_code=400, code="INVALID_STATUS_TRANSITION")


def _resolve_engineer_name(engineer_id: str | None) -> str | None:
    if not engineer_id:
        return None
    with SessionLocal() as session:
        user = get_user_by_id(session, engineer_id)
        return user.full_name if user else None


def delete_proposal(proposal_id: str, *, user: User, ip_address: str | None = None) -> None:
    """Delete a stored proposal. Owners and administrators may delete."""
    record = get_proposal_by_id(proposal_id)
    if record is None:
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
    _assert_can_modify(record, user)

    client_name = record.get("client") or record.get("clientName") or "Client"
    title = record.get("title") or "Technical Proposal"

    if not delete_stored_proposal(proposal_id):
        raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")

    log_activity_for_user(
        user,
        action=ActivityAction.DELETE_PROPOSAL,
        entity_type=ActivityEntityType.PROPOSAL,
        entity_id=proposal_id,
        description=f'{user.full_name} deleted proposal "{title}" for {client_name}',
        ip_address=ip_address,
        metadata={
            "proposalId": proposal_id,
            "client": client_name,
            "title": title,
        },
    )


def save_proposal_with_pdf(
    proposal_data: dict[str, Any],
    pdf_result: dict[str, str],
    *,
    proposal_id: str | None = None,
    user: User | None = None,
) -> dict[str, Any]:
    """Link a generated PDF to a proposal record."""
    pdf_path = pdf_result.get("file_path") or pdf_result.get("filename", "")
    presales_validation = build_presales_validation_snapshot(proposal_data)
    created_by = user.id if user else None

    if proposal_id:
        record = get_proposal_by_id(proposal_id)
        if record is None:
            raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
        if user is not None:
            _assert_can_access(record, user)
        updated = update_proposal_record(
            proposal_id,
            proposal=proposal_data,
            pdf_path=pdf_path,
            presales_validation=presales_validation,
        )
        if updated is None:
            raise ProposalNotFoundError(f"Proposal '{proposal_id}' was not found.")
        return updated

    scoped_records = list_proposals(user=user) if user else list(reversed(get_all_proposals()))
    record = next((item for item in scoped_records if not item.get("pdf_path")), None)
    if record is None:
        record = save_proposal(
            proposal_data,
            presales_validation=presales_validation,
            created_by=created_by,
        )
        proposal_id = record["id"]
    else:
        proposal_id = record["id"]

    updated = update_proposal_record(
        proposal_id,
        proposal=proposal_data,
        pdf_path=pdf_path,
        presales_validation=presales_validation,
    )
    return updated or record


def resolve_pdf_path(record: dict[str, Any]) -> Path:
    """Resolve the on-disk PDF path for a stored proposal."""
    pdf_path_value = record.get("pdf_path")
    if not pdf_path_value:
        raise ProposalNotFoundError("PDF has not been generated for this proposal yet.")

    pdf_path = Path(pdf_path_value)
    if not pdf_path.is_file():
        raise ProposalNotFoundError("Stored PDF file was not found on disk.")

    return pdf_path


def count_proposals_for_user(user: User) -> int:
    return len(list_proposals(user=user))


def proposal_to_list_item(record: dict[str, Any]) -> dict[str, Any]:
    """Serialize a proposal for list endpoints."""
    engineer_id = record.get("engineerId") or record.get("engineer_id") or record.get("createdBy")
    engineer_name = _resolve_engineer_name(engineer_id)
    return {
        "id": record["id"],
        "title": record["title"],
        "client": record["client"],
        "clientName": record.get("clientName") or record["client"],
        "status": record.get("status") or ProposalStatus.DRAFT,
        "project_size": record.get("project_size") or record.get("projectSize"),
        "projectSize": record.get("projectSize") or record.get("project_size"),
        "complexity": record.get("complexity"),
        "engineering_score": record.get("engineering_score") or record.get("engineeringScore"),
        "engineeringScore": record.get("engineeringScore") or record.get("engineering_score"),
        "readiness": record.get("readiness"),
        "created_at": record["created_at"],
        "createdAt": record.get("createdAt") or record["created_at"],
        "updated_at": record.get("updated_at"),
        "updatedAt": record.get("updatedAt") or record.get("updated_at"),
        "has_pdf": bool(record.get("pdf_path")),
        "engineer_id": engineer_id,
        "engineerId": engineer_id,
        "engineer_name": engineer_name,
        "engineerName": engineer_name,
        "sizing_confidence": _extract_sizing_confidence(record),
        "sizingConfidence": _extract_sizing_confidence(record),
    }


def proposal_to_detail(record: dict[str, Any]) -> dict[str, Any]:
    """Serialize a proposal for detail endpoints."""
    proposal = record.get("proposal") or record.get("generatedProposal") or {}
    current_status = record.get("status") or ProposalStatus.DRAFT
    engineer_id = record.get("engineerId") or record.get("engineer_id") or record.get("createdBy")
    engineer_name = _resolve_engineer_name(engineer_id)
    return {
        "id": record["id"],
        "title": record["title"],
        "client": record["client"],
        "clientName": record.get("clientName") or record["client"],
        "status": current_status,
        "allowed_status_transitions": list(ProposalStatus.allowed_transitions_from(current_status)),
        "allowedStatusTransitions": list(ProposalStatus.allowed_transitions_from(current_status)),
        "project_size": record.get("project_size") or record.get("projectSize"),
        "projectSize": record.get("projectSize") or record.get("project_size"),
        "complexity": record.get("complexity"),
        "engineering_score": record.get("engineering_score") or record.get("engineeringScore"),
        "engineeringScore": record.get("engineeringScore") or record.get("engineering_score"),
        "readiness": record.get("readiness"),
        "inputRequirements": record.get("inputRequirements") or "",
        "proposal": proposal,
        "generatedProposal": proposal,
        "presalesValidation": record.get("presalesValidation"),
        "pdf_path": record.get("pdf_path"),
        "pdfPath": record.get("pdf_path"),
        "download_url": f"/api/v1/proposals/{record['id']}/pdf" if record.get("pdf_path") else None,
        "engineer_id": engineer_id,
        "engineerId": engineer_id,
        "engineer_name": engineer_name,
        "engineerName": engineer_name,
        "createdBy": record.get("createdBy") or record.get("engineer_id"),
        "created_at": record["created_at"],
        "createdAt": record.get("createdAt") or record["created_at"],
        "updated_at": record.get("updated_at"),
        "updatedAt": record.get("updatedAt") or record.get("updated_at"),
    }


def _extract_sizing_confidence(record: dict[str, Any]) -> str | None:
    presales = record.get("presalesValidation") or {}
    project_analysis = presales.get("projectAnalysis") or {}
    if project_analysis.get("sizingConfidence"):
        return str(project_analysis["sizingConfidence"])

    proposal = record.get("proposal") or record.get("generatedProposal") or {}
    if proposal.get("sizing_confidence"):
        return str(proposal["sizing_confidence"])
    return None
