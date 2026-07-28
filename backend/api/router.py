"""
Top-level API router that aggregates all versioned route modules.

Adding a new API version later (e.g. v2) means creating api/v2/ and
including its router here — the main app stays unchanged.
"""

from fastapi import APIRouter

from api.v1.activity import router as activity_router
from api.v1.auth import router as auth_router
from api.v1.dashboard import router as dashboard_router
from api.v1.documents import router as documents_router
from api.v1.health import router as health_router
from api.v1.proposals import router as proposals_router

# Aggregated v1 router — mounted in main.py with prefix="/api/v1".
router = APIRouter()

# Register individual v1 route modules.
router.include_router(health_router)
router.include_router(auth_router)
router.include_router(activity_router)
router.include_router(dashboard_router)
router.include_router(documents_router)
router.include_router(proposals_router)
