"""
End-to-end integration test for the proposal pipeline.

Exercises upload → presales missing-field detection → AI generation (mocked LLM only)
→ export → DOCX fill through the real FastAPI app and service stack.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from docx import Document
from fastapi.testclient import TestClient

from app.main import create_app
from core.ai_proposal_normalizer import prepare_structured_proposal_payload
from db.session import SessionLocal
from models.document import Document as DocumentModel
from services.presales_analysis_service import assess_sizing_confidence, extract_requirements_from_text
from services.template_engine import DOCX_STORAGE_DIR, clear_master_template_cache, ensure_master_template
from services.template_ingestion_service import clean_text
from tests.test_docx_fill import (
    SAMPLE_PROJECT_SCOPE,
    SAMPLE_TEAM_MEMBERS,
    SECTION_ONE_MARKER,
    _find_dedicated_team_table,
    _find_scoop_heading_index,
)
from tests.test_helpers import reset_test_database

BACKEND_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DOCX = BACKEND_ROOT / "tests" / "fixtures" / "cahier_des_charges_sample.docx"

ENGINEER_SOLUTION_SUMMARY = (
    "Architecture hub-and-spoke sécurisée avec pare-feu NGFW en haute disponibilité, "
    "segmentation VLAN, VPN inter-sites et couverture Wi-Fi 6 centralisée."
)

MOCK_STRUCTURED_AI_PAYLOAD = {
    "title": "Offre technique — Modernisation réseau bancaire",
    "client": "Banque Régionale du Centre",
    "presales_analysis": {
        "project_type": "Network Infrastructure Upgrade",
        "employees": "To Be Confirmed",
        "branches": 4,
        "bandwidth": "To Be Confirmed",
        "wifi_required": True,
        "vpn_required": True,
        "firewall_required": True,
        "active_directory": True,
        "voip": True,
        "redundancy": True,
        "cloud": False,
        "monitoring": True,
        "estimated_growth": "To Be Confirmed",
    },
    "project_classification": "To Be Confirmed",
    "sizing_confidence": "LOW",
    "missing_sizing_fields": [
        "number of employees/users",
        "internet bandwidth",
    ],
    "preliminary_recommendations": True,
    "recommendation_notice": "Preliminary recommendations only — discovery required.",
    "design_assumptions": [
        "Alimentation électrique conforme dans les locaux techniques",
        "Accès aux baies réseau existantes pendant la migration",
    ],
    "bill_of_materials": [],
    "project_deliverables": ["Architecture réseau", "Plan de déploiement", "Rapport de tests"],
    "acceptance_criteria": ["VPN opérationnel", "Pare-feu validé", "Couverture Wi-Fi vérifiée"],
    "executive_summary": "Modernisation réseau pour le siège et les agences de la banque.",
    "client_requirements": "Segmentation VLAN, NGFW, VPN inter-sites, Wi-Fi 6 et supervision SIEM.",
    "problem_analysis": "Infrastructure héritée limitant la résilience et la sécurité.",
    "objectives": "Améliorer la résilience, la sécurité périmétrique et la connectivité inter-sites.",
    "proposed_solution": ENGINEER_SOLUTION_SUMMARY,
    "network_architecture": "Architecture cœur/agrégation/access avec redondance au siège.",
    "recommended_hardware": [],
    "technical_recommendations": {
        "equipment": [
            {
                "category": "Firewalls",
                "recommended_product": "To Be Confirmed (requires discovery phase)",
                "qty": "2",
                "justification": "Paire HA NGFW pour le siège et les VPN inter-sites.",
            }
        ],
        "recommendation_rationale": "Dimensionnement préliminaire en attente de découverte client.",
        "alternatives": [],
    },
    "software_stack": ["FortiOS", "Windows Server", "SNMP/SIEM"],
    "network_topology": "Hub-and-spoke entre le siège et les agences.",
    "ip_addressing_strategy": "Plan d'adressage RFC1918 structuré par VLAN.",
    "vlan_design": "VLANs utilisateurs, serveurs, VoIP, invités et management.",
    "security_architecture": {
        "firewall": "NGFW périmétrique en HA",
        "vpn": "IPsec site-à-site",
        "mfa": "MFA pour accès administrateur et VPN",
        "ids_ips": "IPS inline sur le pare-feu",
        "backup": "Sauvegardes quotidiennes des configurations",
        "monitoring": "Supervision SNMP et intégration SIEM",
    },
    "implementation_methodology": ["Phase 1: Audit", "Phase 2: Déploiement", "Phase 3: Validation"],
    "project_timeline": [
        {"phase": "Audit et conception", "duration": "3 semaines", "activities": "Atelier et design"},
        {"phase": "Déploiement", "duration": "6 semaines", "activities": "Installation et migration"},
    ],
    "testing_validation": "Tests d'acceptation par phase avec critères signés.",
    "documentation": "Schémas as-built et procédures d'exploitation.",
    "training": "Formation administrateurs réseau et sécurité.",
    "maintenance_support": "Support 12 mois avec SLA.",
    "risks": ["Fenêtre de migration", "Dépendance opérateur WAN"],
    "cost_estimation": {
        "hardware": "To Be Confirmed",
        "professional_services": "To Be Confirmed",
        "total_estimated_tnd": "To Be Confirmed",
    },
    "conclusion": "Prologic Tunisia recommande un atelier de découverte avant engagement commercial.",
}


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _build_document_text(extracted_text: str) -> str:
    return (
        f"{extracted_text.strip()}\n\n"
        f"Engineer proposed solution summary:\n{ENGINEER_SOLUTION_SUMMARY}"
    )


class FakeAsyncClient:
    """Routes mocked OpenRouter HTTP responses without hitting the network."""

    def __init__(self, *args, **kwargs):
        self._post = kwargs.get("post")

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def post(self, *args, **kwargs):
        return self._post(*args, **kwargs)


class E2EProposalFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not FIXTURE_DOCX.is_file():
            raise FileNotFoundError(f"Missing fixture DOCX: {FIXTURE_DOCX}")
        os.environ.setdefault("OPENROUTER_API_KEY", "test-key-for-e2e")
        clear_master_template_cache()
        ensure_master_template()

    def setUp(self) -> None:
        reset_test_database(auth_bypass=False)
        self.app = create_app()
        self.client = TestClient(self.app)
        self.created_paths: list[Path] = []

        admin_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.assertEqual(admin_login.status_code, 200)
        self.admin_token = admin_login.json()["accessToken"]

        engineer_login = self.client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "E2E Engineer",
                "email": "e2e-engineer@prologic.com",
                "password": "Engineer@12345",
            },
        )
        self.assertEqual(engineer_login.status_code, 200)
        self.engineer_token = engineer_login.json()["accessToken"]

    def tearDown(self) -> None:
        for path in self.created_paths:
            if path.is_file():
                path.unlink(missing_ok=True)
        reset_test_database(auth_bypass=False)
        clear_master_template_cache()

    def _track_path(self, path: str | Path) -> None:
        resolved = Path(path)
        if not resolved.is_absolute():
            resolved = (BACKEND_ROOT / resolved).resolve()
        self.created_paths.append(resolved)

    def _mock_openrouter_post(self):
        prepared = prepare_structured_proposal_payload(MOCK_STRUCTURED_AI_PAYLOAD)
        structured_content = json.dumps(prepared)
        call_count = {"value": 0}

        async def fake_post(*args, **kwargs):
            call_count["value"] += 1
            if call_count["value"] == 1:
                content = structured_content
            else:
                content = SAMPLE_PROJECT_SCOPE
            response = SimpleNamespace(
                status_code=200,
                json=lambda: {"choices": [{"message": {"content": content}}]},
            )
            return response

        return patch(
            "ai.client.httpx.AsyncClient",
            side_effect=lambda *args, **kwargs: FakeAsyncClient(post=AsyncMock(side_effect=fake_post)),
        )

    def test_full_proposal_pipeline_upload_to_docx_export(self) -> None:
        # --- Step 1: Upload cahier des charges via real endpoint ---
        with FIXTURE_DOCX.open("rb") as handle:
            upload_response = self.client.post(
                "/api/v1/documents/upload",
                headers=_auth_headers(self.engineer_token),
                files={
                    "file": (
                        "cahier_des_charges_sample.docx",
                        handle,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
            )

        self.assertEqual(upload_response.status_code, 201, upload_response.text)
        upload_body = upload_response.json()
        self.assertGreater(upload_body["char_count"], 0)
        self.assertGreater(upload_body["word_count"], 0)
        self._track_path(upload_body["path"])

        document_id = upload_body["document_id"]

        # --- Step 2: Real extraction + missing-field detection on stored text ---
        # No dedicated HTTP endpoint exists; detection runs in presales_analysis_service
        # using the text persisted by the upload pipeline.
        db = SessionLocal()
        try:
            doc_record = db.get(DocumentModel, document_id)
            self.assertIsNotNone(doc_record)
            extracted_text = (doc_record.extracted_text or "").strip()
        finally:
            db.close()

        self.assertGreater(len(extracted_text), 50)
        self.assertIn("Banque", extracted_text)
        self.assertNotIn("enveloppe budgétaire confirmée", extracted_text.lower())

        analysis = extract_requirements_from_text(extracted_text)
        confidence_meta = assess_sizing_confidence(analysis)
        missing_fields = confidence_meta["missing_sizing_fields"]

        missing_joined = " ".join(missing_fields).lower()
        self.assertIn(
            "bandwidth",
            missing_joined,
            f"Expected missing internet bandwidth to be flagged; got {missing_fields}",
        )
        self.assertIn(
            "employee",
            missing_joined,
            f"Expected missing employee count to be flagged; got {missing_fields}",
        )

        # Budget is deliberately omitted from the fixture, but the presales engine
        # tracks sizing gaps (employees/branches/bandwidth), not a dedicated budget field.
        self.assertTrue(
            any(term in extracted_text.lower() for term in ("budget", "budgetaire", "enveloppe")),
            "Fixture should state that budget is not specified",
        )

        document_text = _build_document_text(extracted_text)

        # --- Step 3: Full proposal generation (only OpenRouter HTTP mocked) ---
        with self._mock_openrouter_post():
            generate_response = self.client.post(
                "/generate-proposal",
                headers=_auth_headers(self.engineer_token),
                json={"document_text": document_text},
            )

        self.assertEqual(generate_response.status_code, 200, generate_response.text)
        generate_body = generate_response.json()
        self.assertTrue(generate_body["success"], generate_body.get("error"))
        proposal = generate_body["proposal"]
        proposal_id = generate_body["id"]
        self.assertIsNotNone(proposal_id)

        project_scope = str(proposal.get("project_scope") or "").strip()
        self.assertTrue(project_scope, "Expected non-empty project_scope in generation response")
        self.assertIn("Périmètre inclus", project_scope)

        # Team members are supplied at export time (wizard flow), not during generation.
        export_proposal = {
            **proposal,
            "proposed_solution": ENGINEER_SOLUTION_SUMMARY,
            "team_members": SAMPLE_TEAM_MEMBERS,
            "project_scope": project_scope,
        }
        self.assertEqual(len(export_proposal["team_members"]), 2)

        # --- Step 4: Real export endpoint writes PDF + DOCX ---
        export_response = self.client.post(
            "/api/v1/proposals/export-pdf",
            headers=_auth_headers(self.engineer_token),
            json={"proposal": export_proposal, "proposal_id": proposal_id},
        )
        self.assertEqual(export_response.status_code, 200, export_response.text)
        export_body = export_response.json()
        self.assertTrue(export_body["success"])
        self.assertEqual(export_body["proposal_id"], proposal_id)

        docx_path = DOCX_STORAGE_DIR / f"proposal_{proposal_id}.docx"
        self.assertTrue(docx_path.is_file(), f"Expected DOCX at {docx_path}")
        self._track_path(docx_path)

        if export_body.get("download_url"):
            pdf_path = BACKEND_ROOT / export_body["download_url"].lstrip("/")
            if pdf_path.is_file():
                self._track_path(pdf_path)

        # --- Step 5: Verify DOCX content with python-docx ---
        document = Document(str(docx_path))
        full_text = "\n".join(clean_text(paragraph.text) for paragraph in document.paragraphs)
        self.assertIn(SECTION_ONE_MARKER, full_text)

        scoop_index = _find_scoop_heading_index(document.paragraphs)
        self.assertIsNotNone(scoop_index, "Scoop du projet heading not found in exported DOCX")

        following_texts = [
            clean_text(paragraph.text)
            for paragraph in document.paragraphs[scoop_index + 1 : scoop_index + 8]
            if clean_text(paragraph.text)
        ]
        self.assertTrue(following_texts, "Expected non-empty text after Scoop du projet heading")
        self.assertIn(
            "Le client souhaite moderniser son infrastructure réseau",
            following_texts[0],
        )

        team_table = _find_dedicated_team_table(document)
        self.assertIsNotNone(team_table, "Équipe dédiée table not found in exported DOCX")
        self.assertEqual(len(team_table.rows), 3, "Expected header row plus 2 team member rows")

        first_row = [clean_text(cell.text) for cell in team_table.rows[1].cells]
        second_row = [clean_text(cell.text) for cell in team_table.rows[2].cells]
        self.assertEqual(first_row[0], SAMPLE_TEAM_MEMBERS[0]["name"])
        self.assertEqual(first_row[1], SAMPLE_TEAM_MEMBERS[0]["email"])
        self.assertEqual(first_row[2], SAMPLE_TEAM_MEMBERS[0]["phone"])
        self.assertEqual(second_row[0], SAMPLE_TEAM_MEMBERS[1]["name"])
        self.assertEqual(second_row[1], SAMPLE_TEAM_MEMBERS[1]["email"])
        self.assertEqual(second_row[2], SAMPLE_TEAM_MEMBERS[1]["phone"])


if __name__ == "__main__":
    unittest.main()
