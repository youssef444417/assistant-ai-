"""
Database session factory and FastAPI dependency.

Provides `SessionLocal` for service-layer code and `get_db` for route injection.
"""

from collections.abc import Generator

from sqlalchemy.orm import Session, sessionmaker

from db.database import engine

# Factory that produces new database sessions bound to the shared engine.
# `autocommit=False` and `autoflush=False` follow SQLAlchemy 2.0 best practices.
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that yields a database session and closes it after the request.

    Usage in routes (later):
        @router.get("/items")
        def list_items(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
