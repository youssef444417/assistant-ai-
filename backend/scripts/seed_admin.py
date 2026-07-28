#!/usr/bin/env python3
"""
CLI entry point: seed the initial Prologic administrator account.

Usage (from backend/ directory):
    python scripts/seed_admin.py
    npm run seed
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure backend root is on sys.path when executed as a script.
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from db.seed import seed_admin_user


def main() -> int:
    result = seed_admin_user()
    print(result.message)
    return 0 if result.created or "already exists" in result.message.lower() else 1


if __name__ == "__main__":
    raise SystemExit(main())
