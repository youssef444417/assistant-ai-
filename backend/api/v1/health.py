"""
Version 1 health-check routes.

Operational endpoints live here so load balancers and monitoring tools
can verify the API is up without touching business routes.
"""

from fastapi import APIRouter

from schemas.common import HealthResponse, TestAIResponse
from services.ai_service import get_openrouter_client

# Tag groups related routes in the auto-generated OpenAPI docs (/docs).
router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Returns a simple status payload to confirm the API is reachable.",
)
def health_check() -> HealthResponse:
    """Confirm the service is running and able to handle requests."""
    return HealthResponse(status="healthy")


@router.get(
    "/test-ai",
    response_model=TestAIResponse,
    summary="AI smoke test",
    description="Sends a short prompt to OpenRouter and returns the generated response.",
)
async def test_ai() -> TestAIResponse:
    """Validate that the AI integration is configured and responding."""
    client = get_openrouter_client()
    response_text = await client.generate("Explain Artificial Intelligence in one paragraph.")
    return TestAIResponse(success=True, response=response_text)
