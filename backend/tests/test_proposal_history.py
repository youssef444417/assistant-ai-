import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.proposals_store import save_proposal
from tests.test_helpers import reset_test_database

MOCK_PROPOSAL = {
    "title": "Branch Security Upgrade",
    "client": "Beta Corp",
    "executive_summary": "Security upgrade.",
    "client_requirements": "Firewall and VPN.",
    "proposed_solution": "NGFW deployment.",
    "network_architecture": "Segmented LAN.",
    "recommended_hardware": [],
    "technical_recommendations": {"equipment": [], "recommendation_rationale": "", "alternatives": []},
    "presales_analysis": {"employees": 80, "branches": 1},
    "project_classification": "Medium",
    "sizing_confidence": "MEDIUM",
}


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class ProposalHistoryAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database(auth_bypass=False)
        self.app = create_app()
        self.client = TestClient(self.app)

        admin_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.admin_token = admin_login.json()["accessToken"]

        create_engineer = self.client.post(
            "/api/v1/auth/users",
            headers=_auth_headers(self.admin_token),
            json={
                "fullName": "History Engineer",
                "email": "history@prologic.com",
                "password": "Engineer@12345",
                "role": "PRESALES_ENGINEER",
            },
        )
        self.assertEqual(create_engineer.status_code, 200)

        engineer_login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "history@prologic.com", "password": "Engineer@12345"},
        )
        self.engineer_token = engineer_login.json()["accessToken"]
        self.engineer_id = engineer_login.json()["user"]["id"]

    def test_engineer_sees_only_own_proposals(self) -> None:
        own = save_proposal(MOCK_PROPOSAL, created_by=self.engineer_id)
        save_proposal({**MOCK_PROPOSAL, "title": "Admin Proposal"}, created_by="other-user")

        response = self.client.get(
            "/api/v1/proposals",
            headers=_auth_headers(self.engineer_token),
        )
        self.assertEqual(response.status_code, 200)
        proposals = response.json()["data"]
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0]["id"], own["id"])

    def test_admin_can_list_all_proposals(self) -> None:
        save_proposal(MOCK_PROPOSAL, created_by=self.engineer_id)
        save_proposal({**MOCK_PROPOSAL, "title": "Second Proposal"}, created_by="other-user")

        response = self.client.get(
            "/api/v1/proposals?scope=all",
            headers=_auth_headers(self.admin_token),
        )
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json()["data"]), 2)

    def test_engineer_can_delete_own_proposal(self) -> None:
        record = save_proposal(MOCK_PROPOSAL, created_by=self.engineer_id)
        response = self.client.delete(
            f"/api/v1/proposals/{record['id']}",
            headers=_auth_headers(self.engineer_token),
        )
        self.assertEqual(response.status_code, 200)

    def test_engineer_cannot_delete_other_proposal(self) -> None:
        record = save_proposal(MOCK_PROPOSAL, created_by="other-user")
        response = self.client.delete(
            f"/api/v1/proposals/{record['id']}",
            headers=_auth_headers(self.engineer_token),
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
