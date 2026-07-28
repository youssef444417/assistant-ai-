"""
Document upload service.

Handles validation, sanitization, persistence of uploaded files,
and orchestrates text extraction + database storage as separate steps.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

import aiofiles
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from core.exceptions import (
    EmptyFileError,
    FileSaveError,
    FileTooLargeError,
    InvalidFilenameError,
    TextExtractionError,
    UnsupportedFileTypeError,
)
from models.document import Document
from services.text_extraction_service import ExtractionResult, extract_text_from_file

logger = logging.getLogger(__name__)

# Allowed extensions mapped to their normalized lowercase form.
ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
}

# Chunk size used when streaming uploads to disk (1 MB).
_READ_CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class SavedUpload:
    """Internal result object produced after a successful file upload."""

    filename: str
    original_filename: str
    file_type: str
    file_size: int
    path: str
    absolute_path: Path


@dataclass(frozen=True)
class ProcessedDocument:
    """Combined result after upload, extraction, and database persistence."""

    saved_upload: SavedUpload
    extraction: ExtractionResult
    document: Document


def get_upload_directory(settings: Settings | None = None) -> Path:
    """
    Resolve and create the upload directory if it does not exist.

    Returns an absolute Path so file writes are not affected by the
    process working directory changing at runtime.
    """
    settings = settings or get_settings()
    upload_dir = Path(settings.UPLOAD_DIR).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def sanitize_filename(filename: str | None) -> str:
    """
    Normalize an uploaded filename to a safe basename.

    - Strips directory components (prevents path traversal).
    - Removes characters outside alphanumerics, dots, dashes, and underscores.
    - Collapses whitespace to underscores.
    """
    if not filename or not filename.strip():
        raise InvalidFilenameError()

    # Keep only the final path segment — blocks paths like "../../etc/passwd".
    basename = Path(filename).name.strip()
    if not basename or basename in {".", ".."}:
        raise InvalidFilenameError()

    sanitized = re.sub(r"[^\w.\- ]", "", basename, flags=re.UNICODE)
    sanitized = re.sub(r"\s+", "_", sanitized).strip("._")

    if not sanitized:
        raise InvalidFilenameError()

    return sanitized


def validate_extension(filename: str) -> str:
    """
    Validate the file extension against the allowed list.

    Returns the normalized extension key (e.g. "pdf", "docx", "txt").
    """
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError()

    return ALLOWED_EXTENSIONS[extension]


def generate_unique_filename(original_filename: str) -> str:
    """
    Build a collision-free stored filename using UUID + original extension.

    Example: "report.pdf" -> "3fa85f64-5717-4562-b3fc-2c963f66afa6.pdf"
    """
    extension = Path(original_filename).suffix.lower()
    return f"{uuid.uuid4()}{extension}"


def build_relative_path(stored_filename: str, settings: Settings | None = None) -> str:
    """Return a stable forward-slash path relative to the backend root."""
    settings = settings or get_settings()
    return f"{settings.UPLOAD_DIR.rstrip('/')}/{stored_filename}"


async def _read_and_save_file(
    upload_file: UploadFile,
    destination: Path,
    *,
    max_size_bytes: int,
) -> int:
    """
    Stream the upload to disk while enforcing the maximum size limit.

    Reading in chunks avoids loading large files entirely into memory.
    Returns the total number of bytes written.
    """
    total_bytes = 0

    try:
        async with aiofiles.open(destination, mode="wb") as output_file:
            while True:
                chunk = await upload_file.read(_READ_CHUNK_SIZE)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > max_size_bytes:
                    max_size_mb = max_size_bytes // (1024 * 1024)
                    raise FileTooLargeError(max_size_mb=max_size_mb)

                await output_file.write(chunk)
    except FileTooLargeError:
        # Remove a partially written file when the size limit is exceeded.
        destination.unlink(missing_ok=True)
        raise
    except OSError as exc:
        destination.unlink(missing_ok=True)
        logger.exception("Failed to write upload to %s", destination)
        raise FileSaveError() from exc

    if total_bytes == 0:
        destination.unlink(missing_ok=True)
        raise EmptyFileError()

    return total_bytes


async def save_upload_file(
    upload_file: UploadFile,
    settings: Settings | None = None,
) -> SavedUpload:
    """
    Validate and persist an uploaded file to disk.

    This function handles upload concerns only — no text extraction
    or database writes happen here.
    """
    settings = settings or get_settings()
    upload_dir = get_upload_directory(settings)

    original_filename = sanitize_filename(upload_file.filename)
    file_type = validate_extension(original_filename)
    stored_filename = generate_unique_filename(original_filename)
    absolute_path = upload_dir / stored_filename

    file_size = await _read_and_save_file(
        upload_file,
        absolute_path,
        max_size_bytes=settings.max_upload_size_bytes,
    )

    relative_path = build_relative_path(stored_filename, settings)

    logger.info(
        "Saved upload: original=%s stored=%s size=%d type=%s",
        original_filename,
        stored_filename,
        file_size,
        file_type,
    )

    return SavedUpload(
        filename=stored_filename,
        original_filename=original_filename,
        file_type=file_type,
        file_size=file_size,
        path=relative_path,
        absolute_path=absolute_path,
    )


def persist_document_record(
    db: Session,
    saved_upload: SavedUpload,
    extraction: ExtractionResult,
) -> Document:
    """
    Persist document metadata and extracted text in the database.

    Kept separate from upload/extraction so each step can be tested
    and reused independently.
    """
    document = Document(
        original_filename=saved_upload.original_filename,
        file_path=saved_upload.path,
        extracted_text=extraction.text,
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    logger.info(
        "Persisted document record id=%s file=%s chars=%d words=%d",
        document.id,
        saved_upload.filename,
        extraction.char_count,
        extraction.word_count,
    )

    return document


def _cleanup_saved_upload(saved_upload: SavedUpload) -> None:
    """Remove a saved file from disk when a later pipeline step fails."""
    saved_upload.absolute_path.unlink(missing_ok=True)


async def process_document_upload(
    upload_file: UploadFile,
    db: Session,
    settings: Settings | None = None,
) -> ProcessedDocument:
    """
    Run the full upload pipeline: save file, extract text, store in DB.

    Upload, extraction, and persistence remain separate functions;
    this orchestrator connects them in order and cleans up on failure.
    """
    saved_upload = await save_upload_file(upload_file, settings=settings)

    try:
        extraction = extract_text_from_file(saved_upload.absolute_path)
        document = persist_document_record(db, saved_upload, extraction)
    except (TextExtractionError, UnsupportedFileTypeError):
        _cleanup_saved_upload(saved_upload)
        db.rollback()
        raise
    except Exception:
        _cleanup_saved_upload(saved_upload)
        db.rollback()
        logger.exception("Unexpected failure while processing uploaded document")
        raise

    return ProcessedDocument(
        saved_upload=saved_upload,
        extraction=extraction,
        document=document,
    )


def to_upload_response(processed_document: ProcessedDocument) -> dict[str, str | int]:
    """
    Convert a ProcessedDocument to the public API response dictionary.
    """
    saved_upload = processed_document.saved_upload
    extraction = processed_document.extraction
    document = processed_document.document

    return {
        "document_id": document.id,
        "filename": saved_upload.filename,
        "original_filename": saved_upload.original_filename,
        "file_type": saved_upload.file_type,
        "file_size": str(saved_upload.file_size),
        "path": saved_upload.path,
        "char_count": extraction.char_count,
        "word_count": extraction.word_count,
    }
