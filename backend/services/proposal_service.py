"""
Proposal generation service.

Orchestrates RAG-grounded AI structured proposal generation, PDF export,
and SQLite-backed proposal persistence.
"""

from __future__ import annotations

import logging
from typing import Any

from core.exceptions import DocxExportError, PDFExportError
from services.ai_service import generate_structured_proposal
from services.pdf_export_service import generate_pdf
from services.template_engine import generate_proposal_docx
from app.storage.proposals_store import save_proposal
from services.presales_validation_service import build_presales_validation_snapshot
from services.proposal_storage_service import save_proposal_with_pdf

logger = logging.getLogger(__name__)


async def generate_structured_proposal_data(
    document_text: str,
    *,
    client=None,
) -> dict[str, Any]:
    """Generate structured proposal JSON from document text."""
    return await generate_structured_proposal(document_text, client=client)


def export_proposal_to_docx(
    proposal_data: dict[str, Any],
    *,
    proposal_id: str,
    filename: str | None = None,
) -> dict[str, str]:
    """Render structured proposal JSON into a filled Word document on disk."""
    try:
        return generate_proposal_docx(
            proposal_data,
            proposal_id=proposal_id,
            filename=filename or f"proposal_{proposal_id}.docx",
        )
    except DocxExportError:
        raise
    except Exception as exc:
        logger.exception("DOCX generation failed")
        raise DocxExportError(f"DOCX generation failed: {exc}") from exc


def export_proposal_to_pdf(
    proposal_data: dict[str, Any],
    *,
    filename: str | None = None,
) -> dict[str, str]:
    """Render structured proposal JSON to a PDF file on disk."""
    try:
        return generate_pdf(proposal_data, filename=filename)
    except PDFExportError:
        raise
    except Exception as exc:
        logger.exception("PDF generation failed")
        raise PDFExportError(f"PDF generation failed: {exc}") from exc


def persist_proposal_export(
    proposal_data: dict[str, Any],
    pdf_result: dict[str, str],
    *,
    proposal_id: str | None = None,
    user=None,
) -> dict[str, str]:
    """Save proposal JSON and link the generated PDF path in the database."""
    record = save_proposal_with_pdf(
        proposal_data,
        pdf_result,
        proposal_id=proposal_id,
        user=user,
    )
    return {
        "proposal_id": record["id"],
        "download_url": pdf_result["download_url"],
        "file_path": pdf_result["file_path"],
        "filename": pdf_result["filename"],
    }


async def generate_and_save_proposal(
    document_text: str,
    *,
    client=None,
    user=None,
) -> dict[str, Any]:
    """
    Full SaaS pipeline: AI JSON -> database record -> PDF -> link PDF to record.

    Returns proposal_id, proposal JSON, and download_url.
    """
    proposal_data = await generate_structured_proposal_data(document_text, client=client)
    record = save_proposal(
        proposal_data,
        input_requirements=document_text,
        presales_validation=build_presales_validation_snapshot(proposal_data),
        created_by=user.id if user else None,
    )

    pdf_result = export_proposal_to_pdf(
        proposal_data,
        filename=f"proposal_{record['id']}.pdf",
    )
    export_proposal_to_docx(proposal_data, proposal_id=record["id"])
    persist_proposal_export(proposal_data, pdf_result, proposal_id=record["id"], user=user)

    logger.info("Proposal %s generated and saved with PDF", record["id"])
    return {
        "proposal_id": record["id"],
        "proposal": proposal_data,
        "download_url": pdf_result["download_url"],
    }


async def generate_proposal_pdf_from_document_text(
    document_text: str,
    *,
    client=None,
    user=None,
) -> dict[str, str]:
    """
    One-click pipeline: document text -> RAG-grounded AI JSON -> PDF file on disk.

    The proposal is also persisted in the database history store.
    """
    proposal_data = await generate_structured_proposal_data(document_text, client=client)
    record = save_proposal(
        proposal_data,
        input_requirements=document_text,
        presales_validation=build_presales_validation_snapshot(proposal_data),
        created_by=user.id if user else None,
    )

    pdf_result = export_proposal_to_pdf(
        proposal_data,
        filename=f"proposal_{record['id']}.pdf",
    )
    export_proposal_to_docx(proposal_data, proposal_id=record["id"])
    saved = persist_proposal_export(proposal_data, pdf_result, proposal_id=record["id"], user=user)
    pdf_result["proposal_id"] = saved["proposal_id"]

    logger.info("Proposal PDF created at %s", pdf_result["file_path"])
    return pdf_result
