import os
import tempfile
import unittest

from app import create_app


class AuthApiTestCase(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.db_path,
                "SECRET_KEY": "test-secret-key",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_frontend_and_health(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Nasson", res.data)

        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json(), {"status": "ok"})

    def test_register_login_me_logout_flow(self):
        # Register
        reg = self.client.post(
            "/api/register",
            json={
                "username": "alice_01",
                "email": "Alice@Example.com",
                "password": "strongpassword123",
            },
        )
        self.assertEqual(reg.status_code, 201)
        reg_data = reg.get_json()
        self.assertEqual(reg_data["user"]["username"], "alice_01")
        self.assertEqual(reg_data["user"]["email"], "alice@example.com")
        self.assertNotIn("password_hash", reg_data["user"])

        # Duplicate registration fails with 409
        dup = self.client.post(
            "/api/register",
            json={
                "username": "alice_01",
                "email": "other@example.com",
                "password": "strongpassword123",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # /api/me works while logged in
        me = self.client.get("/api/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.get_json()["user"]["username"], "alice_01")

        # Logout
        logout = self.client.post("/api/logout")
        self.assertEqual(logout.status_code, 200)

        # /api/me fails after logout
        me_after = self.client.get("/api/me")
        self.assertEqual(me_after.status_code, 401)

        # Wrong password fails with 401
        bad_login = self.client.post(
            "/api/login",
            json={"identifier": "alice@example.com", "password": "wrongpassword"},
        )
        self.assertEqual(bad_login.status_code, 401)

        # Login with username succeeds
        good_login = self.client.post(
            "/api/login",
            json={"identifier": "alice_01", "password": "strongpassword123"},
        )
        self.assertEqual(good_login.status_code, 200)
        self.assertEqual(good_login.get_json()["user"]["email"], "alice@example.com")

    def test_validation_and_error_handling(self):
        bad_json = self.client.post(
            "/api/register",
            data="not-json",
            content_type="application/json",
        )
        self.assertEqual(bad_json.status_code, 400)

        short_pw = self.client.post(
            "/api/register",
            json={"username": "bob", "email": "bob@example.com", "password": "123"},
        )
        self.assertEqual(short_pw.status_code, 400)

        not_found = self.client.get("/api/nonexistent")
        self.assertEqual(not_found.status_code, 404)
        self.assertIn("error", not_found.get_json())


if __name__ == "__main__":
    unittest.main()
