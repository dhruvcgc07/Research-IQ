"""Regression against the actual Serper snippets and SEC behavior reported by Dhruv."""
import unittest
from unittest.mock import patch, Mock
from research_intelligence import profile_intelligence, candidate_pairs, verify_relationship
from sec_data import _filing_headcount, _headcount_from_annual_source
import search
from evidence import normalize_research


def row(i, topic, title, url, snippet):
    return {"id": str(i), "topic": topic, "title": title, "url": url, "snippet": snippet}


class LiveDiagnosticRegression(unittest.TestCase):
    def test_actual_search_query_and_issuer_aliases(self):
        calls = []
        def google(query):
            calls.append(query)
            if query == "Microsoft cloud computing competitors market share":
                return {"organic": [{"title":"Cloud Market Share Trends", "link":"https://www.srgresearch.com/articles/cloud-market-share-trends",
                    "snippet":"Amazon, Microsoft and Google together accounted for 63% of enterprise spending on cloud infrastructure services in Q3."}]}
            return {"organic": [{"title":"Microsoft company profile","link":"https://microsoft.com/about",
                                 "snippet":"Microsoft offers cloud computing and enterprise software."}]}
        tickers = {"0":{"title":"AMAZON COM INC","ticker":"AMZN","cik_str":1018724},
                   "1":{"title":"Alphabet Inc.","ticker":"GOOGL","cik_str":1652044}}
        with patch.object(search,"SERPER_API_KEY","test"), patch.object(search,"_cache",{}), patch.object(search,"google_search",side_effect=google), patch("sec_data.SEC_USER_AGENT","test@example.com"), patch("sec_data._get_json",return_value=tickers):
            data = search.extract_info("Microsoft")
        company = normalize_research({}, "Microsoft", data)
        self.assertIn("Microsoft cloud computing competitors market share",calls)
        self.assertTrue({"Amazon","Google"}.issubset({r["name"] for r in company["competitor_details"]}))

    def test_founding_actual_returned_snippets(self):
        sources = [
            row(1, "founding", "Microsoft", "https://en.wikipedia.org/wiki/Microsoft",
                "Founded in 1975 by Bill Gates and Paul Allen to market BASIC interpreters for the Altair 8800, Microsoft rose to dominate the PC operating system market with MS ..."),
            row(2, "founding", "Facts About Microsoft - Stories", "https://news.microsoft.com/facts-about-microsoft/",
                "Microsoft founded Jan. 1, 1979 Microsoft moves from Albuquerque, New Mexico to Bellevue, Washington June 25, 1981 Microsoft incorporates Aug. 12, 1981"),
            row(3, "founding", "History of Microsoft", "https://en.wikipedia.org/wiki/History_of_Microsoft",
                "Microsoft is a computer technology corporation founded on April 4, 1975, by Bill Gates and Paul Allen in Albuquerque, New Mexico, United States."),
            row(4, "founding", "Microsoft founded | April 4, 1975", "https://www.history.com/this-day-in-history/april-4/microsoft-founded",
                "On April 4, 1975, at a time when most Americans used typewriters, childhood friends Bill Gates and Paul Allen found Microsoft, a company ...")
        ]
        self.assertEqual(profile_intelligence("Microsoft", sources, "https://microsoft.com")["profile_fields"]["founded"]["value"], "1975")

    def test_actual_market_share_and_alternatives(self):
        sources = [
            row(1, "competitors", "Cloud Market Share Trends", "https://www.srgresearch.com/articles/cloud-market-share-trends-big-three-together-hold-63-while-oracle-and-the-neoclouds-inch-higher",
                "Amazon, Microsoft and Google together accounted for 63% of enterprise spending on cloud infrastructure services in Q3."),
            row(2, "competitors", "Top Microsoft Competitors & Alternatives 2026 | Gartner Peer Insights - AI Platforms for Data Science and Machine Learning",
                "https://www.gartner.com/reviews/market/ai-platforms-for-data-science-and-machine-learning/vendor/microsoft/alternatives",
                "Top Microsoft Alternatives · Amazon Web Services (AWS) · Google · IBM · Databricks · SAP · SAS · Alteryx · BigML."),
            row(3, "competitors", "Microsoft brand competitors", "https://example.com/brand", "Microsoft's main competitors include Nestle and Warner.")
        ]
        segments = ["Cloud computing", "Artificial intelligence"]
        candidates = candidate_pairs("Microsoft", sources, segments, "competitors")
        names = {c["name"] for c in candidates}
        self.assertIn("Amazon", names)
        self.assertIn("Google", names)
        self.assertIn("IBM", names)
        for name in ("Amazon", "Google", "IBM"):
            self.assertIsNotNone(verify_relationship("Microsoft", name, sources, segments, "competitors", {"name":name}, allow_reported=True), name)
        self.assertIsNone(verify_relationship("Microsoft", "Nestle", sources, segments, "competitors", {"name":"Nestle"}, allow_reported=True))

    def test_annual_report_is_not_lost_behind_other_filings(self):
        entries = [("8-K", "2026-11-01", f"0000000000-26-{i:06d}", "other.htm") for i in range(60)]
        entries += [("10-Q", "2026-09-30", "0000000000-26-000100", "q3.htm"),
                    ("10-K", "2026-06-30", "0001193125-26-323660", "msft-20260630.htm")]
        recent = dict(zip(("form","reportDate","accessionNumber","primaryDocument"), ([r[i] for r in entries] for i in range(4))))
        def fake_get(url, **kwargs):
            response = Mock()
            response.text = "<p>No workforce disclosure.</p>" if "q3.htm" in url else "<p>As of June 30, 2026, we employed approximately 223,000 people on a full-time basis, 121,000 in the U.S.</p>"
            return response
        with patch("sec_data.requests.get", side_effect=fake_get):
            result = _filing_headcount({"filings":{"recent":recent}}, {"title":"MICROSOFT CORP","cik_str":789019}, None)
            fallback = _headcount_from_annual_source("https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm", {"title":"MICROSOFT CORP"}, {"period_end":"2026-06-30","accession":"0001193125-26-323660"})
        self.assertEqual(result["count"], 223000)
        self.assertEqual(fallback["count"], 223000)


if __name__ == "__main__":
    unittest.main()
