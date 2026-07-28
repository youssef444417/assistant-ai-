"""
OpenRouter API client wrapper.

Low-level HTTP interaction with OpenRouter using httpx.
Business logic and prompt assembly live in services/ai_service.py.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TypeVar

import httpx
from fastapi import HTTPException
from pydantic import BaseModel

from app.config import Settings, get_settings
from core.ai_proposal_normalizer import prepare_structured_proposal_payload
from core.exceptions import AIConfigurationError, AIGenerationError
from core.json_utils import parse_ai_json_response
from schemas.proposal import StructuredProposal

logger = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
SYSTEM_PROMPT_PATH = PROMPTS_DIR / "system.md"

ResponseModelT = TypeVar("ResponseModelT", bound=BaseModel)


DEFAULT_SYSTEM_PROMPT = "You are a professional technical proposal assistant."


def load_system_prompt() -> str:
    """Load the system prompt from the markdown file on disk."""
    if not SYSTEM_PROMPT_PATH.is_file():
        raise AIConfigurationError(
            f"System prompt file not found: {SYSTEM_PROMPT_PATH}"
        )

    return SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()


class OpenRouterClient:
    """Thin wrapper around the OpenRouter chat completions endpoint."""

    def __init__(self, settings: Settings | None = None) -> None:
        settings = settings or get_settings()
        self._settings = settings

    def _build_headers(self) -> dict[str, str]:
        if not self._settings.OPENROUTER_API_KEY.strip():
            raise AIConfigurationError()

        return {
            "Authorization": f"Bearer {self._settings.OPENROUTER_API_KEY}",
            "Content-Type": "application/json",
        }

    async def generate_structured_response(
        self,
        *,
        user_prompt: str,
        response_model: type[ResponseModelT],
        system_prompt: str | None = None,
    ) -> ResponseModelT:
        """Send a chat completion request and parse the JSON content into a Pydantic model."""
        system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT

        payload = {
            "model": self._settings.OPENROUTER_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=self._settings.OPENROUTER_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=self._build_headers(),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            logger.exception("OpenRouter request timed out")
            raise HTTPException(
                status_code=504,
                detail="The AI service timed out. Please try again with a shorter request.",
            ) from exc
        except httpx.RequestError as exc:
            logger.exception("OpenRouter connection error")
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the AI service. Check your network and API URL.",
            ) from exc
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception("Unexpected OpenRouter client error")
            raise HTTPException(status_code=502, detail="Unexpected AI service error.") from exc

        if response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="OpenRouter authentication failed. Check OPENROUTER_API_KEY in your environment.",
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="OpenRouter rate limit reached. Please try again shortly.",
            )

        if response.status_code >= 500:
            raise HTTPException(
                status_code=502,
                detail="OpenRouter returned a server error. Please try again later.",
            )

        if response.status_code != 200:
            detail = response.text[:500] if hasattr(response, "text") else "Unknown error"
            raise HTTPException(status_code=502, detail=f"OpenRouter request failed: {detail}")

        try:
            data = response.json()
        except ValueError as exc:
            raise AIGenerationError("OpenRouter returned an invalid response payload.") from exc

        content = None
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise AIGenerationError("OpenRouter returned an empty or malformed response.")

        if not content:
            raise AIGenerationError("OpenRouter returned an empty response.")

        logger.info(
            "OpenRouter raw response received (chars=%d, model=%s)",
            len(content),
            self._settings.OPENROUTER_MODEL,
        )
        logger.debug("OpenRouter raw response content: %s", content)

        try:
            parsed_data = parse_ai_json_response(content)
            logger.info(
                "OpenRouter JSON parsed successfully (type=%s, keys=%s)",
                type(parsed_data).__name__,
                list(parsed_data.keys()) if isinstance(parsed_data, dict) else "n/a",
            )
            if response_model is StructuredProposal:
                normalized_data = prepare_structured_proposal_payload(parsed_data)
            else:
                normalized_data = parsed_data
            parsed = response_model.model_validate(normalized_data)
            logger.info("OpenRouter response validated against %s", response_model.__name__)
        except AIGenerationError:
            raise
        except Exception as exc:
            logger.error(
                "OpenRouter response failed schema validation. error=%s raw_response=%s",
                exc,
                content,
            )
            if hasattr(exc, "errors"):
                details = "; ".join(
                    f"{err.get('loc', ('?',))[-1]}: {err.get('msg', 'invalid')}"
                    for err in exc.errors()
                )
                raise AIGenerationError(
                    f"AI response schema validation failed: {details}"
                ) from exc
            raise AIGenerationError(
                f"AI response schema validation failed: {exc}"
            ) from exc

        return parsed

    async def generate_text_response(
        self,
        *,
        user_prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        """Send a chat completion request and return plain-text content."""
        system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT

        payload = {
            "model": self._settings.OPENROUTER_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=self._settings.OPENROUTER_TIMEOUT_SECONDS) as client:
                response = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=self._build_headers(),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            logger.exception("OpenRouter request timed out")
            raise HTTPException(
                status_code=504,
                detail="The AI service timed out. Please try again with a shorter request.",
            ) from exc
        except httpx.RequestError as exc:
            logger.exception("OpenRouter connection error")
            raise HTTPException(
                status_code=502,
                detail="Unable to connect to the AI service. Check your network and API URL.",
            ) from exc
        except Exception as exc:  # pragma: no cover - defensive fallback
            logger.exception("Unexpected OpenRouter client error")
            raise HTTPException(status_code=502, detail="Unexpected AI service error.") from exc

        if response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="OpenRouter authentication failed. Check OPENROUTER_API_KEY in your environment.",
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=429,
                detail="OpenRouter rate limit reached. Please try again shortly.",
            )

        if response.status_code >= 500:
            raise HTTPException(
                status_code=502,
                detail="OpenRouter returned a server error. Please try again later.",
            )

        if response.status_code != 200:
            detail = response.text[:500] if hasattr(response, "text") else "Unknown error"
            raise HTTPException(status_code=502, detail=f"OpenRouter request failed: {detail}")

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AIGenerationError("OpenRouter returned an empty or malformed response.") from exc

        if not content or not str(content).strip():
            raise AIGenerationError("OpenRouter returned an empty response.")

        return str(content).strip()


def get_openrouter_client(settings: Settings | None = None) -> OpenRouterClient:
    """Factory helper for creating an OpenRouterClient instance."""
    return OpenRouterClient(settings=settings)
