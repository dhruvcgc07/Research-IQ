import os
import unittest
from unittest.mock import patch
from flask import Flask
from deployment_guard import install_demo_guard


class DemoGuardTests(unittest.TestCase):
    def create_app(self, **settings):
        app = Flask(__name__)
        app.add_url_rule("/api/health", "health", lambda: {"ok": True})
        app.add_url_rule("/api/chat", "chat", lambda: {"reply": "ok"}, methods=["POST"])
        app.add_url_rule("/api/account/example", "account", lambda: {"ok": True})
        with patch.dict(os.environ, {"DEPLOYMENT_MODE": "1", "DEMO_ACCESS_CODE": "test-code",
                                     "DEMO_REQUEST_LIMIT": "2", "ALLOW_PUBLIC_DEMO": "0", **settings}):
            install_demo_guard(app)
        return app

    def test_demo_code_budget_and_health(self):
        client = self.create_app().test_client()
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.post("/api/chat").status_code, 401)
        headers = {"X-ResearchIQ-Demo-Code": "test-code"}
        self.assertEqual(client.post("/api/chat", headers=headers).status_code, 200)
        self.assertEqual(client.post("/api/chat", headers=headers).status_code, 200)
        self.assertEqual(client.post("/api/chat", headers=headers).status_code, 429)
        self.assertEqual(client.get("/api/health").status_code, 200)
        self.assertEqual(client.get("/api/account/example", headers=headers).status_code, 404)

    def test_local_and_explicit_public_mode(self):
        local = self.create_app(DEPLOYMENT_MODE="0").test_client()
        self.assertEqual(local.post("/api/chat").status_code, 200)
        self.assertEqual(local.get("/api/account/example").status_code, 200)
        public = self.create_app(DEMO_ACCESS_CODE="", ALLOW_PUBLIC_DEMO="1").test_client()
        self.assertEqual(public.post("/api/chat").status_code, 200)

    def test_hosted_requires_explicit_access_choice(self):
        with self.assertRaises(RuntimeError):
            self.create_app(DEMO_ACCESS_CODE="")
