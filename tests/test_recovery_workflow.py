import os
import tempfile
import unittest

from app import create_app


class RecoveryWorkflowTestCase(unittest.TestCase):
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

    def _register_and_login(self):
        res = self.client.post(
            "/api/register",
            json={
                "username": "ops_lead",
                "email": "ops@example.com",
                "password": "securepassword123",
            },
        )
        self.assertEqual(res.status_code, 201)

    def test_agents_endpoint_lists_six_agents(self):
        res = self.client.get("/api/agents")
        self.assertEqual(res.status_code, 200)
        agents = res.get_json()["agents"]
        self.assertEqual(len(agents), 6)

    def test_protected_endpoints_require_auth(self):
        self.assertEqual(self.client.post("/api/recovery/analyze", json={"route": "NS-101"}).status_code, 401)
        self.assertEqual(self.client.get("/api/notifications").status_code, 401)
        self.assertEqual(self.client.post("/api/notifications/test", json={"route": "NS-101"}).status_code, 401)

    def test_full_six_agent_pipeline_and_test_mode_notifications(self):
        self._register_and_login()

        # Run 6-agent LangGraph pipeline in Test Mode
        res = self.client.post(
            "/api/recovery/analyze",
            json={
                "route": "NS-204",
                "incident_type": "mechanical",
                "delay_minutes": 195,
                "affected_passengers": 160,
                "test_mode": True,
                "notes": "Hydraulic sensor check required before departure.",
            },
        )
        self.assertEqual(res.status_code, 201)
        data = res.get_json()

        self.assertEqual(data["status"], "completed")
        self.assertTrue(data["test_mode"])
        self.assertEqual(len(data["agent_logs"]), 6)
        self.assertTrue(all(log["status"] == "completed" for log in data["agent_logs"]))

        self.assertEqual(data["problem_analysis"]["severity"], "critical")
        self.assertEqual(data["impact_assessment"]["care_tier"], "full_reaccommodation_and_care")
        self.assertGreaterEqual(len(data["recovery_suggestions"]), 2)
        self.assertGreaterEqual(len(data["alternative_solutions"]), 3)
        self.assertEqual(len(data["passenger_notifications"]), 3)
        self.assertTrue(
            all(
                n["test_mode"] is True and n["status"] == "test_simulated"
                for n in data["passenger_notifications"]
            )
        )

        # Verify persisted incidents
        incidents_res = self.client.get("/api/recovery/incidents")
        self.assertEqual(incidents_res.status_code, 200)
        self.assertEqual(len(incidents_res.get_json()["incidents"]), 1)

        # Send standalone test notification
        test_note = self.client.post(
            "/api/notifications/test",
            json={"route": "NS-204", "channel": "Push", "message": "Gate B12 update test"},
        )
        self.assertEqual(test_note.status_code, 201)
        self.assertTrue(test_note.get_json()["notification"]["test_mode"])

        # Verify notifications list
        notes_res = self.client.get("/api/notifications?test_only=true")
        self.assertEqual(notes_res.status_code, 200)
        self.assertEqual(len(notes_res.get_json()["notifications"]), 4)

        # Run a live-mode recovery and verify clearing test notifications preserves live ones
        live_res = self.client.post(
            "/api/recovery/analyze",
            json={
                "route": "NS-305",
                "incident_type": "delay",
                "delay_minutes": 35,
                "affected_passengers": 80,
                "test_mode": False,
            },
        )
        self.assertEqual(live_res.status_code, 201)
        self.assertFalse(live_res.get_json()["test_mode"])

        clear_res = self.client.delete("/api/notifications/test")
        self.assertEqual(clear_res.status_code, 200)
        self.assertEqual(clear_res.get_json()["deleted"], 4)

        remaining = self.client.get("/api/notifications").get_json()["notifications"]
        self.assertEqual(len(remaining), 3)
        self.assertTrue(all(n["status"] == "dispatched" and not n["test_mode"] for n in remaining))

    def test_pipeline_error_handling_on_missing_route(self):
        self._register_and_login()
        res = self.client.post(
            "/api/recovery/analyze",
            json={"incident_type": "delay", "delay_minutes": 45},
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("error", res.get_json())


if __name__ == "__main__":
    unittest.main()
