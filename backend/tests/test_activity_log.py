import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from services.activity_service import ActivityAction, list_activities
from tests.test_helpers import reset_test_database


class ActivityLogTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database()
        self.app = create_app()
        self.client = TestClient(self.app)

    def _login_admin(self) -> str:
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["accessToken"]

    def _create_engineer(self, admin_token: str) -> tuple[str, str]:
        create_response = self.client.post(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "fullName": "Activity Engineer",
                "email": "activity.engineer@prologic.com",
                "password": "Engineer@12345",
                "role": "PRESALES_ENGINEER",
            },
        )
        self.assertEqual(create_response.status_code, 200)

        login_response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "activity.engineer@prologic.com", "password": "Engineer@12345"},
        )
        self.assertEqual(login_response.status_code, 200)
        return login_response.json()["accessToken"], create_response.json()["user"]["id"]

    def test_login_is_recorded_in_activity_log(self) -> None:
        token = self._login_admin()
        response = self.client.get(
            "/api/v1/activity",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        actions = [item["action"] for item in body["data"]]
        self.assertIn(ActivityAction.LOGIN, actions)

    def test_engineer_cannot_access_activity_log(self) -> None:
        reset_test_database(auth_bypass=False)
        self.client = TestClient(create_app())

        admin_token = self._login_admin()
        engineer_token, _ = self._create_engineer(admin_token)

        response = self.client.get(
            "/api/v1/activity",
            headers={"Authorization": f"Bearer {engineer_token}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_activity_log_supports_pagination_and_filters(self) -> None:
        admin_token = self._login_admin()
        self.client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )

        items, total = list_activities(page=1, page_size=2, action=ActivityAction.LOGIN)
        self.assertGreaterEqual(total, 2)
        self.assertLessEqual(len(items), 2)
        self.assertTrue(all(item["action"] == ActivityAction.LOGIN for item in items))

        response = self.client.get(
            "/api/v1/activity",
            headers={"Authorization": f"Bearer {admin_token}"},
            params={"page": 1, "pageSize": 2, "action": ActivityAction.LOGIN},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["page"], 1)
        self.assertEqual(body["page_size"], 2)
        self.assertGreaterEqual(body["total"], 2)


if __name__ == "__main__":
    unittest.main()
