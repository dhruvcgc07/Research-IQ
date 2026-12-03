import json
import threading
import unittest
from unittest.mock import patch

from input_validator import InputValidator
from evidence import normalize_research, parse_json_response, source_note, excerpt_summary


SOURCES = {"sources": [
    {"id": "S1", "topic": "revenue", "title": "Example Corp annual report",
     "url": "https://example.com/report", "snippet": "Example Corp annual revenue in 2025 was US$2.5 billion."},
    {"id": "S2", "topic": "funding", "title": "Example Corp funding",
     "url": "https://example.com/funding", "snippet": "Example Corp raised US$50 million in a 2023 funding round."},
    {"id": "S3", "topic": "overview", "title": "Example Corp about",
     "url": "https://example.com/about", "snippet": "Example Corp has 2,000 employees in the software industry."},
], "errors": {}, "cached": False}


class EvidenceTests(unittest.TestCase):
    def test_exact_values_and_missing_data(self):
        result = {"company": {
            "fact_evidence": {"employees": {"value": "2,000", "source_id": "S3",
                                              "evidence_quote": SOURCES["sources"][2]["snippet"]}},
            "revenue_trend": [
                {"year": "2025", "revenue": 2500, "source_id": "S1",
                 "evidence_quote": SOURCES["sources"][0]["snippet"]},
                {"year": "2025", "revenue": 9000, "source_id": "S1",
                 "evidence_quote": SOURCES["sources"][0]["snippet"]},
            ],
            "funding_history": [{"year": "2023", "amount": 50, "source_id": "S2",
                                 "evidence_quote": SOURCES["sources"][1]["snippet"]}],
            "partners": [{"name": "Invented", "value": 100}],
        }}
        company = normalize_research(result, "Example Corp", SOURCES)
        self.assertEqual(company["employees"], "2,000")
        self.assertEqual(company["revenue"], "US$2.5 billion (FY 2025)")
        self.assertEqual(company["revenue_trend"][0]["revenue"], 2500)
        self.assertEqual(len(company["revenue_trend"]), 1)
        self.assertEqual(company["funding_history"][0]["amount"], 50)
        self.assertEqual(company["partners"], [])
        self.assertIn("https://example.com/report", source_note(SOURCES, company))

    def test_no_fabricated_quote_or_source(self):
        proposed = {"company": {"revenue_trend": [
            {"year": "2025", "revenue": 2500, "source_id": "S99", "evidence_quote": "made-up quote"},
            {"year": "2025", "revenue": 2500, "source_id": "S1", "evidence_quote": "invented quote US$2.5 billion in 2025"},
        ]}}
        # The invalid model rows are ignored; legitimate deterministic extraction remains.
        self.assertEqual(normalize_research(proposed, "Example Corp", SOURCES)["revenue_trend"][0]["revenue"], 2500)

    def test_no_evidence_or_wrong_entity(self):
        self.assertEqual(normalize_research({"company": {"name": "A"}}, "A", {"sources": []}), {})
        self.assertEqual(normalize_research({"company": {}}, "Example Corp", SOURCES)["employees"], "2,000")
        self.assertEqual(normalize_research({"company": {"name": "Wrong"}}, "Wrong Corp", SOURCES), {})

    def test_summary_and_json_shape(self):
        self.assertEqual(parse_json_response(json.dumps({"reply": "ok"})), {"reply": "ok"})
        with self.assertRaises(ValueError):
            parse_json_response("[]")
        self.assertIn("US$2.5 billion", excerpt_summary({"research_summary": [
            {"source_id": "S1", "evidence_quote": SOURCES["sources"][0]["snippet"]}
        ]}, SOURCES))


class IdentificationTests(unittest.TestCase):
    def test_multiword_names_and_tickers(self):
        validator = InputValidator()
        for text, expected in [
            ("Research Tata Consultancy Services", "Tata Consultancy Services"),
            ("Research Bank of America", "Bank of America"),
            ("Research Acme Inc funding history", "Acme Inc"),
            ("IBM", "IBM"), ("TCS", "TCS"),
            ("Research 'Acme Corp' — funding", "Acme Corp"),
        ]:
            with self.subTest(text=text):
                self.assertTrue(validator.validate_prompt(text)[0])
                self.assertEqual(validator.extract_company_name_from_prompt(text), expected)


