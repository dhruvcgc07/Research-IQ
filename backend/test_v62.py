"""Regression using market-research language, not artificial 'competes with' text."""
import unittest
from unittest.mock import patch
import search
from evidence import normalize_research


class MarketEvidenceTests(unittest.TestCase):
    def test_market_comparison_reaches_dashboard(self):
        def row(title, url, snippet):
            return {"title": title, "link": url, "snippet": snippet}
        def fake(query):
            if query == "Google":
                return {"knowledgeGraph": {"title": "Google", "type": "Technology company", "website": "https://google.com"},
                        "organic": [row("Google", "https://google.com", "Google is a technology company.")]}
            for name in ["Amazon", "Microsoft", "Meta"]:
                if query == name or f'"{name}" company organization' in query:
                    return {"knowledgeGraph": {"title": name, "type": "Technology company", "website": f"https://{name.lower()}.com"}}
            if "market share" in query:
                return {"organic": [
                    row("Cloud market research", "https://www.srgresearch.com/articles/q2-cloud-market-passes-143-billion-highest-growth-rate-in-eight-years",
                        "Major cloud providers Amazon, Microsoft and Google account for substantial market share in cloud infrastructure."),
                    row("Digital advertising market", "https://www.emarketer.com/press-releases/meta-to-surpass-google-in-digital-ad-revenues-for-first-time-ever/",
                        "Google, Meta and Amazon are major participants in worldwide digital ad spending."),
                    row("Google competitors", "https://example.com/brand", "Google's main competitors include Nestle and Warner.")
                ]}
            if "products" in query or "segments" in query:
                return {"organic": [row("Google products and services", "https://google.com/products", "Google offers cloud computing and digital advertising.")]}
            return {"organic": [row("Google overview", "https://example.org/google", "Google is a technology company.")]}
        with patch.object(search, "SERPER_API_KEY", "test"), patch.object(search, "_cache", {}), patch.object(search, "google_search", side_effect=fake), patch("sec_data.SEC_USER_AGENT", ""):
            data = search.extract_info("Google")
        result = normalize_research({"company": {}}, "Google", data)
        names = {r["name"] for r in result["competitor_details"]}
        self.assertTrue({"Amazon", "Microsoft", "Meta"}.issubset(names), names)
        self.assertNotIn("Nestle", names)
        self.assertTrue(all(r["segments"] for r in result["competitor_details"]))


if __name__ == "__main__":
    unittest.main()
