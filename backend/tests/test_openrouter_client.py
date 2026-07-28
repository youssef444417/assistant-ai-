import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from ai.client import OpenRouterClient
from ai.prompts.schemas import TechnicalOfferResponse
from app.config import Settings
from services.ai_service import OpenRouterClient as ServiceOpenRouterClient


class FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        self._post = kwargs.get("post")

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def post(self, *args, **kwargs):
        return self._post(*args, **kwargs)


class OpenRouterClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_generate_structured_response_parses_json(self):
        settings = Settings(OPENROUTER_API_KEY="test-key", OPENROUTER_MODEL="test/model")
        client = OpenRouterClient(settings=settings)

        payload = {
            "choices": [
                {
                    "message": {
                        "content": '{"title": "Demo Offer", "sections": {"context": "x", "requirements": "y", "solution": "z", "architecture": "a", "implementation": "b", "deployment": "c", "deliverables": "d", "timeline": "e", "maintenance": "f", "conclusion": "g"}}'
                    }
                }
            ]
        }

        response = SimpleNamespace(status_code=200, json=lambda: payload)
        fake_post = AsyncMock(return_value=response)

        with patch("ai.client.httpx.AsyncClient", side_effect=lambda *args, **kwargs: FakeAsyncClient(post=fake_post)):
            result = await client.generate_structured_response(
                user_prompt="Generate a proposal",
                response_model=TechnicalOfferResponse,
            )

        self.assertEqual(result.title, "Demo Offer")
        self.assertEqual(result.sections.context, "x")

    async def test_generate_structured_response_parses_markdown_json(self):
        settings = Settings(OPENROUTER_API_KEY="test-key", OPENROUTER_MODEL="test/model")
        client = OpenRouterClient(settings=settings)

        payload = {
            "choices": [
                {
                    "message": {
                        "content": (
                            "Here is the JSON:\n```json\n"
                            '{"title": "Demo Offer", "sections": {"context": "x", "requirements": "y", '
                            '"solution": "z", "architecture": "a", "implementation": "b", "deployment": "c", '
                            '"deliverables": "d", "timeline": "e", "maintenance": "f", "conclusion": "g"}}\n'
                            "```"
                        )
                    }
                }
            ]
        }

        response = SimpleNamespace(status_code=200, json=lambda: payload)
        fake_post = AsyncMock(return_value=response)

        with patch("ai.client.httpx.AsyncClient", side_effect=lambda *args, **kwargs: FakeAsyncClient(post=fake_post)):
            result = await client.generate_structured_response(
                user_prompt="Generate a proposal",
                response_model=TechnicalOfferResponse,
            )

        self.assertEqual(result.title, "Demo Offer")
        self.assertEqual(result.sections.context, "x")

    async def test_generate_structured_response_raises_app_error_on_401(self):
        settings = Settings(OPENROUTER_API_KEY="test-key", OPENROUTER_MODEL="test/model")
        client = OpenRouterClient(settings=settings)

        response = SimpleNamespace(status_code=401, text=lambda: "Unauthorized")
        fake_post = AsyncMock(return_value=response)

        with patch("ai.client.httpx.AsyncClient", side_effect=lambda *args, **kwargs: FakeAsyncClient(post=fake_post)):
            with self.assertRaises(HTTPException) as context:
                await client.generate_structured_response(
                    user_prompt="Generate a proposal",
                    response_model=TechnicalOfferResponse,
                )

        self.assertEqual(context.exception.status_code, 401)
        self.assertIn("OpenRouter authentication failed", context.exception.detail)

    async def test_service_openrouter_client_returns_plain_text(self):
        settings = Settings(OPENROUTER_API_KEY="test-key", OPENROUTER_MODEL="test/model")
        client = ServiceOpenRouterClient(settings=settings)

        response = SimpleNamespace(status_code=200, json=lambda: {"choices": [{"message": {"content": "Generated text"}}]})
        fake_post = AsyncMock(return_value=response)

        with patch("services.ai_service.httpx.AsyncClient", side_effect=lambda *args, **kwargs: FakeAsyncClient(post=fake_post)):
            result = await client.generate("Write a proposal")

        self.assertEqual(result, "Generated text")

    async def test_service_openrouter_client_returns_provider_error_message(self):
        settings = Settings(OPENROUTER_API_KEY="test-key", OPENROUTER_MODEL="test/model")
        client = ServiceOpenRouterClient(settings=settings)

        response = SimpleNamespace(status_code=400, json=lambda: {"error": {"message": "Model not found"}}, text=lambda: '{"error": {"message": "Model not found"}}')
        fake_post = AsyncMock(return_value=response)

        with patch("services.ai_service.httpx.AsyncClient", side_effect=lambda *args, **kwargs: FakeAsyncClient(post=fake_post)):
            with self.assertRaises(Exception) as context:
                await client.generate("Write a proposal")

        self.assertIn("Model not found", str(context.exception))


if __name__ == "__main__":
    unittest.main()
