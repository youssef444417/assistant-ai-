"""Proposal-related API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from api.deps import get_current_user
from core.exceptions import (
    AIGenerationError,
    AIConfigurationError,
    AppError,
    PDFExportError,
    ProposalNotFoundError,
)
from models.user import User
from schemas.proposal import (
    DeleteProposalResponse,
    ExportPdfRequest,
    ExportPdfResponse,
    GeneratePdfRequest,
    GenerateProposalRequest,
    GenerateProposalResponse,
    PatchProposalStatusRequest,
    PatchProposalStatusResponse,
    ProposalDetailResponse,
    ProposalListItem,
    ProposalListResponse,
    UpdateProposalRequest,
    UpdateProposalResponse,
)
from services.activity_service import (
    ActivityAction,
    ActivityEntityType,
    extract_client_ip,
    log_activity_for_user,
)
from services.pdf_export_service import generate_pdf
from services.proposal_service import (
    generate_and_save_proposal,
    generate_proposal_pdf_from_document_text,
    persist_proposal_export,
    export_proposal_to_docx,
)
from services.proposal_storage_service import (
    delete_proposal,
    get_proposal,
    list_proposals,
    proposal_to_detail,
    proposal_to_list_item,
    resolve_pdf_path,
    update_proposal,
    update_proposal_status,
)
from services.user_service import AuthorizationError

router = APIRouter(tags=["Proposals"])


def _http_error(exc: AppError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get(
    "/proposals",
    response_model=ProposalListResponse,
    summary="List stored proposals",
)
def list_proposals_route(
    scope: str = "mine",
    q: str | None = None,
    status: str | None = None,
    project_size: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    current_user: User = Depends(get_current_user),
) -> ProposalListResponse:
    """Return proposals visible to the authenticated user."""
    records = list_proposals(
        user=current_user,
        scope=scope,
        query=q,
        status=status,
        project_size=project_size,
        date_from=date_from,
        date_to=date_to,
    )
    items = [ProposalListItem(**proposal_to_list_item(record)) for record in records]
    return ProposalListResponse(success=True, data=items, proposals=items)


@router.get(
    "/proposals/{proposal_id}",
    response_model=ProposalDetailResponse,
    summary="Get a stored proposal",
)
def get_proposal_route(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
) -> ProposalDetailResponse:
    """Return a single stored proposal with its JSON payload."""
    try:
        record = get_proposal(proposal_id, user=current_user)
    except (ProposalNotFoundError, AuthorizationError) as exc:
        raise _http_error(exc) from exc

    return ProposalDetailResponse(success=True, **proposal_to_detail(record))


@router.put(
    "/proposals/{proposal_id}",
    response_model=UpdateProposalResponse,
    summary="Update a stored proposal",
)
def update_proposal_route(
    proposal_id: str,
    payload: UpdateProposalRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> UpdateProposalResponse:
    """Update proposal JSON content and/or workflow status."""
    try:
        record = update_proposal(
            proposal_id,
            user=current_user,
            proposal=payload.proposal,
            status=payload.status,
            title=payload.title,
            client=payload.client,
            ip_address=extract_client_ip(request),
        )
    except (ProposalNotFoundError, AuthorizationError, AppError) as exc:
        raise _http_error(exc) from exc

    detail = ProposalDetailResponse(success=True, **proposal_to_detail(record))
    return UpdateProposalResponse(success=True, proposal=detail)


@router.patch(
    "/proposals/{proposal_id}/status",
    response_model=PatchProposalStatusResponse,
    summary="Update proposal workflow status",
)
def patch_proposal_status_route(
    proposal_id: str,
    payload: PatchProposalStatusRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> PatchProposalStatusResponse:
    """Update the workflow status for a stored proposal."""
    try:
        record = update_proposal_status(
            proposal_id,
            user=current_user,
            status=payload.status,
            ip_address=extract_client_ip(request),
        )
    except (ProposalNotFoundError, AuthorizationError, AppError) as exc:
        raise _http_error(exc) from exc

    detail = ProposalDetailResponse(success=True, **proposal_to_detail(record))
    return PatchProposalStatusResponse(success=True, proposal=detail)


@router.delete(
    "/proposals/{proposal_id}",
    response_model=DeleteProposalResponse,
    summary="Delete a stored proposal",
)
def delete_proposal_route(
    proposal_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> DeleteProposalResponse:
    """Delete a saved proposal from the database."""
    try:
        delete_proposal(
            proposal_id,
            user=current_user,
            ip_address=extract_client_ip(request),
        )
    except (ProposalNotFoundError, AuthorizationError) as exc:
        raise _http_error(exc) from exc

    return DeleteProposalResponse(success=True, id=proposal_id)


@router.get(
    "/proposals/{proposal_id}/pdf",
    summary="Download a stored proposal PDF",
)
def download_proposal_pdf_route(
    proposal_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    """Download the PDF linked to a stored proposal."""
    try:
        record = get_proposal(proposal_id, user=current_user)
        pdf_path = resolve_pdf_path(record)
    except (ProposalNotFoundError, AuthorizationError) as exc:
        raise _http_error(exc) from exc

    client_name = record.get("client") or record.get("clientName") or "Client"
    log_activity_for_user(
        current_user,
        action=ActivityAction.DOWNLOAD_PDF,
        entity_type=ActivityEntityType.PROPOSAL,
        entity_id=proposal_id,
        description=f'{current_user.full_name} downloaded PDF for "{client_name}"',
        ip_address=extract_client_ip(request),
        metadata={
            "proposalId": proposal_id,
            "client": client_name,
            "title": record.get("title"),
        },
    )

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=pdf_path.name,
    )


@router.post(
    "/proposals/generate",
    response_model=GenerateProposalResponse,
    summary="Generate, save, and export a proposal",
)
async def generate_proposal_route(
    payload: GenerateProposalRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
) -> GenerateProposalResponse:
    """
    Generate a proposal with AI, persist it, export PDF, and link the PDF to the record.

    The structured payload includes a French ``project_scope`` (« Scoop du projet ») section
    generated during ``generate_structured_proposal`` in ``services/ai_service.py``.
    """
    try:
        result = await generate_and_save_proposal(payload.document_text, user=current_user)
    except AIConfigurationError as exc:
        raise _http_error(exc) from exc
    except AIGenerationError as exc:
        raise _http_error(exc) from exc
    except PDFExportError as exc:
        raise _http_error(exc) from exc
    except AppError as exc:
        raise _http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error while generating proposal: {exc}",
        ) from exc

    client_name = result["proposal"].get("client") or "Client"
    log_activity_for_user(
        current_user,
        action=ActivityAction.GENERATE_PROPOSAL,
        entity_type=ActivityEntityType.PROPOSAL,
        entity_id=result["proposal_id"],
        description=f'{current_user.full_name} generated proposal for {client_name}',
        ip_address=extract_client_ip(request),
        metadata={
            "proposalId": result["proposal_id"],
            "client": client_name,
            "title": result["proposal"].get("title"),
        },
    )

    return GenerateProposalResponse(
        success=True,
        proposal_id=result["proposal_id"],
        proposal=result["proposal"],
        download_url=result["download_url"],
    )


@router.post(
    "/proposals/export-pdf",
    response_model=ExportPdfResponse,
    summary="Export proposal JSON to PDF",
)
async def export_proposal_pdf_route(
    payload: ExportPdfRequest,
    current_user: User = Depends(get_current_user),
) -> ExportPdfResponse:
    """Receive proposal JSON, generate a PDF, save it locally, persist history, and return a link."""
    try:
        proposal_payload = dict(payload.proposal)
        if payload.proposal_id:
            record = get_proposal(payload.proposal_id, user=current_user)
            proposal_payload["status"] = record.get("status") or "Draft"

        pdf_result = generate_pdf(proposal_payload)
        saved = persist_proposal_export(
            proposal_payload,
            pdf_result,
            proposal_id=payload.proposal_id,
            user=current_user,
        )
        if saved.get("proposal_id"):
            export_proposal_to_docx(proposal_payload, proposal_id=saved["proposal_id"])
    except PDFExportError as exc:
        raise _http_error(exc) from exc
    except (ProposalNotFoundError, AuthorizationError) as exc:
        raise _http_error(exc) from exc
    except AppError as exc:
        raise _http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error while exporting proposal PDF: {exc}",
        ) from exc

    return ExportPdfResponse(
        success=True,
        download_url=saved["download_url"],
        proposal_id=saved["proposal_id"],
    )


@router.post(
    "/proposals/export-pdf/raw",
    response_model=ExportPdfResponse,
    summary="Export raw proposal JSON to PDF",
    include_in_schema=False,
)
async def export_proposal_pdf_raw_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
) -> ExportPdfResponse:
    """Backward-compatible export endpoint accepting either wrapped or raw proposal JSON."""
    proposal = payload.get("proposal") if isinstance(payload.get("proposal"), dict) else payload
    proposal_id = payload.get("proposal_id")
    return await export_proposal_pdf_route(
        ExportPdfRequest(proposal=proposal, proposal_id=proposal_id),
        current_user=current_user,
    )


@router.post(
    "/proposals/generate-pdf",
    response_model=ExportPdfResponse,
    summary="Generate proposal and export PDF (one-click)",
)
async def generate_proposal_pdf_route(
    payload: GeneratePdfRequest,
    current_user: User = Depends(get_current_user),
) -> ExportPdfResponse:
    """Generate a professional proposal PDF from plain document text in a single request."""
    try:
        result = await generate_proposal_pdf_from_document_text(
            payload.document_text,
            user=current_user,
        )
    except AIConfigurationError as exc:
        raise _http_error(exc) from exc
    except AIGenerationError as exc:
        raise _http_error(exc) from exc
    except PDFExportError as exc:
        raise _http_error(exc) from exc
    except AppError as exc:
        raise _http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error while generating proposal PDF: {exc}",
        ) from exc

    return ExportPdfResponse(
        success=True,
        download_url=result["download_url"],
        proposal_id=result.get("proposal_id"),
    )
