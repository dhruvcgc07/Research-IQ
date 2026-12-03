"""Regression tests for the missing Microsoft fields and official financial ingestion."""
import unittest
from profile_data import extract_profile
from evidence import normalize_research
from sec_data import resolve_issuer, parse_financials, filing_employee_count


def source(sid, topic, title, url, snippet):
    return {"id": sid, "topic": topic, "title": title, "url": url, "snippet": snippet}


class ExtractionRegressionTests(unittest.TestCase):
    def test_user_microsoft_response(self):
        search = {"sources": [
            source("S1", "overview", "Microsoft", "https://www.linkedin.com/company/microsoft",
                   "Microsoft operates in 190 countries and is made up of approximately 228,000 passionate employees worldwide."),
            source("S6", "revenue", "Microsoft 2026 Annual Report", "https://www.microsoft.com/investor/reports/ar26/index.html",
                   "Fiscal year 2026 was another record year for the company. Revenue was $331.8 billion, up 18 percent year-over-year."),
        ]}
        # Reproduce user's missing fact_evidence without any AI-supplied values.
        company = normalize_research({"company": {"name": "Microsoft"}}, "Microsoft", search)
        self.assertEqual(company["employees"], "Approx. 228,000")
        self.assertEqual(company["revenue"], "$331.8 billion (FY 2026)")
        self.assertEqual(company["revenue_trend"][0]["revenue"], 331800)
        self.assertEqual(company["revenue_trend"][0]["currency"], "dollar_unspecified")
        self.assertEqual(len(company["sources"]), 2)

    def test_multiple_metrics_and_quarter_rejection(self):
        search = {"sources": [
            source("S1", "revenue", "Sample Corp 2025 annual report", "https://example.com/a",
                   "Sample Corp annual revenue was US$10 billion and net income was US$2 billion in fiscal year 2025."),
            source("S2", "revenue", "Sample Corp Q1 2025", "https://example.com/b",
                   "Sample Corp quarterly revenue was US$3 billion in 2025."),
            source("S3", "funding", "Sample Corp investment", "https://example.com/c",
                   "Sample Corp raised US$50 million in a 2024 funding round."),
        ]}
        profile = extract_profile("Sample Corp", search)
        self.assertEqual(profile["revenue_trend"][0]["revenue"], 10000)
        self.assertEqual(len(profile["revenue_trend"]), 1)
        self.assertEqual(profile["net_income_trend"][0]["net_income"], 2000)
        self.assertEqual(profile["funding_history"][0]["amount"], 50)

    def test_relationship_names_without_inventing_scores(self):
        research = {"sources": [
            source("S1", "competitors", "Sample Corp competitors", "https://example.com/a",
                   "Sample Corp competitors include Alpha Inc, Beta Corp, and Gamma Ltd."),
            source("S2", "partners", "Sample Corp partners", "https://example.com/b",
                   "Sample Corp partners include Delta Inc and Epsilon Corp."),
        ]}
        company = normalize_research({"company": {"name": "Sample Corp"}}, "Sample Corp", research)
        # Mere lists are no longer sufficient to create even a company dashboard.
        self.assertEqual(company, {})


class SECTests(unittest.TestCase):
    def test_google_wrong_snippet_cannot_override_parent_filing(self):
        search = {"sources": [source("S1", "employees", "Google", "https://example.com",
                                     "Google had 31,000 employees as of January 31, 2026.")]}
        proposed = {"company": {"fact_evidence": {"employees": {"value": "31,000", "source_id": "S1",
                    "evidence_quote": search["sources"][0]["snippet"]}}}}
        issuer = {"title": "Alphabet Inc.", "ticker": "GOOGL", "cik_str": 1652044}
        facts = {"facts": {"dei": {"EntityNumberOfEmployees": {"units": {"pure": [
            {"val": 190820, "form": "10-K", "end": "2025-12-31", "filed": "2026-02-05"},
            {"val": 204757, "form": "10-Q", "end": "2026-09-30", "filed": "2026-10-29"}
        ]}}}}}
        official = {"status": "ok", "financial_scope": "parent_company_consolidated", **parse_financials(facts, issuer)}
        result = normalize_research(proposed, "Google", search, official)
        self.assertEqual(result["employees"], "204,757 — Alphabet Inc. consolidated")
        self.assertEqual(result["fact_evidence"]["employees"]["period_end"], "2026-09-30")
        self.assertEqual(normalize_research(proposed, "Google", search)["employees"], "N/A")

    def test_filing_headcount_bound_to_period(self):
        html = "<p>As of September 30, 2026, we had <b>204,757</b> employees.</p>"
        self.assertEqual(filing_employee_count(html, "Alphabet Inc.", "2026-09-30"), 204757)
        self.assertIsNone(filing_employee_count(html, "Alphabet Inc.", "2026-01-31"))
        self.assertIsNone(filing_employee_count("<p>As of September 30, 2026, Google Cloud had 31,000 employees.</p>", "Alphabet Inc.", "2026-09-30"))

    def test_exact_resolution(self):
        mapping = {"0": {"title": "MICROSOFT CORP", "ticker": "MSFT", "cik_str": 789019}}
        self.assertEqual(resolve_issuer("Microsoft", mapping)["ticker"], "MSFT")
        self.assertEqual(resolve_issuer("MSFT", mapping)["cik_str"], 789019)
        self.assertIsNone(resolve_issuer("Micro", mapping))

    def test_full_year_restated_usd_figures(self):
        def row(start, end, val, form="10-K", filed="2026-07-29"):
            return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "accn": "sample"}
        rev = [
            row("2024-07-01", "2025-06-30", 10000000000, filed="2025-08-01"),
            row("2024-07-01", "2025-06-30", 11000000000),
            row("2025-07-01", "2026-06-30", 15000000000),
            row("2025-07-01", "2025-09-30", 2000000000, "10-Q"),
            row("2025-07-01", "2025-09-30", 2000000000),
        ]
        data = {"facts": {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": rev}},
            "NetIncomeLoss": {"units": {"USD": [row("2025-07-01", "2026-06-30", 3000000000)]}},
        }}}
        official = {"status": "ok", **parse_financials(data, {"title": "TEST CORP", "ticker": "TEST", "cik_str": 123}, {"sicDescription": "Software"})}
        self.assertEqual([r["revenue"] for r in official["revenue_trend"]], [11000, 15000])
        company = normalize_research({"company": {}}, "Test Corp", {"sources": []}, official)
        self.assertEqual(company["financial_source"], "sec_edgar")
        self.assertEqual(company["net_income_trend"][0]["net_income"], 3000)
        self.assertAlmostEqual(company["revenue_growth"], 36.36)
        self.assertEqual(company["industry"], "Software")


if __name__ == "__main__":
    unittest.main()
