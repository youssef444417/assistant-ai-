import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.proposals_store import get_proposal_by_id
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


class ProposalPersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database()
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_generate_proposal_persists_to_database(self) -> None:
        with patch(
            "app.main.generate_structured_proposal",
            new=AsyncMock(return_value=MOCK_PROPOSAL),
        ):
            response = self.client.post(
                "/generate-proposal",
                json={"document_text": "200 users across 2 branches with Wi-Fi and VPN."},
            )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        proposal_id = body["id"]
        self.assertIsNotNone(proposal_id)

        stored = get_proposal_by_id(proposal_id)
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored["client"], "Acme Corp")
        self.assertIn("200 users", stored["inputRequirements"])
        self.assertIsNotNone(stored["presalesValidation"])
        self.assertEqual(stored["presalesValidation"]["projectAnalysis"]["sizingConfidence"], "HIGH")
        self.assertEqual(stored.get("status"), "Draft")
        self.assertIsNotNone(stored.get("engineering_score") or stored.get("engineeringScore"))
        self.assertIsNotNone(stored.get("project_size") or stored.get("projectSize"))

    def test_update_proposal_status(self) -> None:
        from app.storage.proposals_store import save_proposal

        record = save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")
        response = self.client.patch(
            f"/api/v1/proposals/{record['id']}/status",
            json={"status": "Under Review"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["proposal"]["status"], "Under Review")

    def test_patch_invalid_proposal_status_returns_400(self) -> None:
        from app.storage.proposals_store import save_proposal

        record = save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")
        response = self.client.patch(
            f"/api/v1/proposals/{record['id']}/status",
            json={"status": "Invalid Status"},
        )
        self.assertEqual(response.status_code, 400)

    def test_patch_invalid_status_transition_returns_400(self) -> None:
        from app.storage.proposals_store import save_proposal

        record = save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")
        response = self.client.patch(
            f"/api/v1/proposals/{record['id']}/status",
            json={"status": "Approved"},
        )
        self.assertEqual(response.status_code, 400)

    def test_status_transition_audit_is_recorded(self) -> None:
        from app.storage.proposals_store import get_proposal_status_audits, save_proposal

        record = save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")
        response = self.client.patch(
            f"/api/v1/proposals/{record['id']}/status",
            json={"status": "Under Review"},
        )
        self.assertEqual(response.status_code, 200)

        audits = get_proposal_status_audits(record["id"])
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0]["previousStatus"], "Draft")
        self.assertEqual(audits[0]["newStatus"], "Under Review")

    def test_full_workflow_transitions(self) -> None:
        from app.storage.proposals_store import save_proposal

        record = save_proposal(MOCK_PROPOSAL, input_requirements="Sample requirements")
        proposal_id = record["id"]
        transitions = [
            "Under Review",
            "Approved",
            "Sent to Client",
            "Archived",
        ]
        for status in transitions:
            response = self.client.patch(
                f"/api/v1/proposals/{proposal_id}/status",
                json={"status": status},
            )
            self.assertEqual(response.status_code, 200, msg=response.text)
            self.assertEqual(response.json()["proposal"]["status"], status)

        terminal = self.client.patch(
            f"/api/v1/proposals/{proposal_id}/status",
            json={"status": "Draft"},
        )
        self.assertEqual(terminal.status_code, 400)

    def test_delete_proposal_removes_record(self) -> None:
        from app.storage.proposals_store import save_proposal

        record = save_proposal(
            MOCK_PROPOSAL,
            input_requirements="Sample requirements",
        )

        delete_response = self.client.delete(f"/api/v1/proposals/{record['id']}")
        self.assertEqual(delete_response.status_code, 200)
        self.assertTrue(delete_response.json()["success"])

        detail_response = self.client.get(f"/api/v1/proposals/{record['id']}")
        self.assertEqual(detail_response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
