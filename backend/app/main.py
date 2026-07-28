"""
FastAPI application entry point.

Run locally from the backend/ directory:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

import logging
import sys
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from api.deps import get_current_user
from api.router import router as api_router
from app.config import get_settings
from core.exceptions import register_exception_handlers
from core.logging import setup_logging
from db.database import init_db
from schemas.common import ProposalGenerationResponse, RootResponse, TestAIResponse
from services.ai_service import generate_structured_proposal, get_openrouter_client
from services.activity_service import (
    ActivityAction,
    ActivityEntityType,
    extract_client_ip,
    log_activity_for_user,
)
from services.document_service import get_upload_directory
from services.pdf_export_service import PDF_STORAGE_DIR, is_reportlab_available
from services.proposal_service import export_proposal_to_docx
from services.template_engine import DOCX_STORAGE_DIR
from app.storage.proposals_store import save_proposal
from services.presales_validation_service import build_presales_validation_snapshot
from core.exceptions import AIGenerationError, ProposalPersistenceError
from models.user import User

logger = logging.getLogger(__name__)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = BACKEND_ROOT / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """
    Application lifespan hook — runs once on startup and once on shutdown.

    Use this later for database connections, cache warm-up, etc.
    """
    settings = get_settings()
    setup_logging(debug=settings.DEBUG)
    logger.info("Starting %s (debug=%s)", settings.APP_NAME, settings.DEBUG)

    # Create SQLite file (if needed) and all ORM tables before serving requests.
    init_db()

    # Ensure the upload directory exists before the first request arrives.
    upload_dir = get_upload_directory(settings)
    logger.info("Upload directory ready: %s", upload_dir)

    PDF_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    DOCX_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("PDF storage directory ready: %s", PDF_STORAGE_DIR.resolve())
    logger.info("DOCX storage directory ready: %s", DOCX_STORAGE_DIR.resolve())
    logger.info("Python executable: %s", sys.executable)
    if is_reportlab_available():
        from services.pdf_export_service import REPORTLAB_VERSION

        logger.info("ReportLab ready (version=%s)", REPORTLAB_VERSION or "unknown")
    else:
        logger.warning(
            "ReportLab is not available in %s. "
            "Install with: python -m pip install reportlab",
            sys.executable,
        )

    yield
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    """
    Application factory — builds and configures the FastAPI instance.

    Separating creation from module-level `app` makes the app easier to test
    and allows multiple configurations in the same process if needed.
    """
    settings = get_settings()

    application = FastAPI(
        title=settings.APP_NAME,
        debug=settings.DEBUG,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # CORS must be added before routes so preflight OPTIONS requests are handled.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Convert AppError subclasses into consistent JSON error responses.
    register_exception_handlers(application)

    # Mount all v1 routes (health, documents/upload, …) under /api/v1.
    application.include_router(api_router, prefix="/api/v1")

    # Alias for dashboard analytics at /api/dashboard (same handler as /api/v1/dashboard).
    from api.v1.dashboard import get_dashboard_route
    from schemas.dashboard import DashboardResponse

    application.add_api_route(
        "/api/dashboard",
        get_dashboard_route,
        methods=["GET"],
        response_model=DashboardResponse,
        tags=["Dashboard"],
        summary="Get enterprise dashboard analytics",
    )

    # Serve generated proposal PDFs for frontend download links.
    application.mount(
        "/storage/pdfs",
        StaticFiles(directory=str(PDF_STORAGE_DIR)),
        name="proposal-pdfs",
    )

    application.mount(
        "/storage/proposals",
        StaticFiles(directory=str(DOCX_STORAGE_DIR)),
        name="proposal-docx",
    )

    # Serve bundled static assets such as the official Prologic logo.
    application.mount(
        "/static",
        StaticFiles(directory=str(STATIC_DIR)),
        name="static-assets",
    )

    @application.get(
        "/",
        response_model=RootResponse,
        tags=["Root"],
        summary="API root",
        description="Public entry point that confirms the API is running.",
    )
    def root() -> RootResponse:
        """Return a welcome payload for quick sanity checks and demos."""
        return RootResponse(
            message="AI Technical Offer Generator API",
            status="running",
        )

    @application.get(
        "/test-ai",
        response_model=TestAIResponse,
        tags=["Health"],
        summary="AI smoke test",
        description="Sends a short prompt to OpenRouter and returns the generated response.",
    )
    async def test_ai() -> TestAIResponse:
        """Validate that the AI integration is configured and responding."""
        client = get_openrouter_client()
        response_text = await client.generate("Explain Artificial Intelligence in one paragraph.")
        return TestAIResponse(success=True, response=response_text)

    @application.post(
        "/generate-proposal",
        response_model=ProposalGenerationResponse,
        tags=["Proposals"],
        summary="Generate a technical proposal",
        description="Turns a project description into a professional technical proposal using AI.",
    )
    async def generate_proposal(
        payload: dict[str, str],
        request: Request,
        current_user: User = Depends(get_current_user),
    ) -> ProposalGenerationResponse:
        """Generate an enterprise Prologic proposal from a project description using RAG + AI."""
        document_text = (payload.get("document_text") or "").strip()
        logger.info(
            "Proposal generation request received (user_id=%s, email=%s, input_chars=%d)",
            current_user.id,
            current_user.email,
            len(document_text),
        )

        if not document_text:
            logger.warning("Proposal generation rejected: missing document_text")
            return ProposalGenerationResponse(success=False, proposal={}, error="Missing document_text")

        proposal_data: dict | None = None

        try:
            logger.info("Step 1/3: Generating structured proposal via AI")
            proposal_data = await generate_structured_proposal(document_text)
            logger.info(
                "Step 1/3 complete: AI proposal generated (title=%r, keys=%d)",
                proposal_data.get("title"),
                len(proposal_data),
            )
        except AIGenerationError:
            raise
        except ValidationError as exc:
            logger.error("AI output failed schema validation: %s", exc)
            details = "; ".join(
                f"{'.'.join(str(part) for part in err.get('loc', ('?',)))}: {err.get('msg', 'invalid')}"
                for err in exc.errors()
            )
            return ProposalGenerationResponse(
                success=False,
                proposal={},
                error=f"AI response schema validation failed: {details}",
            )
        except Exception as exc:
            logger.exception("Unexpected AI generation error")
            return ProposalGenerationResponse(
                success=False,
                proposal={},
                error="Invalid AI JSON output",
            )

        try:
            logger.info("Step 2/3: Building presales validation snapshot")
            presales_validation = build_presales_validation_snapshot(proposal_data)
            logger.info(
                "Step 2/3 complete: presales snapshot ready (score=%s, readiness=%s)",
                presales_validation.get("weightedScoring", {}).get("totalScore"),
                presales_validation.get("projectReadiness", {}).get("status"),
            )

            logger.info(
                "Step 3/3: Saving proposal to database (engineer_id=%s)",
                current_user.id,
            )
            stored = save_proposal(
                proposal_data,
                input_requirements=document_text,
                presales_validation=presales_validation,
                created_by=current_user.id,
            )
            export_proposal_to_docx(proposal_data, proposal_id=stored["id"])
            logger.info(
                "Step 3/3 complete: proposal persisted (id=%s, engineer_id=%s)",
                stored["id"],
                current_user.id,
            )
        except ProposalPersistenceError as exc:
            logger.error("Database save failed: %s", exc.message)
            return ProposalGenerationResponse(
                success=False,
                proposal=proposal_data or {},
                error=exc.message,
            )
        except Exception as exc:
            logger.exception(
                "Unexpected database save error (engineer_id=%s)",
                current_user.id,
            )
            return ProposalGenerationResponse(
                success=False,
                proposal=proposal_data or {},
                error=f"Failed to save proposal to database: {exc}",
            )

        logger.info(
            "Proposal generation succeeded (id=%s, user_id=%s) — sending response to frontend",
            stored["id"],
            current_user.id,
        )

        client_name = proposal_data.get("client") or "Client"
        log_activity_for_user(
            current_user,
            action=ActivityAction.GENERATE_PROPOSAL,
            entity_type=ActivityEntityType.PROPOSAL,
            entity_id=stored["id"],
            description=f"{current_user.full_name} generated proposal for {client_name}",
            ip_address=extract_client_ip(request),
            metadata={
                "proposalId": stored["id"],
                "client": client_name,
                "title": proposal_data.get("title"),
            },
        )

        return ProposalGenerationResponse(
            success=True,
            proposal=proposal_data,
            id=stored["id"],
        )

    return application


# Uvicorn imports this object: uvicorn app.main:app
app = create_app()
