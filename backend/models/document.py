"""
Document ORM model.

Represents an uploaded source file (PDF, DOCX, TXT) and its extracted text.
Used for client requirements and other attachments processed by the app.
"""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin


class Document(Base, TimestampMixin):
    """Uploaded file with parsed text content."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)

    # Path where the uploaded file is stored on disk.
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)

    # Plain text extracted by the document parser (pypdf / python-docx).
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
