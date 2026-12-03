"""Offline regression cases for the conversational and relationship upgrade."""
import unittest
from unittest.mock import patch
from input_validator import InputValidator
from company_resolution import resolve_company
from profile_data import relationship_details
from evidence import normalize_research
from research_snapshot import merge_snapshot


class ConversationalTests(unittest.TestCase):
    def test_natural_queries(self):
        parser = InputValidator()
        for message, expected in [
            ("about google", "google"), ("Search Googel", "Googel"),
            ("tell me about NVIDIA", "NVIDIA"), ("tata motors", "tata motors"),
            ("Can you research Apple?", "Apple"), ("What is Google?", "Google"),
            ("How many people work at Google?", "Google"),
            ("What is the revenue of Microsoft?", "Microsoft"),
            ("Who are Google's competitors?", "Google"),
            ("What about Google's revenue?", "Google"),
        ]:
            with self.subTest(message=message):
                self.assertTrue(parser.validate_prompt(message)[0])
                self.assertEqual(parser.extract_company_name_from_prompt(message), expected)

    def test_typo_resolution(self):
        with patch("company_resolution.SEC_USER_AGENT", ""), patch("company_resolution.google_search", return_value={"knowledgeGraph": {"title": "Google"}, "organic": []}):
            self.assertEqual(resolve_company("Googel")["name"], "Google")
        with patch("company_resolution.SEC_USER_AGENT", ""), patch("company_resolution.google_search", return_value={"knowledgeGraph": {"title": "Microsoft"}}):
            self.assertEqual(resolve_company("Microsft")["name"], "Microsoft")
        with patch("company_resolution.SEC_USER_AGENT", ""), patch("company_resolution.google_search", return_value={"knowledgeGraph": {"title": "Google"}}):
            self.assertEqual(resolve_company("Unrelatedxyz")["name"], "Unrelatedxyz")

    def test_missing_company_no_fake_dashboard(self):
        self.assertEqual(normalize_research({"company": {"gtm_strategy": "Invented strategy"}}, "Unknown", {"sources": []}), {})

    def test_no_false_competitors_or_internal_partners(self):
        search = {"sources": [
            {"id": "S1", "title": "Google vs others", "url": "https://example.com/a", "topic": "competitors",
             "snippet": "Google's main competitors include Microsoft, Amazon, OpenAI. Using Nestle as an example elsewhere."},
            {"id": "S2", "title": "Google Cloud partners", "url": "https://example.com/b", "topic": "partners",
             "snippet": "Google Cloud partners with Merck to support research. Google partners with Google Cloud."},
            {"id": "S3", "title": "Google partnership", "url": "https://example.com/c", "topic": "partners",
             "snippet": "Google partners with Salesforce and SAP for enterprise technology."},
        ]}
        proposed = {"company": {"competitor_details": [{"name": "Nestle", "source_id": "S1", "evidence_quote": search["sources"][0]["snippet"]}]}}
        self.assertEqual([r["name"] for r in relationship_details(proposed, "Google", search, "competitor_details")], ["Microsoft", "Amazon", "OpenAI"])
        self.assertEqual([r["name"] for r in relationship_details({}, "Google", search, "partner_details")], ["Merck", "Salesforce", "SAP"])

    def test_old_relationship_lists_are_not_restored(self):
        prior = {"competitor_details": [{"name": "Using", "source_url": "https://example.com"}]}
        self.assertEqual(merge_snapshot({"competitor_details": []}, prior)["competitor_details"], [])


if __name__ == "__main__":
    unittest.main()
