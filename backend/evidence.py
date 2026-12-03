"""Validate LLM output against supplied search excerpts; never fill missing charts."""
import json
import re
from decimal import Decimal
from datetime import datetime, timezone
from urllib.parse import urlsplit
from profile_data import extract_profile, relevant_sources, relationship_details, relationship_excerpts
from sec_data import PARENT_ALIASES
from adaptive_insights import build_insights


def parse_json_response(content):
    if isinstance(content, list):
        content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
    if not isinstance(content, str):
        raise ValueError("AI response is not text")
    content = content.strip()
    content = re.sub(r"^" + chr(96)*3 + r"(?:json)?\s*|\s*" + chr(96)*3 + r"$", "", content, flags=re.I)
    result = json.loads(content)
    if not isinstance(result, dict):
        raise ValueError("AI response must be a JSON object")
    return result


def _normalize(s):
    return " ".join(str(s).casefold().split())


def _source_quote(item, sources):
    if not isinstance(item, dict):
        return None
    sid = item.get("source_id")
    if not isinstance(sid, str):
        return None
    source = sources.get(sid)
    quote = item.get("evidence_quote")
    if not source or not isinstance(quote, str) or len(quote.strip()) < 10:
        return None
    if _normalize(quote) not in _normalize(source["snippet"]):
        return None
    return source, quote.strip()


def _money_values(quote):
    """Only explicit USD amounts with known units, normalized to USD millions."""
    # A bare dollar sign is treated as ambiguous unless the excerpt explicitly says USD.
    currency = r"(?:US\$|USD\s*|\$)" if re.search(r"\b(?:USD|U\.S\. dollars|US dollars)\b", quote, re.I) else r"(?:US\$|USD\s*)"
    for match in re.finditer(currency + r"\s*([0-9][0-9,]*(?:\.\d+)?)\s*(trillion|billion|million|tn|bn|[tTbBmM])\b", quote, re.I):
        val = Decimal(match.group(1).replace(",", ""))
        scale = {"trillion": 1000000, "tn": 1000000, "t": 1000000,
                 "billion": 1000, "bn": 1000, "b": 1000, "million": 1, "m": 1}
        yield val * scale[match.group(2).lower()]


def _matches_amount(value, quote):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        numeric = Decimal(str(value))
        amounts = list(_money_values(quote))
        return numeric.is_finite() and numeric >= 0 and len(set(amounts)) == 1 and numeric in amounts
    except (ArithmeticError, ValueError):
        return False


def _financial_series(rows, metric, sources, used):
    if not isinstance(rows, list):
        return []
    result = {}
    conflicts = set()
    for row in rows[:20]:
        evidence = _source_quote(row, sources)
        if not evidence:
            continue
        source, quote = evidence
        year = str(row.get("year", ""))
        val = row.get(metric)
        topic = "funding" if metric == "amount" else "revenue"
        if source.get("topic") != topic or not re.fullmatch(r"(?:19|20)\d{2}", year):
            continue
        if int(year) > datetime.now(timezone.utc).year or len(set(re.findall(r"\b(?:19|20)\d{2}\b", quote))) != 1:
            continue
        if metric == "revenue" and re.search(r"\b(?:quarter|quarterly|Q[1-4]|month|months)\b", quote, re.I):
            continue
        if not re.search(r"\b" + year + r"\b", quote) or not _matches_amount(val, quote):
            continue
        metric_pattern = r"\b(?:funding|raised|investment|round)\b" if metric == "amount" else r"\brevenue\b"
        if not re.search(metric_pattern, quote, re.I):
            continue
        if year in result and result[year][metric] != val:
            conflicts.add(year)
        result[year] = {"year": year, metric: val, "source_id": row["source_id"],
                        "source_url": source["url"], "evidence_quote": quote}
    output = [result[y] for y in sorted(result) if y not in conflicts]
    used.update(row["source_id"] for row in output)
    return output


