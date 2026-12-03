import unittest
from unittest.mock import patch

from model_fallback import ModelFallback
from research_snapshot import merge_snapshot
from evidence import normalize_research


class FallbackTests(unittest.TestCase):
    def test_recovery_on_same_model(self):
        class Model:
            calls = 0
            def __init__(self, name):
                self.name = name
            def invoke(self, messages):
                Model.calls += 1
                if Model.calls == 1:
                    raise RuntimeError("503 UNAVAILABLE")
                return self.name
        with patch("model_fallback.time.sleep") as pause:
            self.assertEqual(ModelFallback(["primary", "fallback"], Model).invoke([]), "primary")
            pause.assert_called_once_with(1)

    def test_503_switches_model(self):
        calls = []
        class Model:
            def __init__(self, name):
                self.name = name
            def invoke(self, messages):
                calls.append(self.name)
                if self.name == "primary":
                    raise RuntimeError("503 UNAVAILABLE")
                return "ok"
        llm = ModelFallback(["primary", "fallback"], Model)
        with patch("model_fallback.time.sleep"):
            self.assertEqual(llm.invoke([]), "ok")
        self.assertEqual(calls, ["primary", "primary", "fallback"])
        self.assertEqual(llm.used_model, "fallback")

    def test_auth_failure_not_retried(self):
        class Model:
            def __init__(self, name):
                if name != "primary":
                    raise AssertionError("Must not fall back")
            def invoke(self, messages):
                raise RuntimeError("401 UNAUTHORIZED")
        with self.assertRaises(RuntimeError):
            ModelFallback(["primary", "fallback"], Model).invoke([])


class SnapshotTests(unittest.TestCase):
    def test_keeps_cited_employees_and_original_date(self):
        prior = {"name": "Example", "employees": "100", "gtm_strategy": "AI analysis",
                 "field_observed_at": {"employees": "2026-11-28T00:00:00+00:00", "gtm_strategy": "2026-11-28T00:00:00+00:00"},
                 "fact_evidence": {"employees": {"source_id": "S1", "source_url": "https://example.com", "kind": "official_filing", "headcount_version": 2, "period_end": "2025-12-31"}},
                 "sources": [{"id": "S1", "url": "https://example.com", "snippet": "100 employees"}]}
        fresh = {"name": "Example", "employees": "N/A", "gtm_strategy": "N/A"}
        merged = merge_snapshot(fresh, prior, allow_strategy=True)
        self.assertEqual(merged["employees"], "100")
        self.assertEqual(merged["gtm_strategy"], "AI analysis")
        self.assertEqual(merged["retained_fields"]["employees"], prior["field_observed_at"]["employees"])
        self.assertTrue(merged["fact_evidence"]["employees"]["source_id"].startswith("CACHE_"))
        self.assertEqual(merge_snapshot(fresh, prior)["gtm_strategy"], "N/A")
        self.assertEqual(merge_snapshot({"employees": "200", "fact_evidence": {"employees": {"kind": "official_filing", "period_end": "2026-09-30"}}}, prior)["employees"], "200")

    def test_old_unverified_count_does_not_return(self):
        prior = {"employees": "31,000", "fact_evidence": {"employees": {"source_url": "https://example.com"}}}
        self.assertEqual(merge_snapshot({"employees": "N/A"}, prior)["employees"], "N/A")

    def test_parent_scope_is_labeled(self):
        official = {"status": "ok", "financial_scope": "parent_company_consolidated",
                    "issuer": "Alphabet Inc.", "ticker": "GOOGL", "cik": "123",
                    "employees": {"count": 500, "period_end": "2025-12-31", "accession": "x"},
                    "revenue_trend": [{"year": "2025", "revenue": 1234, "period_end": "2025-12-31",
                                       "source_url": "https://example.com", "accession": "x"}],
                    "sources": [{"id": "SEC_FIN", "url": "https://example.com"}, {"id": "SEC_PROFILE", "url": "https://example.com/profile"}]}
        row = normalize_research({"company": {}}, "Google", {"sources": []}, official)
        self.assertIn("Alphabet Inc. consolidated", row["revenue"])
        self.assertIn("Alphabet Inc. consolidated", row["employees"])
        self.assertEqual(row["financial_scope"], "parent_company_consolidated")


if __name__ == "__main__":
    unittest.main()
