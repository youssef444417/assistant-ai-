import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.storage.proposals_store import clear_proposals
from db.seed import seed_admin_user
from services.user_service import clear_users
from tests.test_helpers import disable_auth_bypass_for_tests, reset_test_database


class AuthTests(unittest.TestCase):
    def setUp(self) -> None:
        reset_test_database(auth_bypass=False)
        self.app = create_app()
        self.client = TestClient(self.app)

    def test_login_with_default_admin(self) -> None:
        response = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertTrue(body["accessToken"])
        self.assertEqual(body["user"]["role"], "ADMIN")
        self.assertEqual(body["user"]["fullName"], "System Administrator")

    def test_admin_can_access_user_management_api(self) -> None:
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        token = login.json()["accessToken"]
        response = self.client.get(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertGreaterEqual(len(response.json()["users"]), 1)

    def test_me_requires_authentication(self) -> None:
        response = self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 401)

    def test_register_presales_engineer(self) -> None:
        response = self.client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "Presales User",
                "email": "presales@prologic.tn",
                "password": "Presales@2026",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["role"], "PRESALES_ENGINEER")

    def test_admin_can_create_user(self) -> None:
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        token = login.json()["accessToken"]
        response = self.client.post(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "fullName": "Presales Engineer Test",
                "email": "engineer@prologic.com",
                "password": "Engineer@12345",
                "role": "PRESALES_ENGINEER",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["user"]["email"], "engineer@prologic.com")
        self.assertEqual(body["user"]["role"], "PRESALES_ENGINEER")

    def test_admin_create_user_rejects_duplicate_email(self) -> None:
        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": "admin@prologic.com", "password": "Admin@12345"},
        )
        token = login.json()["accessToken"]
        payload = {
            "fullName": "Duplicate User",
            "email": "duplicate@prologic.com",
            "password": "Engineer@12345",
            "role": "PRESALES_ENGINEER",
        }
        first = self.client.post(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        second = self.client.post(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)
        self.assertIn("already exists", second.json()["error"]["message"].lower())

    def test_non_admin_cannot_create_user(self) -> None:
        register = self.client.post(
            "/api/v1/auth/register",
            json={
                "fullName": "Regular User",
                "email": "regular@prologic.com",
                "password": "Regular@12345",
            },
        )
        token = register.json()["accessToken"]
        response = self.client.post(
            "/api/v1/auth/users",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "fullName": "Blocked User",
                "email": "blocked@prologic.com",
                "password": "Blocked@12345",
                "role": "PRESALES_ENGINEER",
            },
        )
        self.assertEqual(response.status_code, 403)


class AdminSeedTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_proposals()
        clear_users()
        disable_auth_bypass_for_tests()

    def test_seed_is_idempotent(self) -> None:
        first = seed_admin_user()
        second = seed_admin_user()
        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(first.email, "admin@prologic.com")
        self.assertIn("already exists", second.message.lower())

    def test_admin_password_is_hashed(self) -> None:
        from db.session import SessionLocal
        from services.user_service import get_user_by_email

        seed_admin_user()
        with SessionLocal() as session:
            user = get_user_by_email(session, "admin@prologic.com")
            assert user is not None
            self.assertNotEqual(user.password_hash, "Admin@12345")
            self.assertTrue(user.password_hash.startswith("$2"))


if __name__ == "__main__":
    unittest.main()
