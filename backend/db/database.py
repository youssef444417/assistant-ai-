"""
Database engine configuration and table initialization.

Responsible for:
  - Creating the SQLAlchemy Engine
  - Ensuring the SQLite file directory exists
  - Creating all tables on startup via Base.metadata.create_all()
"""

import logging
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

from app.config import get_settings
from models import Base  # noqa: F401 — imports register all models with Base.metadata

logger = logging.getLogger(__name__)


def _ensure_sqlite_directory(database_url: str) -> None:
    """
    Create the parent folder for a SQLite file if it does not exist.

    For `sqlite:///./data/app.db`, this creates the `data/` directory.
    Non-SQLite URLs are ignored (no directory setup needed).
    """
    if not database_url.startswith("sqlite:///"):
        return

    # Strip the sqlite:/// prefix to get the filesystem path.
    db_path = database_url.removeprefix("sqlite:///")

    # In-memory databases (sqlite:///:memory:) have no file path.
    if db_path == ":memory:":
        return

    directory = Path(db_path).parent
    if directory and not directory.exists():
        directory.mkdir(parents=True, exist_ok=True)
        logger.info("Created database directory: %s", directory.resolve())


def _configure_sqlite_engine(engine: Engine) -> None:
    """
    Enable foreign-key enforcement for SQLite connections.

    SQLite disables FK constraints by default; this turns them on per connection.
    """

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_db_engine() -> Engine:
    """
    Build and return the SQLAlchemy Engine from application settings.

    `check_same_thread=False` is required for SQLite when the same engine
    is used across FastAPI request threads.
    """
    settings = get_settings()
    _ensure_sqlite_directory(settings.DATABASE_URL)

    connect_args: dict[str, bool] = {}
    if settings.DATABASE_URL.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_engine(
        settings.DATABASE_URL,
        connect_args=connect_args,
        echo=settings.DEBUG,  # Log SQL statements when DEBUG is enabled.
    )

    if settings.DATABASE_URL.startswith("sqlite"):
        _configure_sqlite_engine(engine)

    return engine


# Single shared engine instance for the application process.
engine = create_db_engine()


def _migrate_proposals_table() -> None:
    """
    Ensure the proposals table matches the current schema.

    Handles legacy integer-id tables and adds new columns on existing databases.
    """
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "proposals" not in inspector.get_table_names():
        return

    column_names = {column["name"] for column in inspector.get_columns("proposals")}

    if "proposal_json" not in column_names:
        logger.warning("Detected legacy proposals table schema — recreating proposals table.")
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS proposals"))
        return

    new_columns = {
        "input_requirements": "TEXT",
        "presales_validation_json": "TEXT",
        "created_by": "VARCHAR(255)",
        "engineer_id": "VARCHAR(36)",
        "status": "VARCHAR(32)",
        "project_size": "VARCHAR(64)",
        "complexity": "VARCHAR(64)",
        "engineering_score": "INTEGER",
        "readiness": "VARCHAR(128)",
    }
    with engine.begin() as connection:
        for column_name, column_type in new_columns.items():
            if column_name not in column_names:
                logger.info("Adding proposals column: %s", column_name)
                connection.execute(
                    text(f"ALTER TABLE proposals ADD COLUMN {column_name} {column_type}")
                )

        connection.execute(
            text(
                "UPDATE proposals SET engineer_id = created_by "
                "WHERE engineer_id IS NULL AND created_by IS NOT NULL"
            )
        )
        connection.execute(
            text("UPDATE proposals SET status = 'Draft' WHERE status IS NULL OR status = ''")
        )
        connection.execute(
            text("UPDATE proposals SET status = 'Sent to Client' WHERE status = 'Delivered'")
        )
        connection.execute(
            text("UPDATE proposals SET project_size = 'Unknown' WHERE project_size IS NULL OR project_size = ''")
        )
        connection.execute(
            text("UPDATE proposals SET complexity = 'Medium' WHERE complexity IS NULL OR complexity = ''")
        )


def init_db(*, seed_admin: bool = True) -> None:
    """
    Create all database tables that do not yet exist.

    Called once during FastAPI startup. Safe to call repeatedly — existing
    tables are left unchanged (this is not a migration tool).

    When ``seed_admin`` is True (default), also ensures the initial administrator
    account exists after tables are ready.
    """
    logger.info("Initializing database tables...")
    _migrate_proposals_table()
    Base.metadata.create_all(bind=engine)
    if seed_admin:
        from db.seed import seed_default_admin

        seed_default_admin()
    logger.info("Database tables ready.")
