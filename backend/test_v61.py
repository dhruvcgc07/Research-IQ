"""Regression for sparse real-world search excerpts: useful, labeled coverage."""
import unittest
from unittest.mock import patch
import search
from evidence import normalize_research
from research_intelligence import verify_relationship


class CoverageRegression(unittest.TestCase):
    def test_reported_relationships_and_profile_reach_dashboard(self):
        def row(title, link, snippet, date=""):
            return {"title": title, "link": link, "snippet": snippet, "date": date}
        def fake(query):
            if query == "Google":
                return {"knowledgeGraph": {"title": "Google", "type": "Technology company",
                    "website": "https://www.google.com", "imageUrl": "https://example.com/google-logo.png",
                    "attributes": {"CEO": "Sundar Pichai", "Headquarters": "Mountain View, California"}},
                    "organic": [row("Google", "https://www.google.com", "Google is a technology company.")]}
            if '"Microsoft" company organization' in query:
                return {"knowledgeGraph": {"title": "Microsoft", "type": "Technology company", "website": "https://microsoft.com"}}
            if '"Cooley" company organization' in query:
                return {"organic": []}
            if "compet" in query.lower() or "rival" in query.lower():
                return {"organic": [
                    row("Google Cloud competition", "https://example.org/cloud", "Google competes with Microsoft in cloud computing."),
                    row("Google brand competitors", "https://example.com/brand", "Google's main competitors include Nestle, Comcast and Warner.")
                ]}
            if "partner" in query.lower() or "collaboration" in query.lower() or "announcement" in query.lower():
                return {"organic": [row("Cooley Collaborates With Google Cloud", "https://example.net/2026-cooley-google-cloud",
                    "Cooley collaborates with Google Cloud to develop AI software.", "2026-10-08")]}
            if "latest news" in query:
                return {"organic": [row("Google launches a new cloud feature", "https://example.net/google-news",
                    "Google announced a new cloud feature.", "2026-11-15")]}
            if "products" in query or "segments" in query:
                return {"organic": [row("Google products and services", "https://www.google.com/products",
                    "Search, online advertising and cloud computing.")]}
            return {"organic": [row("Google company profile", "https://example.org/google", "Google is an American technology company founded in 1998.")]}
        with patch.object(search, "SERPER_API_KEY", "test"), patch.object(search, "_cache", {}), patch.object(search, "google_search", side_effect=fake), patch("sec_data.SEC_USER_AGENT", ""):
            research = search.extract_info("Google")
        response = normalize_research({"company": {}}, "Google", research)
        self.assertEqual(response["ceo"], "Sundar Pichai")
        self.assertEqual(response["headquarters"], "Mountain View, California")
        self.assertEqual(response["company_logo"], "https://example.com/google-logo.png")
        self.assertTrue(response["business_segments"])
        self.assertTrue(response["recent_developments"])
        self.assertIn("Microsoft", [r["name"] for r in response["competitor_details"]])
        self.assertNotIn("Nestle", [r["name"] for r in response["competitor_details"]])
        self.assertIn("Cooley", [r["name"] for r in response["partner_details"]])
        self.assertEqual(response["partner_details"][0]["confidence"], "reported_single_source")

    def test_single_generic_competitor_list_is_rejected(self):
        source = {"id": "S1", "topic": "competitors", "title": "Google competitors", "url": "https://example.com/list",
                  "snippet": "Google's main competitors include Nestle in digital advertising."}
        self.assertIsNone(verify_relationship("Google", "Nestle", [source], ["Digital advertising"], "competitors", {"name": "Nestle"}, allow_reported=True))


if __name__ == "__main__":
    unittest.main()