class SearchTests(unittest.TestCase):
    def test_core_queries_finish_before_optional_research(self):
        import search
        seen = []
        def fake_search(query):
            seen.append(query)
            return {"organic": []}
        with patch.object(search, "SERPER_API_KEY", "test-only"), patch.object(search, "_cache", {}), patch.object(search, "SEARCH_WORKERS", 1), patch.object(search, "google_search", side_effect=fake_search):
            search.extract_info("Sample Firm")
        self.assertEqual(seen[0], "Sample Firm")
        self.assertTrue(any("current CEO" in q for q in seen[:7]))
        self.assertTrue(any("founding year" in q for q in seen[:7]))
        self.assertTrue(any("total annual revenue" in q for q in seen[:7]))
        self.assertTrue(any("total global workforce" in q for q in seen[:7]))
        self.assertFalse(any("competitors include" in q for q in seen[:7]))

    def test_parallel_and_cache(self):
        import search
        barrier = threading.Barrier(5, timeout=3)
        calls = []
        lock = threading.Lock()
        def fake_search(query):
            with lock:
                calls.append(query)
                index = len(calls)
            if index <= 5:
                barrier.wait()
            return {"organic": [{"title": "Example", "link": "https://example.com", "snippet": "Source excerpt"}]}
        with patch.object(search, "SERPER_API_KEY", "test-only"), patch.object(search, "SEARCH_WORKERS", 5), \
             patch.object(search, "SEARCH_CACHE_TTL", 60), patch.object(search, "SEARCH_CACHE_MAX_ENTRIES", 10), \
             patch.object(search, "_cache", {}), patch.object(search, "google_search", side_effect=fake_search):
            first = search.extract_info("Example")
            second = search.extract_info("example")
        self.assertEqual(len(calls), 20)
        self.assertEqual(len(first["sources"]), 15)
        self.assertTrue(second["cached"])

    def test_competitor_followups_recover_named_companies(self):
        import search
        calls = []
        def fake_search(query):
            calls.append(query)
            if '"Samsung" company organization' in query:
                return {"knowledgeGraph": {"title": "Samsung", "type": "Electronics company", "website": "https://samsung.com"}}
            if '"Samsung"' in query:
                return {"organic": [{"title": "Apple rivals", "link": "https://trade.example.net/peers",
                                     "snippet": "Samsung and Apple compete in consumer electronics and smartphones."}]}
            if 'consumer devices competitors' in query:
                return {"organic": [{"title": "Apple competitors", "link": "https://example.com/peers",
                                     "snippet": "Apple competes with Samsung in smartphones."}]}
            return {"organic": [{"title": "Apple research", "link": "https://example.com/research",
                                 "snippet": "Apple manufactures smartphones and consumer electronics."}]}
        with patch.object(search, "SERPER_API_KEY", "test-only"), patch.object(search, "_cache", {}), \
             patch.object(search, "google_search", side_effect=fake_search):
            result = search.extract_info("apple")
        names = result["verified_relationships"]["competitors"]
        self.assertEqual([r["name"] for r in names], ["Samsung"])
        self.assertEqual(names[0]["segments"], ["Consumer devices"])
        self.assertTrue(any('consumer devices competitors' in q for q in calls))

    def test_competes_with_and_generic_snippets(self):
        from profile_data import relationship_details
        result = {"sources": [
            {"id": "S1", "topic": "competitors", "title": "Apple competing products",
             "url": "https://example.com/a", "snippet": "Apple competes with Samsung and Google in smartphones."},
            {"id": "S2", "topic": "competitors", "title": "Apple peers",
             "url": "https://example.com/b", "snippet": "Apple Inc peers and key competitor information including headquarters."},
        ]}
        self.assertEqual([r["name"] for r in relationship_details({}, "Apple", result, "competitor_details")],
                         ["Samsung", "Google"])

    def test_failure_is_not_cached(self):
        import search
        with patch.object(search, "SERPER_API_KEY", "test-only"), patch.object(search, "_cache", {}), \
             patch.object(search, "google_search", side_effect=TimeoutError):
            result = search.extract_info("Example")
            self.assertEqual(result["sources"], [])
            self.assertEqual(len(result["errors"]), 14)
            self.assertEqual(search._cache, {})


if __name__ == "__main__":
    unittest.main()