def _literal_metric(item, field, sources, used):
    evidence = _source_quote(item, sources)
    if not evidence:
        return "N/A"
    source, quote = evidence
    value = item.get("value")
    if not isinstance(value, str) or not value.strip() or _normalize(value) not in _normalize(quote):
        return "N/A"
    if field == "revenue" and not re.search(r"\brevenue\b", quote, re.I):
        return "N/A"
    # The scalar shown in the UI retains its original currency/units verbatim.
    if field == "revenue" and not re.search(r"(?:US\$|\$|₹|€|£|USD|INR|EUR|GBP|Rs\.?)\s*\d|\d[\d,. ]*\s*(?:crore|lakh|million|billion|trillion|USD|INR|EUR|GBP)\b", value, re.I):
        return "N/A"
    if field == "employees":
        numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", value)
        if not any(re.search(re.escape(n) + r"\s+(?:full[- ]time\s+)?(?:employees|staff|people|workers)\b|(?:employees|workforce|staff|headcount)\s*(?:of|:|was|is|totaled)?\s*" + re.escape(n), quote, re.I) for n in numbers):
            return "N/A"
    if field in ("revenue", "employees") and not re.search(r"\d", value):
        return "N/A"
    used.add(item["source_id"])
    return value[:250]


def normalize_research(result, company_name, search_data, official=None):
    """Preserve dashboard fields while requiring literal evidence for metrics."""
    # Require the requested name/ticker to occur in the source title or snippet.
    sources = {s["id"]: s for s in relevant_sources(company_name, search_data)}
    official = official or {}
    official_ok = official.get("status") == "ok"
    proposed = result.get("company")
    profile = extract_profile(company_name, search_data)
    if not sources and not official_ok:
        return {}
    if not isinstance(proposed, dict):
        proposed = {}
    used = set()
    evidence = proposed.get("fact_evidence")
    if not isinstance(evidence, dict):
        evidence = {}
    company = {"name": company_name, "research_version": 6, "adaptive_version": 8}
    for key in ("industry", "tagline", "revenue", "employees"):
        company[key] = "N/A" if key == "employees" else _literal_metric(evidence.get(key), key, sources, used)
    accepted = {
        key: {**evidence[key], "source_url": sources[evidence[key]["source_id"]]["url"], "kind": "search_excerpt"}
        for key in ("industry", "tagline", "revenue", "employees")
        if key in evidence and company[key] != "N/A"
    }
    # The LLM sometimes omits fact_evidence. Extract and retain grounded fields independently.
    for key, item in profile["fields"].items():
        if key == "employees" and (official_ok or company_name.strip().casefold() in PARENT_ALIASES):
            # Do not mix subsidiary snippets or stale snippets with issuer headcount.
            continue
        if key == "revenue" or company.get(key, "N/A") == "N/A":
            company[key] = item["value"]
            accepted[key] = {k: v for k, v in item.items() if k not in ("rank", "normalized")}
            used.add(item["source_id"])
    for key in ("headquarters", "founded", "ceo"):
        company.setdefault(key, "N/A")
        if search_data.get("research_version") == 6:
            # Replace older loose extraction with company-bound profile claims.
            row = search_data.get("profile_fields", {}).get(key)
            company[key] = "N/A"
            accepted.pop(key, None)
            if row and row.get("source_id") in sources:
                company[key] = row["value"]
                accepted[key] = {**row, "kind": "search_excerpt", "profile_version": 6}
                used.add(row["source_id"])
            else:
                # Semantic extraction can recover nonstandard wording, but a
                # literal source quote, target identity and field label are mandatory.
                item = evidence.get(key)
                cited = _source_quote(item, sources)
                if cited:
                    source, quote = cited
                    value = item.get("value")
                    marker = {"ceo":r"\b(?:CEO|chief executive officer)\b", "headquarters":r"\b(?:headquarters|headquartered|corporate office|based in)\b", "founded":r"\b(?:founded|established|started)\b"}[key]
                    if isinstance(value, str) and 1 < len(value) < 100 and _normalize(value) in _normalize(quote) and re.search(marker, quote, re.I) and re.search(r"(?<!\w)" + re.escape(company_name) + r"(?!\w)", quote, re.I) and not re.search(r"\b(?:former|previous CEO|subsidiary|competitor)\b", quote, re.I) and (key != "founded" or re.fullmatch(r"(?:18|19|20)\d{2}", value)):
                        company[key] = value
                        accepted[key] = {**item, "source_url":source["url"], "kind":"search_excerpt", "profile_version":6}
                        used.add(item["source_id"])
    for key in ("gtm_strategy", "sales_strategy"):
        text = proposed.get(key, "")
        company[key] = (re.sub(r"^AI analysis / recommendation \(not independently verified\):\s*", "", text.strip(), flags=re.I)[:1800]
                        if isinstance(text, str) and text.strip() else "N/A")
    company["funding_history"] = _financial_series(proposed.get("funding_history"), "amount", sources, used)
    if profile["funding_history"]:
        company["funding_history"] = profile["funding_history"]
        used.update(row["source_id"] for row in company["funding_history"])
    company["revenue_trend"] = _financial_series(proposed.get("revenue_trend"), "revenue", sources, used)
    if profile["revenue_trend"]:
        company["revenue_trend"] = profile["revenue_trend"]
        used.update(row["source_id"] for row in company["revenue_trend"])
    company["net_income_trend"] = profile["net_income_trend"]
    company.setdefault("net_income", "N/A")
    used.update(row["source_id"] for row in company["net_income_trend"])
    if search_data.get("research_version") == 6:
        # Numerical web claims cannot be supplied or overwritten by the LLM.
        checked = search_data.get("verified_numeric", {})
        for key in ("employees", "revenue", "net_income"):
            company[key] = "N/A"
            accepted.pop(key, None)
            row = checked.get("fields", {}).get(key)
            if row and row.get("source_id") in sources and not (key == "employees" and (official_ok or company_name.strip().casefold() in PARENT_ALIASES)):
                company[key] = row["value"]
                accepted[key] = {k: v for k, v in row.items() if k not in ("normalized", "rank")}
                used.add(row["source_id"])
                used.update(e["source_id"] for e in row.get("supporting_sources", []))
        for field in ("revenue_trend", "net_income_trend", "funding_history"):
            company[field] = [r for r in checked.get(field, []) if r.get("source_id") in sources]
            for row in company[field]:
                used.add(row["source_id"])
                used.update(e["source_id"] for e in row.get("supporting_sources", []))
    company["revenue_growth"] = None
    company["segment_revenue"] = []
    company["financial_source"] = "search_excerpts"
    if official_ok:
        company["financial_scope"] = official.get("financial_scope", "issuer_consolidated")
        parent_scope = company["financial_scope"] == "parent_company_consolidated"
        scope_suffix = f" — {official.get('issuer')} consolidated" if parent_scope else ""
        if parent_scope:
            # Never mix subsidiary search-derived financials into a parent chart.
            company["revenue_trend"] = []
            company["net_income_trend"] = []
            company["revenue"] = "N/A"
            company["net_income"] = "N/A"
            accepted.pop("revenue", None)
            accepted.pop("net_income", None)
        company["ticker"] = official.get("ticker")
        company["legal_name"] = official.get("issuer")
        company["cik"] = official.get("cik")
        company["business_address_city"] = official.get("business_address_city")
        if official.get("employees"):
            employee = official["employees"]
            company["employees"] = ("Approx. " if employee.get("approximate") else "") + f"{employee['count']:,}" + scope_suffix
            accepted["employees"] = {"value": company["employees"], "source_id": "SEC_EMP" if employee.get("source_url") else "SEC_FIN",
                                     "source_url": employee.get("source_url") or official["sources"][0]["url"], "kind": "official_filing",
                                     "period_end": employee["period_end"], "accession": employee["accession"], "headcount_version": 2}
        company["employee_scope"] = "parent_company_consolidated" if official.get("employees") and parent_scope and company["employees"].endswith(scope_suffix) else "requested_company"
        if official.get("industry"):
            company["industry"] = official["industry"]
            accepted["industry"] = {"value": company["industry"], "source_id": "SEC_PROFILE",
                                    "source_url": official["sources"][1]["url"], "kind": "official_filer_metadata"}
        if official.get("revenue_trend"):
            company["revenue_trend"] = official["revenue_trend"]
            last = company["revenue_trend"][-1]
            company["revenue"] = f"USD {last['revenue']:,.2f} million (FY ended {last['period_end']}){scope_suffix}"
            accepted["revenue"] = {"value": company["revenue"], "source_id": "SEC_FIN",
                                    "source_url": last["source_url"], "kind": "official_filing",
                                    "period_end": last["period_end"], "accession": last["accession"]}
            company["financial_source"] = "sec_edgar"
            company["segment_revenue"] = official.get("segment_revenue") or []
        if official.get("net_income_trend"):
            company["net_income_trend"] = official["net_income_trend"]
            last = company["net_income_trend"][-1]
            company["net_income"] = f"USD {last['net_income']:,.2f} million (FY ended {last['period_end']}){scope_suffix}"
            accepted["net_income"] = {"value": company["net_income"], "source_id": "SEC_FIN",
                                       "source_url": last["source_url"], "kind": "official_filing",
                                       "period_end": last["period_end"], "accession": last["accession"]}
            if company["financial_source"] != "sec_edgar":
                company["financial_source"] = "mixed_sec_and_search"
    series = company["revenue_trend"]
    if len(series) >= 2 and int(series[-1]["year"]) - int(series[-2]["year"]) == 1:
        older, newer = series[-2], series[-1]
        if older["revenue"] > 0 and older.get("currency", "USD") == newer.get("currency", "USD"):
            company["revenue_growth"] = round((newer["revenue"] - older["revenue"]) / older["revenue"] * 100, 2)
    # Existing pie/matrix require numeric shares/scores; no defensible scale was defined.
    company["partners"] = []
    company["competitors"] = []
    verified = search_data.get("verified_relationships", {})
    ownership_ids = {r.get("ownership_evidence", {}).get("source_id") for rows in verified.values() for r in rows}
    sources.update({s["id"]: s for s in search_data.get("sources", []) if s.get("id") in ownership_ids})
    for topic, field, excerpts in (("competitors", "competitor_details", "competitor_evidence"), ("partners", "partner_details", "partner_evidence")):
        company[field] = [r for r in verified.get(topic, []) if r.get("relationship_version") == 6 and r.get("source_id") in sources]
        company[excerpts] = [e for r in company[field] for e in r.get("evidence", []) if e.get("source_id") in sources]
    company["relationship_coverage"] = search_data.get("relationship_coverage", {})
    company["business_segments"] = [r for r in search_data.get("business_segments", []) if r.get("source_id") in sources]
    company["company_overview"] = search_data.get("company_overview")
    company["company_logo"] = search_data.get("company_logo")
    company["company_website"] = search_data.get("company_website")
    if company["company_overview"] and company["company_overview"].get("source_id") not in sources:
        company["company_overview"] = None
    company["recent_developments"] = [r for r in search_data.get("recent_developments", []) if r.get("source_id") in sources]
    if company["company_overview"]:
        used.add(company["company_overview"]["source_id"])
    for key in ("business_segments", "recent_developments"):
        used.update(r["source_id"] for r in company[key])
    if company["headquarters"] == "N/A" and official_ok and official.get("business_address_city"):
        company["headquarters"] = official["business_address_city"] + (" (parent business address)" if company.get("financial_scope") == "parent_company_consolidated" else " (reported business address)")
        accepted["headquarters"] = {"value": company["headquarters"], "source_id": "SEC_PROFILE", "source_url": official["sources"][1]["url"], "kind": "official_filer_metadata"}
    for key in ("competitor_details", "partner_details", "competitor_evidence", "partner_evidence"):
        used.update(row["source_id"] for row in company[key])
    if search_data.get("research_version") == 6:
        def gather_ids(value):
            if isinstance(value, dict):
                if isinstance(value.get("source_id"), str):
                    yield value["source_id"]
                for v in value.values():
                    yield from gather_ids(v)
            elif isinstance(value, list):
                for v in value:
                    yield from gather_ids(v)
        used = set(gather_ids([company, accepted]))
    company["sources"] = [sources[sid] for sid in sorted(used) if sid in sources]
    if official_ok:
        company["sources"] = official.get("sources", []) + company["sources"]
    company["fact_evidence"] = accepted
    company["data_quality"] = "official_filings_and_search_excerpts" if official_ok else "search_snippet_supported_not_independently_verified"
    company["coverage"] = {
        "profile_fields": sum(company.get(k) not in (None, "", "N/A") for k in ("industry", "employees", "headquarters", "founded", "ceo", "tagline")),
        "revenue_years": len(company["revenue_trend"]),
        "net_income_years": len(company["net_income_trend"]),
        "funding_years": len(company["funding_history"]),
        "competitor_names": len(company["competitor_details"]),
        "partner_names": len(company["partner_details"]),
        "sources": len(company["sources"]),
    }
    if not official_ok and company_name.strip().casefold() not in PARENT_ALIASES and not accepted and not any(company[k] for k in ("revenue_trend", "net_income_trend", "funding_history", "competitor_details", "partner_details", "company_overview", "business_segments")):
        return {}
    company["field_status"] = {}
    for key, topic in (("employees", "employees"), ("revenue", "revenue"), ("ceo", "leadership"), ("headquarters", "headquarters"), ("founded", "founding"), ("competitor_details", "competitors"), ("partner_details", "partners")):
        if not company.get(key) or company[key] == "N/A":
            error = str(search_data.get("errors", {}).get(topic, ""))
            company["field_status"][key] = "temporarily_unavailable" if "failed" in error.lower() or "configured" in error.lower() or (key == "employees" and (official.get("status") == "unavailable" or (official.get("status") == "not_configured" and company_name.strip().casefold() in PARENT_ALIASES))) else "no_reliable_public_data_found"
    return build_insights(company)


