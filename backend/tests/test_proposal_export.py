import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_helpers import enable_auth_bypass_for_tests, reset_test_database


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


MOCK_PROPOSAL = {
    "title": "Enterprise Network Proposal",
    "client": "Acme",
    "date": "03 July 2026",
    "version": "1.0",
    "executive_summary": "A modern network upgrade plan.",
    "client_requirements": "High availability and secure segmentation.",
    "problem_analysis": "Legacy infrastructure creates reliability issues.",
    "objectives": "Modernize core network with zero-trust controls.",
    "proposed_solution": "Implement a resilient core and edge architecture.",
    "network_architecture": "Dual-core design with segmentation.",
    "recommended_hardware": [
        {
            "category": "Switches",
            "product": "Cisco Catalyst 9300",
            "rationale": "Enterprise-grade switching with PoE+.",
        }
    ],
    "technical_recommendations": {
        "equipment": [
            {
                "category": "Switches",
                "recommended_product": "Cisco Catalyst 9300-48P",
                "qty": "4",
                "justification": "PoE access layer for 100 users with growth headroom.",
            }
        ],
        "recommendation_rationale": "Stack sized for headquarters redundancy and security.",
        "alternatives": [
            {
                "primary": "Cisco Catalyst 9300",
                "alternative": "Juniper EX4400",
                "reason": "Alternative access switch platform.",
            }
        ],
    },
    "software_stack": ["Cisco IOS-XE", "Fortinet FortiOS", "Microsoft Windows Server"],
    "network_topology": "Three-tier campus design with redundant uplinks.",
    "ip_addressing_strategy": "Structured /24 subnets per VLAN.",
    "vlan_design": "User, server, management, and guest VLANs.",
    "security_architecture": {
        "firewall": "Perimeter NGFW",
        "vpn": "IPsec site-to-site",
        "mfa": "Conditional access MFA",
        "ids_ips": "Inline IPS",
        "backup": "Daily backups with offsite copy",
        "monitoring": "Centralized SIEM and SNMP",
    },
    "implementation_methodology": ["Assessment", "Deployment", "Validation"],
    "project_timeline": [
        {"phase": "Assessment", "duration": "2 weeks", "activities": "Audit and design"},
        {"phase": "Deployment", "duration": "4 weeks", "activities": "Install and configure"},
    ],
    "testing_validation": "Functional and performance acceptance tests.",
    "documentation": "As-built diagrams and operational runbooks.",
    "training": "Administrator training sessions.",
    "maintenance_support": "12-month support contract.",
    "risks": ["Change window", "Vendor delays"],
    "cost_estimation": {
        "hardware": "120,000 TND",
        "professional_services": "60,000 TND",
        "total_estimated_tnd": "180,000 TND",
    },
    "conclusion": "Prologic Tunisia recommends proceeding with this phased upgrade.",
}


class ProposalPdfAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database(auth_bypass=False)
        self.app = create_app()
        self.client = TestClient(self.app)

        admin_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.admin_token = admin_login.json()["accessToken"]

        for email, full_name in (
            ("engineer-a@prologic.com", "Engineer A"),
            ("engineer-b@prologic.com", "Engineer B"),
        ):
            response = self.client.post(
                "/api/v1/auth/users",
                headers=_auth_headers(self.admin_token),
                json={
                    "fullName": full_name,
                    "email": email,
                    "password": "Engineer@12345",
                    "role": "PRESALES_ENGINEER",
                },
            )
            self.assertEqual(response.status_code, 200)

        login_a = self.client.post(
            "/api/v1/auth/login",
            json={"email": "engineer-a@prologic.com", "password": "Engineer@12345"},
        )
        login_b = self.client.post(
            "/api/v1/auth/login",
            json={"email": "engineer-b@prologic.com", "password": "Engineer@12345"},
        )
        self.engineer_a_token = login_a.json()["accessToken"]
        self.engineer_b_token = login_b.json()["accessToken"]
        self.engineer_a_id = login_a.json()["user"]["id"]

    def _export_pdf_as_engineer_a(self) -> str:
        response = self.client.post(
            "/api/v1/proposals/export-pdf",
            headers=_auth_headers(self.engineer_a_token),
            json={"proposal": MOCK_PROPOSAL},
        )
        self.assertEqual(response.status_code, 200)
        proposal_id = response.json()["proposal_id"]
        assert proposal_id is not None
        return proposal_id

    def test_proposal_pdf_requires_authentication(self) -> None:
        proposal_id = self._export_pdf_as_engineer_a()
        response = self.client.get(f"/api/v1/proposals/{proposal_id}/pdf")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"]["code"], "AUTHENTICATION_FAILED")

    def test_owner_can_download_proposal_pdf(self) -> None:
        proposal_id = self._export_pdf_as_engineer_a()
        response = self.client.get(
            f"/api/v1/proposals/{proposal_id}/pdf",
            headers=_auth_headers(self.engineer_a_token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_admin_can_download_any_proposal_pdf(self) -> None:
        proposal_id = self._export_pdf_as_engineer_a()
        response = self.client.get(
            f"/api/v1/proposals/{proposal_id}/pdf",
            headers=_auth_headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_other_engineer_cannot_download_proposal_pdf(self) -> None:
        proposal_id = self._export_pdf_as_engineer_a()
        response = self.client.get(
            f"/api/v1/proposals/{proposal_id}/pdf",
            headers=_auth_headers(self.engineer_b_token),
        )
        self.assertEqual(response.status_code, 403)
        body = response.json()
        message = body.get("detail") or body.get("error", {}).get("message", "")
        self.assertIn("access", message.lower())


class ProposalExportTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database()
        enable_auth_bypass_for_tests()
        self.app = create_app()
        self.client = TestClient(self.app)
        self.mock_proposal = MOCK_PROPOSAL

    def test_export_proposal_pdf_returns_download_link_and_saves_history(self) -> None:
        response = self.client.post(
            "/api/v1/proposals/export-pdf",
            json={"proposal": self.mock_proposal},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertTrue(body["download_url"].startswith("/storage/pdfs/proposal_"))
        self.assertTrue(body["download_url"].endswith(".pdf"))
        self.assertIsNotNone(body.get("proposal_id"))

        pdf_response = self.client.get(body["download_url"])
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response.headers["content-type"], "application/pdf")
        self.assertTrue(pdf_response.content.startswith(b"%PDF"))

        list_response = self.client.get("/api/v1/proposals")
        self.assertEqual(list_response.status_code, 200)
        list_body = list_response.json()
        proposals = list_body.get("data") or list_body.get("proposals") or []
        self.assertGreaterEqual(len(proposals), 1)
        self.assertEqual(proposals[0]["title"], "Enterprise Network Proposal")

        detail_response = self.client.get(f"/api/v1/proposals/{body['proposal_id']}")
        self.assertEqual(detail_response.status_code, 200)
        detail = detail_response.json()
        self.assertEqual(detail["proposal"]["client"], "Acme")

        stored_pdf = self.client.get(f"/api/v1/proposals/{body['proposal_id']}/pdf")
        self.assertEqual(stored_pdf.status_code, 200)
        self.assertTrue(stored_pdf.content.startswith(b"%PDF"))

    def test_generate_proposal_pdf_one_click_returns_download_link(self) -> None:
        mock_pdf_result = {
            "filename": "proposal_1700000000.pdf",
            "file_path": "storage/pdfs/proposal_1700000000.pdf",
            "download_url": "/storage/pdfs/proposal_1700000000.pdf",
            "proposal_id": "11111111-1111-1111-1111-111111111111",
        }

        with patch(
            "api.v1.proposals.generate_proposal_pdf_from_document_text",
            new=AsyncMock(return_value=mock_pdf_result),
        ):
            response = self.client.post(
                "/api/v1/proposals/generate-pdf",
                json={"document_text": "Client needs a secure enterprise network upgrade."},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["download_url"], "/storage/pdfs/proposal_1700000000.pdf")
        self.assertEqual(body["proposal_id"], "11111111-1111-1111-1111-111111111111")


if __name__ == "__main__":
    unittest.main()
