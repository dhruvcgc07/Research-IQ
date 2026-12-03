"""Offline regression tests covering the observed Google failures and generalization."""
import unittest
from research_intelligence import (
    company_identity, discover_segments, verify_relationship, profile_intelligence,
    candidate_pairs, verified_numeric_fallback, product_owner_candidate,
)
from evidence import normalize_research
from sec_data import parse_financials, segment_revenue_from_filing


def src(i, topic, title, url, snippet, **kwargs):
    return {"id": f"S{i}", "topic": topic, "title": title, "url": url, "snippet": snippet, **kwargs}


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.profile = [
            src(1, "overview", "Google company overview", "https://example.org/google",
                "Google is a technology company that develops search, advertising, cloud computing and artificial intelligence."),
            src(2, "segments", "Google products", "https://example.net/google",
                "Google offers cloud services and online advertising."),
        ]
        self.segments = [r["name"] for r in discover_segments("Google", self.profile)]
        self.identity = {"name": "Microsoft", "kind": "SEC-listed issuer", "website": ""}

    def test_business_areas_from_evidence(self):
        self.assertIn("Cloud computing", self.segments)
        self.assertIn("Search engines", self.segments)
        self.assertIn("Digital advertising", self.segments)
        self.assertNotIn("Food and beverages", self.segments)
        bank = src(3, "overview", "Example Bank", "https://example.com/bank",
                   "Example Bank provides retail banking, lending services and digital payments.")
        self.assertIn("Banking", [r["name"] for r in discover_segments("Example Bank", [bank])])

    def test_nestle_and_azure_failure(self):
        generic = src(3, "competitors", "Google brand", "https://app.sensortower.com/brand/180-google",
                      "Google is a technology company that develops search, advertising, cloud computing ... Google's main competitors include Nestle, Comcast, ByteDance, and Warner ...")
        azure = src(4, "competitors", "Google competitors", "https://example.org/google",
                    "Azure competes with Google Cloud in cloud computing.")
        nestle_identity = {"name": "Nestle", "website": "https://nestle.com"}
        self.assertIsNone(verify_relationship("Google", "Nestle", [generic, azure], self.segments, "competitors", nestle_identity))
        self.assertIsNone(company_identity("Azure", {"knowledgeGraph": {"title": "Azure", "type": "Cloud computing service", "description": "Cloud computing service developed by Microsoft Corporation"}}))
        self.assertIsNone(verify_relationship("Google", "Azure", [azure], self.segments, "competitors", None))

    def test_valid_segment_competitor_needs_independent_support(self):
        a = src(3, "competitors", "Competition", "https://example.org/cloud", "Google competes with Microsoft in cloud computing.")
        b = src(4, "competitors", "Cloud rivals", "https://example.net/cloud", "Microsoft and Google compete in cloud infrastructure.")
        same = src(5, "competitors", "Cloud", "https://news.example.org/cloud", "Microsoft and Google compete in cloud infrastructure.")
        self.assertIsNone(verify_relationship("Google", "Microsoft", [a], self.segments, "competitors", self.identity))
        self.assertIsNone(verify_relationship("Google", "Microsoft", [a, same], self.segments, "competitors", self.identity))
        row = verify_relationship("Google", "Microsoft", [a, b], self.segments, "competitors", self.identity)
        self.assertEqual(row["segments"], ["Cloud computing"])
        self.assertEqual(len(row["evidence"]), 2)
        self.assertEqual(row["relationship_version"], 6)
        # Unvalidated LLM suggestions cannot enter the dashboard.
        data = {"research_version": 6, "sources": self.profile + [a, b], "business_segments": discover_segments("Google", self.profile),
                "verified_relationships": {"competitors": [row], "partners": []}}
        output = normalize_research({"company": {"competitor_details": [{"name": "Nestle"}]}}, "Google", data)
        self.assertEqual([r["name"] for r in output["competitor_details"]], ["Microsoft"])

    def test_product_is_mapped_only_with_explicit_ownership(self):
        raw = {"knowledgeGraph": {"title": "Microsoft Azure", "type": "Cloud computing service"}}
        owner_src = src(1, "identity", "Microsoft Azure", "https://example.com/azure", "Azure is a cloud computing platform developed by Microsoft.")
        owner = product_owner_candidate("Azure", raw, [owner_src])
        self.assertEqual(owner["owner"], "Microsoft")
        self.assertIsNone(product_owner_candidate("Azure", raw, [dict(owner_src, snippet="Azure and Microsoft were mentioned.")]))
        a = src(3, "competitors", "Cloud competition", "https://example.net/cloud", "Azure competes with Google Cloud in cloud computing.")
        b = src(4, "competitors", "Cloud market", "https://example.org/cloud", "Azure and Google Cloud compete in cloud infrastructure.")
        identity = {"name": "Microsoft", "website": "https://microsoft.com", "product": "Azure",
                    "ownership_evidence": {"source_id": "S1", "source_url": owner_src["url"], "evidence_quote": owner_src["snippet"]}}
        row = verify_relationship("Google", "Azure", [a, b], self.segments, "competitors", identity)
        self.assertEqual(row["name"], "Microsoft")
        self.assertEqual(row["product"], "Azure")

    def test_press_listing_not_accepted_as_announcement(self):
        listing = src(3, "partners", "Press Releases", "https://www.googlecloudpresscorner.com/press-releases?l=100",
                      "Cooley Collaborates With Google Cloud to Develop AI Agent for Complex Litigation.")
        primary = src(4, "partners", "Cooley collaboration", "https://cooley.com/news/cooley-google-cloud",
                      "Cooley collaborates with Google Cloud to develop AI legal software.", date="2026-10-08")
        identity = {"name": "Cooley", "website": "https://cooley.com"}
        self.assertIsNone(verify_relationship("Google", "Cooley", [listing], self.segments, "partners", identity))
        row = verify_relationship("Google", "Cooley", [primary], self.segments, "partners", identity)
        self.assertEqual(row["relationship_type"], "Technology collaboration")
        self.assertEqual(row["reported_date"], "2026-10-08")
        self.assertEqual(row["source_url"], primary["url"])

    def test_profile_does_not_take_other_company_ceo(self):
        rows = [src(1, "overview", "Google profile", "https://example.com/google",
                    "Google is a technology company that offers cloud computing. Other Corp's CEO is John Smith. Google was founded in 1998."),
                src(2, "overview", "Google leadership", "https://example.net/google",
                    "Sundar Pichai is the CEO of Google.")]
        result = profile_intelligence("Google", rows)
        self.assertEqual(result["profile_fields"]["ceo"]["value"], "Sundar Pichai")
        self.assertEqual(result["profile_fields"]["founded"]["value"], "1998")


