"""Reported Microsoft failures: regression tests from actual source structures."""
import unittest
from unittest.mock import patch
import search
from evidence import normalize_research
from sec_data import filing_employee_count


class MicrosoftRegression(unittest.TestCase):
    def test_microsoft_headcount_filing_wording(self):
        html = "<p>As of June 30, 2026, we employed approximately 223,000 people on a full-time basis, 121,000 in the U.S. and 102,000 internationally.</p>"
        self.assertEqual(filing_employee_count(html, "MICROSOFT CORP", "2026-06-30"), 223000)
        self.assertIsNone(filing_employee_count(html, "MICROSOFT CORP", "2025-06-30"))
        self.assertIsNone(filing_employee_count("<p>As of June 30, 2026, our subsidiary employed 31,000 people on a full-time basis.</p>", "MICROSOFT CORP", "2026-06-30"))

    def test_shared_evidence_and_official_segments_populate_dashboard(self):
        def row(title, url, snippet, date=""):
            return {"title": title, "link": url, "snippet": snippet, "date": date}
        def fake(query):
            if query == "Microsoft":
                return {"knowledgeGraph": {"title": "Microsoft", "type": "Technology company", "website": "https://www.microsoft.com", "attributes": {"CEO": "Satya Nadella"}},
                        "organic": [row("Microsoft", "https://www.microsoft.com", "Microsoft creates technology products and services for businesses and consumers.")]}
            for name in ("IBM", "Salesforce", "Amazon", "Google"):
                if query == name or f'"{name}" company organization' in query:
                    return {"knowledgeGraph": {"title": name, "type": "Technology company"}}
            if "founding year" in query:
                return {"organic": [row("Facts About Microsoft", "https://news.microsoft.com/facts-about-microsoft/", "1975 | Microsoft founded. Microsoft incorporates in 1981.")]}
            if "latest news" in query:
                return {"organic": [
                    row("IBM and Microsoft announce a new AI agent platform designed for industry-specific transformation",
                        "https://news.microsoft.com/source/2026/11/10/ibm-and-microsoft-announce-a-new-ai-agent-platform-designed-for-industry-specific-transformation/",
                        "IBM and Microsoft introduced a joint enterprise AI platform.", "2026-11-10"),
                    row("Microsoft and Salesforce Announce Copilotforce, Bringing Trusted Customer Context and Action into Microsoft AI Experiences",
                        "https://news.microsoft.com/source/2026/11/17/microsoft-and-salesforce-announce-copilotforce-bringing-trusted-customer-context-and-action-into-microsoft-ai-experiences/",
                        "The companies announced new integrations between Salesforce and Microsoft products.", "2026-11-17")]}
            if "market share" in query:
                return {"organic": [row("Cloud market research", "https://www.srgresearch.com/articles/cloud-market",
                        "Major cloud providers Amazon, Microsoft and Google account for substantial market share in cloud infrastructure.")]}
            return {"organic": [row("Microsoft office address", "https://example.com/hq", "Microsoft is headquartered at One Microsoft Way, Redmond, Washington, United States.")]}
        sec = {"status": "ok", "issuer": "Microsoft Corporation", "financial_scope": "issuer_consolidated",
               "employees": {"count":223000, "period_end":"2026-06-30", "accession":"x", "approximate":True},
               "revenue_trend": [{"year":"2026","revenue":331839,"period_end":"2026-06-30","accession":"x","source_url":"https://sec.gov/msft"}],
               "segment_revenue": [{"name":"Intelligent Cloud","revenue":137791,"period_end":"2026-06-30","source_url":"https://sec.gov/msft"},
                                   {"name":"Productivity And Business Processes","revenue":139996,"period_end":"2026-06-30","source_url":"https://sec.gov/msft"}],
               "sources": [{"id":"SEC_FIN","url":"https://sec.gov/msft"},{"id":"SEC_PROFILE","url":"https://data.sec.gov/profile"}]}
        with patch.object(search, "SERPER_API_KEY", "test"), patch.object(search, "_cache", {}), patch.object(search, "google_search", side_effect=fake), patch("sec_data.SEC_USER_AGENT", ""):
            data = search.extract_info("Microsoft", sec)
        company = normalize_research({"company": {}}, "Microsoft", data, sec)
        self.assertEqual(company["employees"], "Approx. 223,000")
        self.assertEqual(company["founded"], "1975")
        self.assertNotIn("headquartered", company["company_overview"]["text"].lower())
        self.assertIn("Cloud computing", {r["name"] for r in company["business_segments"]})
        self.assertIn("Enterprise software", {r["name"] for r in company["business_segments"]})
        self.assertTrue({"IBM", "Salesforce"}.issubset({r["name"] for r in company["partner_details"]}))
        self.assertTrue({"Amazon", "Google"}.issubset({r["name"] for r in company["competitor_details"]}))


if __name__ == "__main__":
    unittest.main()