def company_brief(company):
    """Display useful structured facts in existing chat without frontend changes."""
    parts = ["**Company overview**"]
    if company.get("financial_scope") == "parent_company_consolidated":
        parts.append(f"- Financial charts show consolidated {company.get('legal_name', 'parent company')} figures, not standalone subsidiary financials.")
    fields = [("Industry", "industry"), ("Headquarters", "headquarters"), ("Founded", "founded"),
              ("CEO", "ceo"), ("Employees", "employees"), ("Annual revenue", "revenue"), ("Net income", "net_income")]
    for label, key in fields:
        value = company.get(key)
        if value not in (None, "", "N/A"):
            fact = company.get("fact_evidence", {}).get(key, {})
            url = fact.get("source_url")
            citation = f" ([source](<{url}>))" if url else ""
            parts.append(f"- {label}: {value}{citation}")
    if company.get("revenue_growth") is not None:
        parts.append(f"- Annual revenue growth (calculated): {company['revenue_growth']:+.2f}%")
    if company.get("revenue_trend"):
        currency = company["revenue_trend"][-1].get("currency", "USD")
        label = "dollar symbol as reported; currency unconfirmed" if currency == "dollar_unspecified" else currency
        parts.append(f"- Revenue chart: {len(company['revenue_trend'])} annual periods, values in millions ({label})")
    if company.get("funding_history"):
        parts.append(f"- Funding history: {len(company['funding_history'])} reported funding periods; values in reported currency millions")
    for label, detail, fallback in (("Competitors", "competitor_details", "competitor_evidence"),
                                     ("Strategic partners", "partner_details", "partner_evidence")):
        rows = company.get(detail, [])
        if rows:
            parts.extend(["", f"**{label} (source-reported)**"] + [f"- {r['name']} ([source](<{r['source_url']}>))" for r in rows])
        elif company.get(fallback):
            parts.extend(["", f"**{label} — retrieved excerpts**"] + [f"- {r['evidence_quote']} ([source](<{r['source_url']}>))" for r in company[fallback][:2]])
    return "\n\n" + "\n".join(parts)


