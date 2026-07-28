"""
Dashboard analytics aggregation from SQLite.

Queries the same ORM models and tables used by Proposal History,
Proposal Workflow, User Management, and Activity Log.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, or_

from app.storage.proposals_store import _row_to_record
from db.session import SessionLocal
from models.activity_log import ActivityLog
from models.proposal import Proposal, ProposalStatus
from models.user import User, UserRole
from services.proposal_storage_service import proposal_to_list_item


def _serialize_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC).isoformat()
    return value.isoformat()


def _month_start() -> datetime:
    now = datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _proposal_scope(user: User, is_admin: bool):
    """Same visibility rules as Proposal History (get_all_proposals)."""
    if is_admin:
        return True
    return or_(Proposal.engineer_id == user.id, Proposal.created_by == user.id)


def get_dashboard_stats(user: User) -> dict[str, Any]:
    """Build dashboard analytics from live SQLite data via existing ORM models."""
    is_admin = user.role == UserRole.ADMIN
    scope = _proposal_scope(user, is_admin)
    month_start = _month_start()

    with SessionLocal() as session:
        proposals_q = session.query(Proposal).filter(scope)

        # Total Proposals — COUNT(*)
        total_proposals = proposals_q.count()

        # Presales Engineers — COUNT(users) WHERE role = PRESALES_ENGINEER
        engineers_count = None
        if is_admin:
            engineers_count = (
                session.query(User)
                .filter(User.role == UserRole.PRESALES_ENGINEER)
                .count()
            )

        # Proposals This Month — COUNT WHERE created_at >= month start
        proposals_this_month = proposals_q.filter(Proposal.created_at >= month_start).count()

        # Average Engineering Score — AVG(engineering_score), 0 when none
        avg_value = (
            session.query(func.avg(Proposal.engineering_score))
            .filter(scope, Proposal.engineering_score.isnot(None))
            .scalar()
        )
        average_score = round(float(avg_value), 1) if avg_value is not None else 0.0

        # Ready / Discovery — engineering_score is the numeric readiness percentage
        ready_count = proposals_q.filter(Proposal.engineering_score >= 90).count()
        discovery_count = proposals_q.filter(
            or_(Proposal.engineering_score < 90, Proposal.engineering_score.is_(None))
        ).count()

        # Proposal Status — GROUP BY status
        status_rows = (
            session.query(Proposal.status, func.count(Proposal.id))
            .filter(scope)
            .group_by(Proposal.status)
            .all()
        )
        status_map = {status: count for status, count in status_rows}
        proposal_status = []
        for status in ProposalStatus.ALL:
            count = status_map.get(status, 0)
            percentage = round((count / total_proposals) * 100, 1) if total_proposals else 0.0
            proposal_status.append({"status": status, "count": count, "percentage": percentage})

        # Recent Proposals — latest 10 ORDER BY created_at DESC
        recent_rows = (
            session.query(Proposal)
            .filter(scope)
            .order_by(Proposal.created_at.desc())
            .limit(10)
            .all()
        )
        recent_proposals = []
        for row in recent_rows:
            record = _row_to_record(row)
            item = proposal_to_list_item(record)
            recent_proposals.append(
                {
                    "id": item["id"],
                    "client": item["client"],
                    "clientName": item["clientName"],
                    "engineer_name": item.get("engineer_name") or item.get("engineerName"),
                    "engineerName": item.get("engineerName") or item.get("engineer_name"),
                    "status": item.get("status") or ProposalStatus.DRAFT,
                    "engineering_score": item.get("engineering_score"),
                    "engineeringScore": item.get("engineeringScore"),
                    "created_at": item.get("created_at"),
                    "createdAt": item.get("createdAt"),
                }
            )

        # Recent Activity — latest 10 from activity_logs ORDER BY timestamp DESC
        activity_q = session.query(ActivityLog)
        if not is_admin:
            activity_q = activity_q.filter(ActivityLog.user_id == user.id)
        activity_rows = (
            activity_q.order_by(ActivityLog.timestamp.desc()).limit(10).all()
        )
        recent_activity = [
            {
                "id": row.id,
                "timestamp": _serialize_datetime(row.timestamp),
                "username": row.username,
                "action": row.action,
                "description": row.description,
            }
            for row in activity_rows
        ]

        # Top Clients — GROUP BY client ORDER BY COUNT DESC LIMIT 5
        top_client_rows = (
            session.query(Proposal.client, func.count(Proposal.id))
            .filter(scope)
            .group_by(Proposal.client)
            .order_by(func.count(Proposal.id).desc())
            .limit(5)
            .all()
        )
        top_clients = [
            {"client": client, "total_proposals": count, "totalProposals": count}
            for client, count in top_client_rows
        ]

        # Engineer Performance — GROUP BY engineer_id (proposal owner)
        engineer_performance: list[dict[str, Any]] = []
        if is_admin:
            perf_rows = (
                session.query(
                    Proposal.engineer_id,
                    func.count(Proposal.id),
                    func.avg(Proposal.engineering_score),
                    func.sum(
                        case((Proposal.status == ProposalStatus.APPROVED, 1), else_=0)
                    ),
                )
                .filter(Proposal.engineer_id.isnot(None))
                .group_by(Proposal.engineer_id)
                .order_by(func.count(Proposal.id).desc())
                .all()
            )
            engineer_ids = [row[0] for row in perf_rows if row[0]]
            name_map = {}
            if engineer_ids:
                users = session.query(User).filter(User.id.in_(engineer_ids)).all()
                name_map = {u.id: u.full_name for u in users}

            for engineer_id, generated, avg_score, approved in perf_rows:
                avg_perf = round(float(avg_score), 1) if avg_score is not None else 0.0
                engineer_performance.append(
                    {
                        "engineer_id": engineer_id,
                        "engineerId": engineer_id,
                        "engineer_name": name_map.get(engineer_id, "Unknown Engineer"),
                        "engineerName": name_map.get(engineer_id, "Unknown Engineer"),
                        "generated_proposals": generated,
                        "generatedProposals": generated,
                        "average_score": avg_perf,
                        "averageScore": avg_perf,
                        "approved_proposals": int(approved or 0),
                        "approvedProposals": int(approved or 0),
                    }
                )

    return {
        "success": True,
        "total_proposals": total_proposals,
        "totalProposals": total_proposals,
        "engineers": engineers_count,
        "proposals_this_month": proposals_this_month,
        "proposalsThisMonth": proposals_this_month,
        "average_score": average_score,
        "averageScore": average_score,
        "ready_count": ready_count,
        "readyCount": ready_count,
        "discovery_count": discovery_count,
        "discoveryCount": discovery_count,
        "proposal_status": proposal_status,
        "proposalStatus": proposal_status,
        "recent_proposals": recent_proposals,
        "recentProposals": recent_proposals,
        "recent_activity": recent_activity,
        "recentActivity": recent_activity,
        "top_clients": top_clients,
        "topClients": top_clients,
        "engineer_performance": engineer_performance,
        "engineerPerformance": engineer_performance,
    }
