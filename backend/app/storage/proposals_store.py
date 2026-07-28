"""
SQLite-backed proposal history store.

Persists generated proposals via SQLAlchemy so history survives server restarts.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from db.session import SessionLocal
from core.exceptions import ProposalPersistenceError
from models.proposal import Proposal, ProposalStatus
from models.proposal_status_audit import ProposalStatusAudit
from services.presales_validation_service import extract_proposal_metadata


def _serialize_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC).isoformat()
    return value.isoformat()


def _row_to_record(row: Proposal) -> dict[str, Any]:
    proposal_data = json.loads(row.proposal_json)
    presales_validation = None
    if row.presales_validation_json:
        try:
            presales_validation = json.loads(row.presales_validation_json)
        except json.JSONDecodeError:
            presales_validation = None

    engineer_id = row.engineer_id or row.created_by

    return {
        "id": row.id,
        "title": row.title,
        "client": row.client,
        "clientName": row.client,
        "status": row.status,
        "project_size": row.project_size,
        "projectSize": row.project_size,
        "complexity": row.complexity,
        "engineering_score": row.engineering_score,
        "engineeringScore": row.engineering_score,
        "readiness": row.readiness,
        "inputRequirements": row.input_requirements or "",
        "proposal": proposal_data,
        "generatedProposal": proposal_data,
        "presalesValidation": presales_validation,
        "pdf_path": row.pdf_path,
        "pdfPath": row.pdf_path,
        "engineer_id": engineer_id,
        "engineerId": engineer_id,
        "createdBy": engineer_id,
        "created_by": engineer_id,
        "created_at": _serialize_datetime(row.created_at),
        "createdAt": _serialize_datetime(row.created_at),
        "updated_at": _serialize_datetime(row.updated_at),
        "updatedAt": _serialize_datetime(row.updated_at),
    }


def save_proposal(
    proposal: dict[str, Any],
    *,
    input_requirements: str = "",
    presales_validation: dict[str, Any] | None = None,
    created_by: str | None = None,
    status: str = ProposalStatus.DRAFT,
) -> dict[str, Any]:
    """
    Save a generated proposal to SQLite.

    Returns the stored record as a plain dict compatible with existing services.
    """
    title = str(proposal.get("title") or "Technical Proposal").strip()
    client = str(proposal.get("client") or "Client").strip()
    proposal_id = str(uuid.uuid4())
    snapshot = presales_validation
    metadata = extract_proposal_metadata(proposal, snapshot)

    row = Proposal(
        id=proposal_id,
        title=title or "Technical Proposal",
        client=client or "Client",
        engineer_id=created_by,
        status=status,
        project_size=metadata["project_size"],
        complexity=metadata["complexity"],
        engineering_score=metadata["engineering_score"],
        readiness=metadata["readiness"],
        input_requirements=input_requirements or None,
        proposal_json=json.dumps(proposal, ensure_ascii=False),
        presales_validation_json=json.dumps(snapshot, ensure_ascii=False)
        if snapshot
        else None,
        pdf_path=None,
        created_by=created_by or "system",
    )

    logger = logging.getLogger(__name__)
    logger.info(
        "Saving proposal to database (id=%s, engineer_id=%s, title=%r, json_chars=%d)",
        proposal_id,
        created_by,
        title,
        len(row.proposal_json),
    )

    try:
        with SessionLocal() as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            logger.info("Proposal saved successfully (id=%s)", row.id)
            return _row_to_record(row)
    except Exception as exc:
        logger.exception(
            "SQLite proposal save failed (id=%s, engineer_id=%s): %s",
            proposal_id,
            created_by,
            exc,
        )
        raise ProposalPersistenceError(
            f"Failed to save proposal to database: {exc}"
        ) from exc


def get_all_proposals(
    *,
    created_by: str | None = None,
    admin: bool = False,
    query: str | None = None,
    status: str | None = None,
    project_size: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> list[dict[str, Any]]:
    """Return stored proposals ordered oldest-first, optionally scoped and filtered."""
    with SessionLocal() as session:
        db_query = session.query(Proposal)
        if not admin and created_by:
            db_query = db_query.filter(
                (Proposal.engineer_id == created_by) | (Proposal.created_by == created_by)
            )

        if status:
            db_query = db_query.filter(Proposal.status == status)

        if project_size:
            db_query = db_query.filter(Proposal.project_size == project_size)

        if date_from is not None:
            db_query = db_query.filter(Proposal.created_at >= date_from)

        if date_to is not None:
            db_query = db_query.filter(Proposal.created_at <= date_to)

        rows = db_query.order_by(Proposal.created_at.asc()).all()
        records = [_row_to_record(row) for row in rows]

        if query:
            needle = query.strip().lower()
            records = [
                record
                for record in records
                if needle in str(record.get("title") or "").lower()
                or needle in str(record.get("client") or "").lower()
            ]

        return records


def get_proposal_by_id(proposal_id: str) -> dict[str, Any] | None:
    """Return a stored proposal by id, or None if not found."""
    with SessionLocal() as session:
        row = session.get(Proposal, proposal_id)
        if row is None:
            return None
        return _row_to_record(row)


def update_proposal_record(
    proposal_id: str,
    *,
    proposal: dict[str, Any] | None = None,
    pdf_path: str | None = None,
    presales_validation: dict[str, Any] | None = None,
    status: str | None = None,
    title: str | None = None,
    client: str | None = None,
) -> dict[str, Any] | None:
    """Update an existing proposal row."""
    with SessionLocal() as session:
        row = session.get(Proposal, proposal_id)
        if row is None:
            return None

        if proposal is not None:
            row.proposal_json = json.dumps(proposal, ensure_ascii=False)
            row.title = str(proposal.get("title") or row.title).strip() or row.title
            row.client = str(proposal.get("client") or row.client).strip() or row.client
            snapshot = presales_validation or (
                json.loads(row.presales_validation_json)
                if row.presales_validation_json
                else None
            )
            metadata = extract_proposal_metadata(proposal, snapshot)
            row.project_size = metadata["project_size"]
            row.complexity = metadata["complexity"]
            row.engineering_score = metadata["engineering_score"]
            row.readiness = metadata["readiness"]

        if pdf_path is not None:
            row.pdf_path = pdf_path

        if presales_validation is not None:
            row.presales_validation_json = json.dumps(presales_validation, ensure_ascii=False)
            if proposal is None:
                proposal_data = json.loads(row.proposal_json)
                metadata = extract_proposal_metadata(proposal_data, presales_validation)
                row.project_size = metadata["project_size"]
                row.complexity = metadata["complexity"]
                row.engineering_score = metadata["engineering_score"]
                row.readiness = metadata["readiness"]

        if status is not None:
            row.status = status

        if title is not None:
            row.title = title.strip() or row.title

        if client is not None:
            row.client = client.strip() or row.client

        session.commit()
        session.refresh(row)
        return _row_to_record(row)


def delete_proposal(proposal_id: str) -> bool:
    """Delete a proposal by id. Returns True when a row was removed."""
    with SessionLocal() as session:
        row = session.get(Proposal, proposal_id)
        if row is None:
            return False
        session.delete(row)
        session.commit()
        return True


def save_proposal_status_audit(
    proposal_id: str,
    *,
    previous_status: str,
    new_status: str,
    updated_by: str | None,
) -> None:
    """Persist an audit entry for a proposal status transition."""
    with SessionLocal() as session:
        session.add(
            ProposalStatusAudit(
                proposal_id=proposal_id,
                previous_status=previous_status,
                new_status=new_status,
                updated_by=updated_by,
            )
        )
        session.commit()


def get_proposal_status_audits(proposal_id: str) -> list[dict[str, Any]]:
    """Return status audit entries for a proposal, newest first."""
    with SessionLocal() as session:
        rows = (
            session.query(ProposalStatusAudit)
            .filter(ProposalStatusAudit.proposal_id == proposal_id)
            .order_by(ProposalStatusAudit.updated_at.desc())
            .all()
        )
        return [
            {
                "id": row.id,
                "proposalId": row.proposal_id,
                "previousStatus": row.previous_status,
                "newStatus": row.new_status,
                "updatedBy": row.updated_by,
                "updatedAt": _serialize_datetime(row.updated_at),
            }
            for row in rows
        ]


def clear_proposals() -> None:
    """Clear all stored proposals (useful for tests)."""
    with SessionLocal() as session:
        session.query(ProposalStatusAudit).delete()
        session.query(Proposal).delete()
        session.commit()
