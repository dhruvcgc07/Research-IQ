"""Regression fixtures for the final release; no provider keys or network required."""
import unittest
from unittest.mock import patch
from research_intelligence import company_identity, market_participants, joint_announcement_names, profile_intelligence, verified_numeric_fallback, product_owner_candidate
from input_validator import InputValidator
from company_resolution import resolve_company
from research_snapshot import merge_snapshot


class FinalReleaseTests(unittest.TestCase):
    def test_imperative_is_not_a_company(self):
        text = "Discover the top 10 search engines in 2025 ranked by market share, Bing hybrid DuckDuckGo like TikTok, Perplexity, or ChatGPT. Google"
        self.assertNotIn("Discover", market_participants("Google", text))
        self.assertIsNone(company_identity("Discover", {"knowledgeGraph": {"title":"Discover Financial Services", "type":"Financial services company"}}))

    def test_joint_announcement_with_division(self):
        self.assertEqual(joint_announcement_names("Google", "CVS Health and Google Cloud announce new strategic partnership"), ["CVS Health"])
        self.assertEqual(joint_announcement_names("Example", "Example Cloud and Partner Inc announce strategic alliance"), ["Partner Inc"])

    def test_complete_profile_beats_truncated_marketing_snippet(self):
        rows = [{"id":"S1","topic":"overview","title":"Example company","url":"https://example.com/","snippet":"Example provides cloud computing and enterprise software for many industries across the"},
                {"id":"S2","topic":"overview","title":"Example company profile","url":"https://publisher.example.org/profile","snippet":"Example provides enterprise software and cloud computing services."}]
        self.assertEqual(profile_intelligence("Example", rows)["company_overview"]["text"], rows[1]["snippet"])

    def test_partial_profile_is_not_rendered_as_complete(self):
        rows = [{"id":"S1","topic":"overview","title":"Example company","url":"https://example.com/","snippet":"Example provides cloud computing and enterprise software to corporate clients and…"}]
        self.assertIsNone(profile_intelligence("Example", rows)["company_overview"])

    def test_non_sec_currency_preserved(self):
        rows = [{"id":"S1","topic":"revenue","url":"https://example.in/annual","title":"Example annual report FY 2025","snippet":"Example reported annual revenue of INR 2,500 crore in FY 2025."}]
        output = verified_numeric_fallback("Example", rows, "https://example.in")
        self.assertEqual(output["revenue_trend"][0]["currency"], "INR")
        self.assertEqual(output["revenue_trend"][0]["revenue"], 25000)

    def test_search_product_resolves_to_evidenced_owner(self):
        raw={"knowledgeGraph":{"title":"Example Search", "type":"Search engine"}}
        rows=[{"title":"Example Search", "url":"https://example.org/search", "snippet":"Example Search is a search engine developed by Example Corp."}]
        self.assertEqual(product_owner_candidate("Example Search", raw, rows)["owner"], "Example Corp")

    def test_context_commands_are_not_company_names(self):
        v=InputValidator()
        self.assertIsNone(v.extract_company_name_from_prompt("summarize"))
        self.assertIsNone(v.extract_company_name_from_prompt("refresh report"))
        self.assertEqual(v.extract_company_name_from_prompt("Research Tata Motors partnerships"), "Tata Motors")
        self.assertEqual(v.extract_company_name_from_prompt("Research Example CEO"), "Example")
        self.assertEqual(v.extract_company_name_from_prompt("When was Example founded?"), "Example")
        self.assertEqual(v.extract_company_name_from_prompt("Who is the CEO of Example?"), "Example")

    def test_company_suffix_without_sec_match(self):
        with patch("company_resolution.SEC_USER_AGENT", ""), patch("company_resolution.google_search", return_value={"knowledgeGraph":{"title":"Example", "type":"Company"}}):
            self.assertEqual(resolve_company("Example company")["name"], "Example")

    def test_profile_is_retained_with_original_evidence(self):
        prior={"name":"Example","company_overview":{"text":"Example provides software.","source_url":"https://example.org/about","source_id":"S1"},"sources":[{"id":"S1","url":"https://example.org/about","snippet":"Example provides software."}],"snapshot_at":"2025-12-01"}
        result=merge_snapshot({"name":"Example","company_overview":None},prior,now="2025-12-02")
        self.assertEqual(result["company_overview"]["text"],"Example provides software.")
        self.assertEqual(result["retained_fields"]["company_overview"],"2025-12-01")
        self.assertEqual(result["sources"][0]["id"],result["company_overview"]["source_id"])


if __name__=="__main__":
    unittest.main()
