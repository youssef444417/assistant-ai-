"""
Pydantic schemas for document upload API contracts.

Separates the HTTP response shape from the internal service dataclass
so the API layer can evolve independently of storage logic.
"""

from pydantic import BaseModel, Field


class FileUploadResponse(BaseModel):
    """Response returned after a successful file upload and text extraction."""

    document_id: int = Field(
        ...,
        description="Database identifier for the stored document record.",
        examples=[1],
    )
    filename: str = Field(
        ...,
        description="Unique stored filename on disk (UUID + extension).",
        examples=["3fa85f64-5717-4562-b3fc-2c963f66afa6.pdf"],
    )
    original_filename: str = Field(
        ...,
        description="Sanitized version of the client-provided filename.",
        examples=["client_requirements.pdf"],
    )
    file_type: str = Field(
        ...,
        description="Normalized file extension without the leading dot.",
        examples=["pdf"],
    )
    file_size: str = Field(
        ...,
        description="File size in bytes, returned as a string for API consistency.",
        examples=["1048576"],
    )
    path: str = Field(
        ...,
        description="Relative path to the saved file from the backend root.",
        examples=["storage/uploads/3fa85f64-5717-4562-b3fc-2c963f66afa6.pdf"],
    )
    char_count: int = Field(
        ...,
        description="Number of characters in the extracted text.",
        examples=[1250],
    )
    word_count: int = Field(
        ...,
        description="Number of words in the extracted text.",
        examples=[210],
    )
