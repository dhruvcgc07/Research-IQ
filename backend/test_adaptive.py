import unittest
from adaptive_insights import build_insights
from evidence import normalize_research
from sec_data import filing_employee_count
from research_intelligence import profile_intelligence


class AdaptiveTests(unittest.TestCase):
    def test_calculations_same_period(self):
        data = {"name":"Example", "revenue_trend":[
            {"year":"2024","revenue":100,"currency":"USD","period_start":"2024-01-01","period_end":"2024-12-31","source_id":"SEC_FIN"},
            {"year":"2025","revenue":120,"currency":"USD","period_start":"2025-01-01","period_end":"2025-12-31","source_id":"SEC_FIN"}],
            "net_income_trend":[{"year":"2025","net_income":24,"currency":"USD","period_start":"2025-01-01","period_end":"2025-12-31","source_id":"SEC_FIN"}]}
        result = build_insights(data)
        self.assertEqual(result["calculated_metrics"]["revenue_growth"]["value"],20.0)
        self.assertEqual(result["calculated_metrics"]["net_margin"]["value"],20.0)
        self.assertEqual(result["analysis_kind"],"evidence_summary")
        data["net_income_trend"][0]["currency"]="EUR"
        self.assertNotIn("net_margin",build_insights(data)["calculated_metrics"])

    def test_different_headcount_language(self):
        html = "<p>As of December 31, 2025, our employee headcount worldwide was 134,785.</p>"
        self.assertEqual(filing_employee_count(html,"Example Inc.","2025-12-31"),134785)
        self.assertIsNone(filing_employee_count(html,"Example Inc.","2024-12-31"))

    def test_career_boilerplate_not_overview(self):
        rows=[{"id":"S1","topic":"overview","title":"Example jobs","url":"https://example.com/jobs","snippet":"Example is proud to be an equal opportunity and affirmative action employer."},
              {"id":"S2","topic":"overview","title":"Example overview","url":"https://example.net/profile","snippet":"Example manufactures electric vehicles and energy storage systems for consumers."}]
        self.assertIn("electric vehicles",profile_intelligence("Example",rows,"https://example.com")["company_overview"]["text"])

    def test_semantic_quote_required(self):
        sources={"research_version":6,"sources":[{"id":"S1","topic":"leadership","title":"Example leadership","url":"https://example.com/leadership","snippet":"Jane Doe holds the role of chief executive officer at Example."}],"company_overview":{"text":"Example makes tools.","source_id":"S1","source_url":"https://example.com/leadership"}}
        proposed={"company":{"fact_evidence":{"ceo":{"value":"Jane Doe","source_id":"S1","evidence_quote":"Jane Doe holds the role of chief executive officer at Example."}}}}
        self.assertEqual(normalize_research(proposed,"Example",sources)["ceo"],"Jane Doe")
        proposed["company"]["fact_evidence"]["ceo"]["value"]="Wrong Person"
        self.assertEqual(normalize_research(proposed,"Example",sources)["ceo"],"N/A")


if __name__ == "__main__":
    unittest.main()
