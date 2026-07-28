"""
Document upload API routes.

Exposes HTTP endpoints for uploading client requirement files.
Business rules live in services/document_service.py — this module
only handles HTTP concerns and response serialization.
"""

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from db.session import get_db
from schemas.document import FileUploadResponse
from services.document_service import process_document_upload, to_upload_response

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=FileUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document",
    description=(
        "Upload a client requirement file (PDF, DOCX, or TXT), extract its text, "
        "and store the result in the database. Maximum file size: 20 MB."
    ),
)
async def upload_document(
    file: UploadFile = File(..., description="Document file to upload (PDF, DOCX, or TXT)"),
    db: Session = Depends(get_db),
) -> FileUploadResponse:
    """
    Accept a multipart file upload, store it on disk, extract text,
    persist a Document record, and return upload + extraction metadata.
    """
    processed_document = await process_document_upload(file, db)
    return FileUploadResponse(**to_upload_response(processed_document))
