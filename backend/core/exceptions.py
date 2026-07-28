"""
Application-specific exceptions and FastAPI exception handlers.

Centralizing errors here keeps route handlers thin and ensures clients
always receive a consistent JSON error shape.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    """
    Base application error with an HTTP status code and machine-readable code.

    Raise subclasses from services; handlers convert them to JSON responses.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        code: str = "APP_ERROR",
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


class EmptyFileError(AppError):
    """Raised when the uploaded file contains no data."""

    def __init__(self, message: str = "The uploaded file is empty.") -> None:
        super().__init__(message, status_code=400, code="EMPTY_FILE")


class InvalidFilenameError(AppError):
    """Raised when the original filename is missing or unsafe."""

    def __init__(self, message: str = "The uploaded filename is invalid.") -> None:
        super().__init__(message, status_code=400, code="INVALID_FILENAME")


class UnsupportedFileTypeError(AppError):
    """Raised when the file extension is not in the allowed list."""

    def __init__(
        self,
        message: str = "Unsupported file type. Allowed types: PDF, DOCX, TXT.",
    ) -> None:
        super().__init__(message, status_code=415, code="UNSUPPORTED_FILE_TYPE")


class FileTooLargeError(AppError):
    """Raised when an upload exceeds the configured size limit."""

    def __init__(self, max_size_mb: int) -> None:
        super().__init__(
            f"File exceeds the maximum allowed size of {max_size_mb} MB.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )


class FileSaveError(AppError):
    """Raised when persisting the file to disk fails unexpectedly."""

    def __init__(self, message: str = "Failed to save the uploaded file.") -> None:
        super().__init__(message, status_code=500, code="FILE_SAVE_ERROR")


class TextExtractionError(AppError):
    """Raised when text cannot be extracted from an uploaded document."""

    def __init__(
        self,
        message: str = "Failed to extract text from the uploaded document.",
    ) -> None:
        super().__init__(message, status_code=422, code="TEXT_EXTRACTION_FAILED")


class AIGenerationError(AppError):
    """Raised when the AI service fails to generate a technical offer."""

    def __init__(
        self,
        message: str = "Failed to generate the technical offer.",
    ) -> None:
        super().__init__(message, status_code=502, code="AI_GENERATION_FAILED")


class AIConfigurationError(AppError):
    """Raised when required AI configuration (e.g. API key) is missing."""

    def __init__(
        self,
        message: str = "AI service is not configured. Set OPENROUTER_API_KEY in .env.",
    ) -> None:
        super().__init__(message, status_code=500, code="AI_CONFIGURATION_ERROR")


class PDFExportError(AppError):
    """Raised when PDF export fails or reportlab is unavailable."""

    def __init__(
        self,
        message: str = "Failed to export the proposal to PDF.",
    ) -> None:
        super().__init__(message, status_code=500, code="PDF_EXPORT_FAILED")


class DocxExportError(AppError):
    """Raised when DOCX export or template filling fails."""

    def __init__(
        self,
        message: str = "Failed to export the proposal to DOCX.",
    ) -> None:
        super().__init__(message, status_code=500, code="DOCX_EXPORT_FAILED")


class ProposalNotFoundError(AppError):
    """Raised when a stored proposal record cannot be found."""

    def __init__(
        self,
        message: str = "Proposal not found.",
    ) -> None:
        super().__init__(message, status_code=404, code="PROPOSAL_NOT_FOUND")


class ProposalPersistenceError(AppError):
    """Raised when persisting a proposal to the database fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=500, code="PROPOSAL_PERSISTENCE_FAILED")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global handlers that convert AppError instances to JSON responses."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                },
            },
        )