def excerpt_summary(result, search_data):
    sources = _summary_sources(search_data)
    requested = result.get("research_summary", [])
    if not isinstance(requested, list):
        return ""
    lines = []
    for item in requested[:4]:
        evidence = _source_quote(item, sources)
        if evidence:
            source, quote = evidence
            # Render source text as ordinary textual evidence, not markdown links.
            quote = re.sub(r"[\[\]<>]", "", quote)
            lines.append(f"- {quote} ([{source['id']}](<{source['url']}>))")
    return "\n\n**Relevant search excerpts:**\n" + "\n".join(lines) if lines else ""


def validated_summary(result, search_data):
    sources = _summary_sources(search_data)
    requested = result.get("research_summary", [])
    if not isinstance(requested, list):
        return []
    entries = []
    for item in requested[:4]:
        evidence = _source_quote(item, sources)
        if evidence:
            source, quote = evidence
            entries.append({"source_id": source["id"], "source_url": source["url"], "evidence_quote": quote})
    return entries


def _summary_sources(search_data):
    verified_ids = {e["source_id"] for rows in search_data.get("verified_relationships", {}).values() for row in rows for e in row.get("evidence", [])}
    return {s["id"]: s for s in search_data.get("sources", [])
            if search_data.get("research_version") != 6 or s.get("topic") not in {"competitors", "partners"} or s["id"] in verified_ids}


def source_note(search_data, company):
    used_urls = {item["url"] for item in company.get("sources", [])}
    rows = company.get("sources", []) + [s for s in _summary_sources(search_data).values() if s["url"] not in used_urls]
    seen = set()
    links = []
    for row in rows:
        url = row["url"]
        if url in seen:
            continue
        if urlsplit(url).scheme not in ("http", "https"):
            continue
        seen.add(url)
        title = re.sub(r"[\[\]\(\)\n\r]", "", row.get("title", "")) or url
        links.append(f"- [{row['id']}: {title}](<{url}>)")
        if len(links) >= 8:
            break
    return "\n\n**Research sources (filings and/or search excerpts; check original documents):**\n" + "\n".join(links) if links else ""


def normalize_suggestions(value, fallback):
    if not isinstance(value, list):
        return fallback
    suggestions = [x.strip()[:160] for x in value if isinstance(x, str) and x.strip()]
    return suggestions[:3] or fallback
