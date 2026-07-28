import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.proposals_store import save_proposal
from tests.test_helpers import reset_test_database


MOCK_PROPOSAL = {
    "title": "Campus Network Upgrade",
    "client": "Acme Corp",
    "executive_summary": "Modern network design.",
    "client_requirements": "Secure connectivity.",
    "problem_analysis": "Legacy issues.",
    "objectives": "Improve reliability.",
    "proposed_solution": "Upgrade core.",
    "network_architecture": "Dual-core.",
    "recommended_hardware": [],
    "technical_recommendations": {"equipment": [], "recommendation_rationale": "", "alternatives": []},
    "software_stack": "Cisco",
    "network_topology": "Three-tier",
    "ip_addressing_strategy": "/24 subnets",
    "vlan_design": "Segmented VLANs",
    "security_architecture": {"firewall": "NGFW"},
    "implementation_methodology": ["Phase 1"],
    "project_timeline": [{"phase": "Design", "duration": "2 weeks", "activities": "Workshop"}],
    "testing_validation": "Acceptance tests",
    "documentation": "As-built docs",
    "training": "Admin training",
    "maintenance_support": "12-month SLA",
    "risks": ["Change window"],
    "cost_estimation": {"total_estimated_tnd": "100,000 TND"},
    "conclusion": "Proceed with upgrade.",
    "presales_analysis": {
        "employees": 200,
        "branches": 2,
        "bandwidth": "500 Mbps",
        "wifi_required": True,
        "vpn_required": True,
        "firewall_required": True,
        "active_directory": True,
        "voip": False,
        "redundancy": True,
        "cloud": False,
        "monitoring": True,
        "estimated_growth": "10%",
    },
    "project_classification": "Medium",
    "sizing_confidence": "HIGH",
    "design_assumptions": ["Standard office layout"],
}


class DashboardAnalyticsTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_dashboard_returns_analytics_payload(self) -> None:
        save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements", created_by="system")

        response = self.client.get("/api/v1/dashboard")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertGreaterEqual(body["total_proposals"], 1)
        self.assertIn("proposal_status", body)
        self.assertIn("recent_proposals", body)
        self.assertIn("top_clients", body)
        self.assertIsInstance(body["proposal_status"], list)
        self.assertGreaterEqual(len(body["proposal_status"]), 5)

    def test_dashboard_requires_authentication_when_auth_enabled(self) -> None:
        from tests.test_helpers import disable_auth_bypass_for_tests

        disable_auth_bypass_for_tests()
        response = self.client.get("/api/v1/dashboard")
        self.assertEqual(response.status_code, 401)

    def test_dashboard_alias_route_returns_same_data(self) -> None:
        save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")

        v1_response = self.client.get("/api/v1/dashboard")
        alias_response = self.client.get("/api/dashboard")
        self.assertEqual(v1_response.status_code, 200)
        self.assertEqual(alias_response.status_code, 200)
        self.assertEqual(
            alias_response.json()["total_proposals"],
            v1_response.json()["total_proposals"],
        )

    def test_dashboard_matches_proposal_history_scope(self) -> None:
        save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements", created_by="system")

        from app.storage.proposals_store import get_all_proposals

        history_count = len(get_all_proposals(admin=True))
        response = self.client.get("/api/v1/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_proposals"], history_count)
        self.assertGreaterEqual(len(response.json()["recent_proposals"]), 1)
        self.assertEqual(response.json()["recent_proposals"][0]["client"], "Acme Corp")

    def test_generate_proposal_updates_dashboard_counts(self) -> None:
        with patch(
            "app.main.generate_structured_proposal",
            new=AsyncMock(return_value=MOCK_PROPOSAL),
        ):
            generate_response = self.client.post(
                "/generate-proposal",
                json={"document_text": "200 users across 2 branches with Wi-Fi and VPN."},
            )
        self.assertEqual(generate_response.status_code, 200)

        dashboard_response = self.client.get("/api/v1/dashboard")
        self.assertEqual(dashboard_response.status_code, 200)
        body = dashboard_response.json()
        self.assertGreaterEqual(body["total_proposals"], 1)
        self.assertGreaterEqual(body["proposals_this_month"], 1)
        self.assertGreaterEqual(len(body["recent_proposals"]), 1)


if __name__ == "__main__":
    unittest.main()
