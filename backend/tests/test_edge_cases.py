"""
Edge-case tests for the proposal pipeline.

Covers zero team members, AI generation failures, and unreadable uploads.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from docx import Document
from fastapi.testclient import TestClient

from app.main import create_app
from core.exceptions import AIGenerationError
from services.template_engine import (
    clear_master_template_cache,
    ensure_master_template,
    extract_team_members_from_proposal,
    fill_proposal_docx,
)
from services.template_ingestion_service import clean_text
from services.text_extraction_service import extract_text_from_file
from tests.test_docx_fill import _find_dedicated_team_table
from tests.test_helpers import reset_test_database

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_EMPTY_DOCX = BACKEND_ROOT / "tests" / "fixtures" / "empty_cahier_des_charges.docx"
FIXTURE_CORRUPT_DOCX = BACKEND_ROOT / "tests" / "fixtures" / "corrupted_cahier_des_charges.docx"


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _baseline_team_table_row_count() -> int:
    clear_master_template_cache()
    ensure_master_template()
    with tempfile.TemporaryDirectory() as temp_dir:
        output_path = Path(temp_dir) / "baseline.docx"
        fill_proposal_docx({"title": "Baseline", "project_scope": "Scope text."}, output_path=output_path)
        document = Document(str(output_path))
        team_table = _find_dedicated_team_table(document)
        assert team_table is not None
        return len(team_table.rows)


class ZeroTeamMembersTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_master_template_cache()
        ensure_master_template()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_path = Path(self.temp_dir.name) / "no_team.docx"
        self.baseline_rows = _baseline_team_table_row_count()

    def tearDown(self) -> None:
        clear_master_template_cache()
        self.temp_dir.cleanup()

    def test_extract_team_members_filters_blank_rows(self) -> None:
        members = extract_team_members_from_proposal({
            "team_members": [
                {"name": "", "email": "", "phone": ""},
                {"name": "  ", "email": "", "phone": ""},
            ],
        })
        self.assertEqual(members, [])

    def test_fill_proposal_docx_with_empty_team_list_preserves_placeholder_row(self) -> None:
        fill_proposal_docx(
            {
                "title": "Offre réseau",
                "project_scope": "Contexte projet minimal.",
                "team_members": [],
            },
            output_path=self.output_path,
        )

        document = Document(str(self.output_path))
        team_table = _find_dedicated_team_table(document)
        self.assertIsNotNone(team_table)
        self.assertEqual(len(team_table.rows), self.baseline_rows)

        if len(team_table.rows) > 1:
            placeholder_cells = [clean_text(cell.text) for cell in team_table.rows[1].cells]
            self.assertTrue(all(not value for value in placeholder_cells))

    def test_fill_proposal_docx_with_blank_team_entries_preserves_placeholder_row(self) -> None:
        fill_proposal_docx(
            {
                "title": "Offre réseau",
                "project_scope": "Contexte projet minimal.",
                "team_members": [{"name": "", "email": "", "phone": ""}],
            },
            output_path=self.output_path,
        )

        document = Document(str(self.output_path))
        team_table = _find_dedicated_team_table(document)
        self.assertIsNotNone(team_table)
        self.assertEqual(len(team_table.rows), self.baseline_rows)


class FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        self._post = kwargs.get("post")

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def post(self, *args, **kwargs):
        return self._post(*args, **kwargs)


class AIGenerationFailureTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database(auth_bypass=False)
        os.environ.setdefault("OPENROUTER_API_KEY", "test-key-edge-cases")
        self.app = create_app()
        self.client = TestClient(self.app)

        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.assertEqual(login.status_code, 200)
        self.token = login.json()["accessToken"]

    def tearDown(self) -> None:
        reset_test_database(auth_bypass=False)

    def test_generate_proposal_returns_structured_502_on_openrouter_rate_limit(self) -> None:
        async def fake_post(*args, **kwargs):
            raise httpx.TimeoutException("Request timed out")

        with patch(
            "ai.client.httpx.AsyncClient",
            side_effect=lambda *args, **kwargs: FakeAsyncClient(post=AsyncMock(side_effect=fake_post)),
        ):
            response = self.client.post(
                "/generate-proposal",
                headers=_auth_headers(self.token),
                json={"document_text": "Client needs a secure enterprise network upgrade."},
            )

        self.assertEqual(response.status_code, 502)
        body = response.json()
        self.assertFalse(body.get("success", True))
        self.assertEqual(body["error"]["code"], "AI_GENERATION_FAILED")
        self.assertIn("timed out", body["error"]["message"].lower())

    def test_generate_proposal_returns_structured_502_on_ai_generation_error(self) -> None:
        async def fake_generate(document_text: str, **kwargs):
            raise AIGenerationError("OpenRouter rate limit reached. Please try again shortly.")

        with patch("app.main.generate_structured_proposal", side_effect=fake_generate):
            response = self.client.post(
                "/generate-proposal",
                headers=_auth_headers(self.token),
                json={"document_text": "Client needs a secure enterprise network upgrade."},
            )

        self.assertEqual(response.status_code, 502)
        body = response.json()
        self.assertFalse(body.get("success", True))
        self.assertEqual(body["error"]["code"], "AI_GENERATION_FAILED")
        self.assertIn("rate limit", body["error"]["message"].lower())

    def test_generate_proposal_returns_401_without_token(self) -> None:
        response = self.client.post(
            "/generate-proposal",
            json={"document_text": "Client needs a secure enterprise network upgrade."},
        )
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertEqual(body["error"]["code"], "AUTHENTICATION_FAILED")


class UnreadableUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database()
        self.app = create_app()
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        reset_test_database()

    def test_extract_text_from_empty_docx_raises_clear_error(self) -> None:
        with self.assertRaises(Exception) as context:
            extract_text_from_file(FIXTURE_EMPTY_DOCX)
        self.assertIn("No readable text", str(context.exception))

    def test_upload_empty_docx_returns_structured_extraction_error(self) -> None:
        with FIXTURE_EMPTY_DOCX.open("rb") as handle:
            response = self.client.post(
                "/api/v1/documents/upload",
                files={
                    "file": (
                        "empty_cahier_des_charges.docx",
                        handle,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )

        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(body["error"]["code"], "TEXT_EXTRACTION_FAILED")
        self.assertIn("No readable text", body["error"]["message"])

    def test_upload_corrupted_docx_returns_structured_extraction_error(self) -> None:
        with FIXTURE_CORRUPT_DOCX.open("rb") as handle:
            response = self.client.post(
                "/api/v1/documents/upload",
                files={
                    "file": (
                        "corrupted_cahier_des_charges.docx",
                        handle,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )

        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(body["error"]["code"], "TEXT_EXTRACTION_FAILED")

    def test_upload_unsupported_extension_returns_415(self) -> None:
        response = self.client.post(
            "/api/v1/documents/upload",
            files={"file": ("notes.xyz", b"binary", "application/octet-stream")},
        )
        self.assertEqual(response.status_code, 415)
        body = response.json()
        self.assertEqual(body["error"]["code"], "UNSUPPORTED_FILE_TYPE")


if __name__ == "__main__":
    unittest.main()
