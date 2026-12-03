"""Flask integration smoke tests with isolated public evidence fixtures."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import flask  # noqa: F401
    from app import app
    import database
except ImportError:
    app = None


@unittest.skipIf(app is None, "Install backend requirements for Flask integration tests")
class ApiIntegrationTests(unittest.TestCase):
    def test_health_and_natural_research_with_followup(self):
        self.assertEqual(app.test_client().get("/api/health").status_code, 200)
        source={"id":"S1","topic":"overview","title":"Example company profile","url":"https://example.org/about","snippet":"Example provides cloud computing services."}
        evidence={"sources":[source],"errors":{},"cached":False,"research_version":6,"company_overview":{"text":source["snippet"],"source_url":source["url"],"source_id":"S1","evidence_quote":source["snippet"]},"profile_fields":{},"verified_relationships":{"competitors":[],"partners":[]}}
        with tempfile.TemporaryDirectory() as folder, patch.object(database,"DB_PATH",str(Path(folder)/"test.db")), patch("llm_enhanced.get_llm",return_value=None), patch("llm_enhanced.resolve_company",return_value={"name":"Example"}), patch("llm_enhanced.get_sec_financials",return_value={"status":"not_found"}), patch("llm_enhanced.extract_info",return_value=evidence):
            database.init_db(app)
            client=app.test_client()
            result=client.post("/api/chat",json={"prompt":"About Example","session_id":"integration-test"})
            self.assertEqual(result.status_code,200)
            data=result.get_json()
            self.assertEqual(data["company"]["name"],"Example",data)
            self.assertEqual(data["company"]["employees"],"N/A")
            result=client.post("/api/chat",json={"prompt":"What about its revenue?","session_id":"integration-test"})
            self.assertEqual(result.status_code,200)
            self.assertIn("No reliable public revenue",result.get_json()["chat_reply"])


if __name__=="__main__":
    unittest.main()
