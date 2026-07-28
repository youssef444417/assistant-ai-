"""
Knowledge base service for Prologic Tunisia company context.

Loads and merges markdown files from backend/knowledge/ into a single
text block used to ground AI proposal generation in company-specific
methodology, services, and offer structure.

This module is intentionally independent from the AI service layer.
Integration with proposal generation will be added in a later step.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

# Absolute path to the knowledge directory (backend/knowledge/).
KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"

# Files are merged in this order to keep output consistent and readable.
KNOWLEDGE_FILES: tuple[str, ...] = (
    "company_profile.md",
    "services.md",
    "methodologies.md",
    "offer_structure.md",
    "pma.md",
)

SECTION_SEPARATOR = "\n\n---\n\n"


def _read_knowledge_file(file_path: Path) -> str | None:
    """
    Read a single markdown knowledge file.

    Returns the file content, or None if the file is missing or unreadable.
    """
    if not file_path.is_file():
        logger.warning("Knowledge file not found: %s", file_path)
        return None

    try:
        content = file_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        logger.error("Failed to read knowledge file %s: %s", file_path, exc)
        return None

    if not content:
        logger.warning("Knowledge file is empty: %s", file_path)
        return None

    return content


def _load_knowledge_sections() -> list[str]:
    """
    Load all configured knowledge files and return non-empty sections.

    Missing or unreadable files are skipped without raising an exception.
    """
    sections: list[str] = []

    for filename in KNOWLEDGE_FILES:
        file_path = KNOWLEDGE_DIR / filename
        content = _read_knowledge_file(file_path)

        if content is None:
            continue

        sections.append(content)
        logger.debug("Loaded knowledge section from %s", filename)

    if not sections:
        logger.warning(
            "No knowledge content loaded from %s. "
            "Ensure markdown files exist in the knowledge directory.",
            KNOWLEDGE_DIR,
        )

    return sections


def _build_knowledge_text(sections: list[str]) -> str:
    """Merge individual markdown sections into one continuous knowledge string."""
    if not sections:
        return ""

    return SECTION_SEPARATOR.join(sections)


@lru_cache(maxsize=1)
def get_company_knowledge() -> str:
    """
    Return the complete Prologic company knowledge as a single string.

    Content is loaded from backend/knowledge/*.md on first call and cached
    for the lifetime of the process. Restart the application to reload
    changes made to knowledge files on disk.

    Returns:
        Merged markdown text from all available knowledge files.
        Returns an empty string if no files could be loaded.
    """
    sections = _load_knowledge_sections()
    knowledge_text = _build_knowledge_text(sections)

    logger.info(
        "Company knowledge loaded (%d sections, %d characters)",
        len(sections),
        len(knowledge_text),
    )

    return knowledge_text


def clear_knowledge_cache() -> None:
    """
    Clear the in-memory knowledge cache.

    Useful for tests or future admin reload endpoints.
    """
    get_company_knowledge.cache_clear()
    logger.info("Knowledge cache cleared")