class FinancialTests(unittest.TestCase):
    def test_numeric_claim_needs_corroboration_and_entity_scope(self):
        a = src(1, "revenue", "Example Corp annual report", "https://one.example.com/a",
                "Example Corp annual revenue in 2025 was US$2.5 billion.")
        b = src(2, "revenue", "Example Corp financials", "https://independent.example.net/b",
                "Example Corp reported annual revenue of US$2.5 billion in fiscal year 2025.")
        wrong = src(3, "revenue", "Example Corp overview", "https://other.example.org/c",
                    "Example Corp is a technology company. Other Corp annual revenue in 2025 was US$2.5 billion.")
        self.assertFalse(verified_numeric_fallback("Example Corp", [a, wrong])["revenue_trend"])
        self.assertEqual(verified_numeric_fallback("Example Corp", [a, b])["revenue_trend"][0]["revenue"], 2500)
        self.assertFalse(verified_numeric_fallback("Example Corp", [a])["revenue_trend"])
        self.assertEqual(verified_numeric_fallback("Example Corp", [a], "https://example.com")["revenue_trend"][0]["revenue"], 2500)
    def row(self, year, value):
        return {"start": f"{year}-01-01", "end": f"{year}-12-31", "filed": f"{year+1}-02-01",
                "form": "10-K", "val": value*1000000, "accn": str(year)}

    def test_disclosed_gap_backfilled_only_with_agreed_overlap(self):
        primary = [self.row(2021, 257637), self.row(2023, 307394), self.row(2024, 350018), self.row(2025, 402836)]
        secondary = [self.row(2022, 282836), self.row(2023, 307394)]
        facts = {"facts": {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": primary}},
            "Revenues": {"units": {"USD": secondary}},
        }}}
        issuer = {"title": "Alphabet Inc.", "cik_str": 1652044}
        result = parse_financials(facts, issuer)
        self.assertEqual([r["year"] for r in result["revenue_trend"]], ["2021", "2022", "2023", "2024", "2025"])
        self.assertEqual(result["revenue_trend"][1]["revenue"], 282836)
        secondary[-1]["val"] = 1
        self.assertNotIn("2022", [r["year"] for r in parse_financials(facts, issuer)["revenue_trend"]])

    def test_segment_xbrl_does_not_mix_geography_or_dates(self):
        def context(cid, member, axis="StatementBusinessSegmentsAxis", year=2025):
            return f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:segment><xbrldi:explicitMember dimension="us-gaap:{axis}">sample:{member}Member</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>{year}-01-01</xbrli:startDate><xbrli:endDate>{year}-12-31</xbrli:endDate></xbrli:period></xbrli:context>'
        def fact(cid, amount):
            return f'<ix:nonFraction name="us-gaap:Revenues" contextRef="{cid}" unitRef="usd" scale="6">{amount}</ix:nonFraction>'
        html = '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
        html += context("a", "GoogleServices") + context("b", "GoogleCloud") + context("c", "UnitedStates", "GeographicalAreasAxis") + context("d", "OldSegment", year=2024)
        html += fact("a", "342,721") + fact("b", "58,705") + fact("c", "100,000") + fact("d", "99")
        row = {"tag": "Revenues", "period_start": "2025-01-01", "period_end": "2025-12-31"}
        result = segment_revenue_from_filing(html, row, "https://www.sec.gov/report")
        self.assertEqual([(r["name"], r["revenue"]) for r in result], [("Google Services", 342721), ("Google Cloud", 58705)])


if __name__ == "__main__":
    unittest.main()
