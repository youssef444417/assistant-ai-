"""Shared test helpers for authenticated API integration tests."""

from __future__ import annotations

import os

from app.config import get_settings
from app.storage.proposals_store import clear_proposals
from db.seed import seed_default_admin
from services.activity_service import clear_activity_logs
from services.user_service import clear_users


def enable_auth_bypass_for_tests() -> None:
    os.environ["AUTH_DISABLED"] = "true"
    get_settings.cache_clear()


def disable_auth_bypass_for_tests() -> None:
    os.environ["AUTH_DISABLED"] = "false"
    get_settings.cache_clear()


def reset_test_database(*, auth_bypass: bool = True) -> None:
    from db.database import init_db

    clear_proposals()
    clear_activity_logs()
    clear_users()
    if auth_bypass:
        enable_auth_bypass_for_tests()
    else:
        disable_auth_bypass_for_tests()
    init_db(seed_admin=False)
    seed_default_admin()
