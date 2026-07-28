"""
Text extraction service.

Detects file type, extracts raw text from PDF/DOCX/TXT files,
normalizes the output, and returns structured statistics.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from core.exceptions import TextExtractionError, UnsupportedFileTypeError

logger = logging.getLogger(__name__)

# Supported extensions mapped to normalized type keys.
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".txt": "txt",
}


@dataclass(frozen=True)
class ExtractionResult:
    """Structured output returned after text extraction and cleaning."""

    text: str
    char_count: int
    word_count: int

    def to_dict(self) -> dict[str, int | str]:
        """Serialize the result to a plain dictionary."""
        return {
            "text": self.text,
            "char_count": self.char_count,
            "word_count": self.word_count,
        }


def detect_file_type(file_path: Path) -> str:
    """
    Detect the document type from the file extension.

    Returns a normalized type key: "pdf", "docx", or "txt".
    """
    extension = file_path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Unsupported file type for extraction: {extension or 'unknown'}"
        )

    return SUPPORTED_EXTENSIONS[extension]


def clean_text(raw_text: str) -> str:
    """
    Normalize extracted text for downstream AI processing.

    - Normalizes line endings to Unix style (\\n)
    - Strips leading/trailing whitespace on each line
    - Collapses repeated internal spaces within a line
    - Removes empty lines entirely
    """
    if not raw_text:
        return ""

    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned_lines: list[str] = []

    for line in normalized.split("\n"):
        stripped_line = re.sub(r"[ \t]+", " ", line.strip())
        if stripped_line:
            cleaned_lines.append(stripped_line)

    return "\n".join(cleaned_lines).strip()


def count_words(text: str) -> int:
    """Count words in the cleaned text using whitespace-based tokenization."""
    if not text:
        return 0
    return len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))


def build_extraction_result(cleaned_text: str) -> ExtractionResult:
    """Build the final structured extraction result with statistics."""
    return ExtractionResult(
        text=cleaned_text,
        char_count=len(cleaned_text),
        word_count=count_words(cleaned_text),
    )


def _extract_pdf_text(file_path: Path) -> str:
    """Extract text from a PDF file using pypdf."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise TextExtractionError("PDF extraction library (pypdf) is not installed.") from exc

    try:
        reader = PdfReader(str(file_path))
        page_texts = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:
        logger.exception("Failed to extract PDF text from %s", file_path)
        raise TextExtractionError("Failed to extract text from the PDF file.") from exc

    return "\n".join(page_texts)


def _extract_docx_text(file_path: Path) -> str:
    """Extract text from a DOCX file using python-docx."""
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:
        raise TextExtractionError(
            "DOCX extraction library (python-docx) is not installed."
        ) from exc

    try:
        document = DocxDocument(str(file_path))
        paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text]
    except Exception as exc:
        logger.exception("Failed to extract DOCX text from %s", file_path)
        raise TextExtractionError("Failed to extract text from the DOCX file.") from exc

    return "\n".join(paragraphs)


def _extract_txt_text(file_path: Path) -> str:
    """Read plain text from a TXT file with sensible encoding fallbacks."""
    encodings = ("utf-8", "utf-8-sig", "latin-1")

    for encoding in encodings:
        try:
            return file_path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
        except OSError as exc:
            logger.exception("Failed to read TXT file from %s", file_path)
            raise TextExtractionError("Failed to read the TXT file.") from exc

    raise TextExtractionError(
        "Failed to decode the TXT file. Supported encodings: UTF-8, Latin-1."
    )


def extract_raw_text(file_path: Path, file_type: str) -> str:
    """
    Dispatch raw text extraction to the appropriate format handler.

    Args:
        file_path: Absolute path to the file on disk.
        file_type: Normalized type key returned by detect_file_type().
    """
    extractors = {
        "pdf": _extract_pdf_text,
        "docx": _extract_docx_text,
        "txt": _extract_txt_text,
    }

    extractor = extractors.get(file_type)
    if extractor is None:
        raise UnsupportedFileTypeError(
            f"No text extractor is registered for file type: {file_type}"
        )

    return extractor(file_path)


def extract_text_from_file(file_path: Path | str) -> ExtractionResult:
    """
    Extract, clean, and measure text from a supported document file.

    This is the main public entry point for the text extraction layer.
    """
    path = Path(file_path).resolve()

    if not path.is_file():
        raise TextExtractionError(f"File not found for text extraction: {path}")

    file_type = detect_file_type(path)
    raw_text = extract_raw_text(path, file_type)
    cleaned_text = clean_text(raw_text)

    if not cleaned_text:
        raise TextExtractionError(
            "No readable text could be extracted from the uploaded document."
        )

    result = build_extraction_result(cleaned_text)

    logger.info(
        "Extracted text from %s (%s): chars=%d words=%d",
        path.name,
        file_type,
        result.char_count,
        result.word_count,
    )

    return result
