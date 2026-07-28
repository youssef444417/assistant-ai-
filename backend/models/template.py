"""
Template ORM model.

Stores metadata for company proposal templates uploaded as DOCX files.
The actual file lives on disk; only the path is persisted in the database.
"""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin


class Template(Base, TimestampMixin):
    """Company proposal template reference."""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    name: Mapped[str] = mapped_column(String(255), nullable=False)

    # Absolute or project-relative path to the stored template file.
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
