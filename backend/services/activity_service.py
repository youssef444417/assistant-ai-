"""
Central activity logging and query service for the enterprise audit trail.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import or_

from db.session import SessionLocal
from models.activity_log import ActivityLog
from models.user import User

logger = logging.getLogger(__name__)


class ActivityAction:
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    CREATE_USER = "CREATE_USER"
    DELETE_USER = "DELETE_USER"
    GENERATE_PROPOSAL = "GENERATE_PROPOSAL"
    UPDATE_PROPOSAL = "UPDATE_PROPOSAL"
    DELETE_PROPOSAL = "DELETE_PROPOSAL"
    STATUS_CHANGED = "STATUS_CHANGED"
    DOWNLOAD_PDF = "DOWNLOAD_PDF"

    ALL = (
        LOGIN,
        LOGOUT,
        CREATE_USER,
        DELETE_USER,
        GENERATE_PROPOSAL,
        UPDATE_PROPOSAL,
        DELETE_PROPOSAL,
        STATUS_CHANGED,
        DOWNLOAD_PDF,
    )


class ActivityEntityType:
    USER = "user"
    PROPOSAL = "proposal"
    SYSTEM = "system"


def extract_client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


def _serialize_timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC).isoformat()
    return value.isoformat()


def _row_to_dict(row: ActivityLog) -> dict[str, Any]:
    metadata = None
    if row.metadata_json:
        try:
            metadata = json.loads(row.metadata_json)
        except json.JSONDecodeError:
            metadata = {"raw": row.metadata_json}

    return {
        "id": row.id,
        "timestamp": _serialize_timestamp(row.timestamp),
        "userId": row.user_id,
        "user_id": row.user_id,
        "username": row.username,
        "role": row.role,
        "action": row.action,
        "entityType": row.entity_type,
        "entity_type": row.entity_type,
        "entityId": row.entity_id,
        "entity_id": row.entity_id,
        "description": row.description,
        "ipAddress": row.ip_address,
        "ip_address": row.ip_address,
        "metadata": metadata,
    }


def log_activity(
    *,
    user: User | None = None,
    username: str | None = None,
    role: str | None = None,
    user_id: str | None = None,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    description: str,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist an activity log entry. Failures are swallowed so core flows are unaffected."""
    resolved_username = username or (user.full_name if user else "System")
    resolved_role = role or (user.role if user else "SYSTEM")
    resolved_user_id = user_id or (user.id if user else None)

    try:
        with SessionLocal() as session:
            session.add(
                ActivityLog(
                    user_id=resolved_user_id,
                    username=resolved_username,
                    role=resolved_role,
                    action=action,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    description=description,
                    ip_address=ip_address,
                    metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
                )
            )
            session.commit()
    except Exception:
        logger.exception("Failed to write activity log for action=%s", action)


def log_activity_for_user(
    user: User,
    *,
    action: str,
    description: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    log_activity(
        user=user,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        ip_address=ip_address,
        metadata=metadata,
    )


def list_activities(
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    action: str | None = None,
    date: str | None = None,
    user_id: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Return paginated activity log entries, newest first."""
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    with SessionLocal() as session:
        query = session.query(ActivityLog)

        if action:
            query = query.filter(ActivityLog.action == action)

        if user_id:
            query = query.filter(ActivityLog.user_id == user_id)

        if date:
            try:
                day = datetime.strptime(date, "%Y-%m-%d").date()
                start = datetime.combine(day, datetime.min.time()).replace(tzinfo=UTC)
                end = datetime.combine(day, datetime.max.time()).replace(tzinfo=UTC)
                query = query.filter(ActivityLog.timestamp >= start, ActivityLog.timestamp <= end)
            except ValueError:
                pass

        if search:
            needle = f"%{search.strip().lower()}%"
            query = query.filter(
                or_(
                    ActivityLog.username.ilike(needle),
                    ActivityLog.description.ilike(needle),
                    ActivityLog.action.ilike(needle),
                    ActivityLog.entity_type.ilike(needle),
                    ActivityLog.entity_id.ilike(needle),
                )
            )

        total = query.count()
        rows = (
            query.order_by(ActivityLog.timestamp.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return [_row_to_dict(row) for row in rows], total


def clear_activity_logs() -> None:
    """Clear all activity logs (useful for tests)."""
    with SessionLocal() as session:
        session.query(ActivityLog).delete()
        session.commit()
