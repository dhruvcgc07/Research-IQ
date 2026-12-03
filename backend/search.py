"""Bounded Serper research; retain raw source excerpts and URLs."""
import copy
import logging
import time
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Lock
from urllib.parse import urlsplit, quote_plus

import requests
from config import (
    SERPER_API_KEY, SEARCH_TIMEOUT, SEARCH_CACHE_TTL,
    SEARCH_CACHE_MAX_ENTRIES, SEARCH_WORKERS,
    RESEARCH_COMPETITOR_LIMIT, RESEARCH_PARTNER_LIMIT,
)
from research_intelligence import (
    discover_segments, candidate_pairs, verify_relationship, company_identity,
    identity_from_excerpts, profile_intelligence, verified_numeric_fallback, product_owner_candidate, SEGMENTS, mention, _explicit_pair, individual_article, segment_match, joint_announcement_names, domain,
)

logger = logging.getLogger(__name__)
_cache = {}
_lock = Lock()


def google_search(query):
    if not SERPER_API_KEY:
        raise RuntimeError("SERPER_API_KEY is not configured")
    response = requests.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": SERPER_API_KEY},
        json={"q": query, "num": 5},
        timeout=(min(3, SEARCH_TIMEOUT), SEARCH_TIMEOUT),
    )
    response.raise_for_status()
    return response.json()


def summarize_result(search_json):
    """Keep excerpts intact; these are search snippets, not verified full pages."""
    results = []
    for row in search_json.get("organic", [])[:5]:
        if not isinstance(row, dict):
            continue
        url = row.get("link", "")
        snippet = row.get("snippet", "")
        if not isinstance(url, str) or not isinstance(snippet, str):
            continue
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or not snippet.strip():
            continue
        results.append({
            "title": str(row.get("title", ""))[:300],
            "url": url,
            "snippet": snippet[:1800],
            "date": str(row.get("date", ""))[:100],
        })
    return results


def extract_info(company, official=None, force_refresh=False):
    """Parallel search, bounded TTL cache, explicit partial failures."""
    key = " ".join(company.casefold().split())
    now = time.monotonic()
    with _lock:
        cached = _cache.get(key)
        if cached and not force_refresh and now - cached[0] < SEARCH_CACHE_TTL:
            result = copy.deepcopy(cached[1])
            result["cached"] = True
            return result
    year = datetime.now(timezone.utc).year
    quoted = f'"{company}"'
    searches = {
        "overview": f"{quoted} official company profile industry headquarters founder CEO",
        "identity_profile": company,
        "leadership": f'{quoted} current CEO chief executive officer official leadership',
        "headquarters": f'{quoted} headquarters location corporate headquarters',
        "founding": f'{company} founded founding year company history',
        "products": f'{quoted} primary products services business operations company overview',
        "segments": f"{quoted} business segments products and services official annual report",
        "developments": f'{quoted} latest news announces launches releases company after:{year}-01-01',
        "employees": f'{quoted} total global workforce number of employees latest quarterly results annual report {year} {year-1}',
        "revenue": f"{quoted} annual report total annual revenue net income fiscal years {year} {year-1} {year-2}",
        "funding": f"{quoted} funding history investment rounds dates amount",
        "competitors": f'{quoted} "competitors include" OR "competitors are" OR "competes with" major competitors company names',
        "partners": f"{quoted} \"partnership with\" OR \"partners with\" OR \"strategic partners include\" companies collaboration press release",
        "strategy": f"{quoted} official go to market sales strategy",
    }
    sources, errors = [], {}
    identity_metadata = {}
    identity_graph = {}
    if not SERPER_API_KEY:
        return {"sources": [], "errors": {"search": "SERPER_API_KEY is not configured"}, "cached": False, "research_version": 6}
    def fetch(item):
        label, query = item
        try:
            raw = google_search(query)
            if label in {"identity_profile", "overview"}:
                identity = company_identity(company, raw)
                if identity:
                    identity_metadata.update(identity)
                    identity_graph.update(raw.get("knowledgeGraph") or {})
            rows = summarize_result(raw)
            return label, rows, None if rows else "No search results with evidence"
        except Exception as exc:
            logger.warning("Search failed for %s: %s", label, type(exc).__name__)
            return label, [], "Search request failed or timed out"
    def run_phase(items):
        with ThreadPoolExecutor(max_workers=SEARCH_WORKERS) as pool:
            for label, rows, error in pool.map(fetch, items):
                if error:
                    errors[label] = error
                for row in rows:
                    sources.append({"id": f"S{len(sources)+1}", "topic": label, **row})

    # Resolve identity and collect fundamental facts before spending search
    # credits on markets, relationships, news or recommendations.
    core_topics = ("identity_profile", "overview", "leadership", "headquarters", "founding", "revenue", "employees")
    run_phase([(topic, searches[topic]) for topic in core_topics])
    # SEC retrieval runs concurrently with initial web discovery.
    if hasattr(official, "result"):
        try:
            official = official.result()
        except Exception:
            official = {"status": "unavailable"}
    # Official-host queries fill missing fundamental profile data before optional
    # market research. Bound the extra work to two calls and skip known values.
    site = identity_metadata.get("website", "")
    official_host = domain(site) if site else None
    if official_host:
        core = profile_intelligence(company, sources, site)["profile_fields"]
        attributes = identity_graph.get("attributes") or {}
        keys = {str(k).casefold().strip(":") for k in attributes} if isinstance(attributes, dict) else set()
        missing_queries = []
        if "ceo" not in core and not keys.intersection({"ceo", "chief executive officer"}):
            missing_queries.append(("leadership", f"site:{official_host} {quoted} CEO chief executive officer leadership biography"))
        if "founded" not in core and not keys.intersection({"founded", "founding date", "year founded"}):
            missing_queries.append(("founding", f"site:{official_host} {quoted} founded established company history"))
        if "headquarters" not in core and not (official and official.get("business_address_city")) and not keys.intersection({"headquarters", "headquarters location"}):
            missing_queries.append(("headquarters", f"site:{official_host} {quoted} headquarters corporate address"))
        if missing_queries:
            run_phase(missing_queries[:2])
    run_phase([(topic, query) for topic, query in searches.items() if topic not in core_topics])
    result = {"sources": sources, "errors": errors, "cached": False, "research_version": 6}
    result["business_segments"] = discover_segments(company, sources)
    if official and official.get("status") == "ok":
        direct = {}
        for row in official.get("segment_revenue", []):
            for segment in SEGMENTS:
                if segment_match(segment, row["name"]):
                    source = {"id": f"S{len(sources)+1}", "topic": "segments", "title": f"{company} reported business segment",
                              "url": row["source_url"], "snippet": f"{company} reported segment: {row['name']}", "date": row.get("period_end", "")}
                    sources.append(source)
                    direct.setdefault(segment, {"name": segment, "source_id": source["id"], "source_url": source["url"], "evidence_quote": source["snippet"]})
        result["business_segments"] = list((direct | {r["name"]: r for r in result["business_segments"] if r["name"] not in direct}).values())[:6]
    result.update(profile_intelligence(company, sources))
    website = identity_metadata.get("website", "")
    if not website:
        key_name = re.sub(r"[^a-z0-9]", "", company.casefold())
        for row in sources:
            if row.get("topic") == "identity_profile":
                parsed = urlsplit(row["url"])
                root = (parsed.hostname or "").removeprefix("www.").split(".")[0]
                if re.sub(r"[^a-z0-9]", "", root) == key_name and mention(company, row["title"]):
                    website = f"{parsed.scheme}://{parsed.netloc}"
                    identity_metadata["website"] = website
                    break
    logo = identity_metadata.get("image", "")
    if urlsplit(logo).scheme == "https" and urlsplit(logo).hostname:
        result["company_logo"] = logo
    if urlsplit(website).scheme in ("http", "https") and urlsplit(website).hostname:
        result["company_website"] = website
        result.setdefault("company_logo", "https://www.google.com/s2/favicons?sz=128&domain_url=" + quote_plus(website))
    result.update(profile_intelligence(company, sources, website))
    if not result.get("company_overview"):
        run_phase([("overview", f'{quoted} company description products services about us')])
        # Preserve separately established profile fields.
        refreshed = profile_intelligence(company, sources, website)
        result["company_overview"] = refreshed["company_overview"]
    # The exact-entity knowledge panel is a separate, explicitly labeled fallback.
    attributes = identity_graph.get("attributes") or {}
    if isinstance(attributes, dict):
        for field, aliases in (("ceo", {"ceo", "chief executive officer"}), ("headquarters", {"headquarters", "headquarters location"}), ("founded", {"founded", "founding date", "year founded"})):
            if field in result["profile_fields"]:
                continue
            value = next((v for k,v in attributes.items() if str(k).casefold().strip(":") in aliases), None)
            if field == "founded" and isinstance(value, str):
                match = re.search(r"\b(?:18|19|20)\d{2}\b", value)
                value = match[0] if match else None
            if isinstance(value, str) and 2 <= len(value.strip()) <= 120:
                sid = f"S{len(sources)+1}"
                url = "https://www.google.com/search?q=" + quote_plus(company)
                snippet = f"{company} — knowledge panel: {field}: {value}"
                sources.append({"id": sid, "topic": "profile", "title": f"{company} search knowledge panel", "url": url, "snippet": snippet, "date": ""})
                result["profile_fields"][field] = {"value": value, "source_id": sid, "source_url": url, "evidence_quote": snippet}
    result["verified_relationships"] = {"competitors": [], "partners": []}
    # Reuse first-party news evidence rather than isolating it in the news card.
    official_domain = domain(website)
    if official_domain or sources:
        for row in list(sources):
            if row.get("topic") == "partners" or not individual_article(row):
                continue
            names = joint_announcement_names(company, row["title"])
            # A third-party joint headline must explicitly describe a
            # partnership; official announcements may describe a joint launch.
            if names and (domain(row["url"]) == official_domain or re.search(r"\b(?:partnership|collaboration|alliance|joint)\b", row["title"], re.I)):
                sources.append({**row, "id": f"S{len(sources)+1}", "topic": "partners", "joint_names": names})
    if sources:
        from profile_data import extract_profile, _relationship_key
        from sec_data import resolve_issuer, _get_json, SEC_USER_AGENT, _name_key, PARENT_ALIASES
        labels = [r["name"] for r in result["business_segments"]]
        followups = []
        if not (official and official.get("employees")) and "employees" not in extract_profile(company, result)["fields"]:
            followups.append(("employees", "", f"{quoted} total company headcount annual report"))
        for seg in labels:
            suffix = " market share" if seg in {"Cloud computing", "Digital advertising", "Search engines", "Operating systems"} else ""
            followups.append(("competitors", seg, f'{company} {seg.lower()} competitors{suffix}'))
        if not labels:
            followups.append(("competitors", "", f'{quoted} main business markets market share leading providers competition market research'))
        followups.extend([
            ("partners", "", f'{quoted} announces strategic partnership collaboration press release {year} {year-1}'),
            ("partners", "", f'{quoted} technology business partners collaboration joint announcement'),
            ("partners", "", f'{quoted} strategic distribution research commercial partnership announcements'),
        ])
        def fetch_followup(item):
            topic, segment, query = item
            _, rows, error = fetch((topic, query))
            return topic, segment, rows, error
        with ThreadPoolExecutor(max_workers=SEARCH_WORKERS) as pool:
            for index, (topic, seg, rows, error) in enumerate(pool.map(fetch_followup, followups)):
                if error:
                    errors[f"{topic}_discovery_{index}"] = error
                for row in rows:
                    if any(s["topic"] == topic and s["url"] == row["url"] and s["snippet"] == row["snippet"] and s.get("segment", "") == seg for s in sources):
                        continue
                    sources.append({"id": f"S{len(sources)+1}", "topic": topic, "segment": seg, **row})
        # One independently targeted query per candidate plus a separate identity lookup.
        # Bound fan-out: at most eight competitor and six partner candidates.
        ranked_competitors = candidate_pairs(company, sources, labels, "competitors")
        # Allocate a candidate slot per evidenced business area before filling
        # remaining slots by the existing confidence ranking.
        balanced = []
        for label in labels:
            item = next((r for r in ranked_competitors if label in r["segments"] and r not in balanced), None)
            if item:
                balanced.append(item)
        balanced.extend(r for r in ranked_competitors if r not in balanced)
        candidates = [("competitors", item) for item in balanced[:RESEARCH_COMPETITOR_LIMIT]]
        candidates.extend(("partners", item) for item in candidate_pairs(company, sources, labels, "partners")[:RESEARCH_PARTNER_LIMIT])
        tickers = {}
        if SEC_USER_AGENT and "@" in SEC_USER_AGENT:
            try:
                tickers = _get_json("https://www.sec.gov/files/company_tickers.json")
            except Exception:
                pass
        def confirm(item):
            topic, candidate = item
            name = candidate["name"]
            segs = sorted(candidate["segments"]) or labels
            scope = (" ".join(f'"{s}"' for s in segs[:1]) or "shared market products services") if topic == "competitors" else '"partnership" OR "collaboration"'
            query = f'{quoted} "{name}" {scope} {"market share competition providers" if topic == "competitors" else "official joint announcement"}'
            _, rows, error = fetch((topic, query))
            issuer = resolve_issuer(name, tickers) if tickers else None
            identity = {"name": name, "website": "", "kind": "SEC-listed issuer"} if issuer and (_name_key(issuer["title"]) == _name_key(name) or str(issuer.get("ticker", "")).casefold() == name.casefold() and (name.isupper() or str(issuer["title"]).casefold().startswith(name.casefold() + " "))) else None
            if not identity and tickers:
                # Legal names frequently include a web-domain suffix (e.g. a
                # brand name plus '.com'). Accept only a unique exact normalized match.
                options = {str(r.get("cik_str")): r for r in tickers.values()
                           if isinstance(r, dict) and _name_key(re.sub(r"\bcom\b", "", str(r.get("title", "")), flags=re.I)) == _name_key(name)}
                if len(options) == 1:
                    identity = {"name": name, "website": "", "kind": "SEC-listed issuer"}
                elif name.casefold() in PARENT_ALIASES and resolve_issuer(PARENT_ALIASES[name.casefold()], tickers):
                    identity = {"name": name, "website": "", "kind": "SEC-identified parent organization"}
            if not identity:
                try:
                    raw = google_search(f'"{name}" company organization official profile')
                    profile_rows = summarize_result(raw)
                    identity = company_identity(name, raw) or identity_from_excerpts(name, profile_rows)
                    if not identity and not raw.get("knowledgeGraph"):
                        raw = google_search(name)
                        profile_rows += summarize_result(raw)
                        identity = company_identity(name, raw) or identity_from_excerpts(name, profile_rows)
                    if not identity and topic == "competitors":
                        owner = product_owner_candidate(name, raw, profile_rows)
                        if owner:
                            org = resolve_issuer(owner["owner"], tickers) if tickers else None
                            parent = {"name": owner["owner"], "kind": "SEC-listed issuer", "website": ""} if org and _name_key(org["title"]) == _name_key(owner["owner"]) else None
                            if not parent:
                                owner_profile = google_search(f'"{owner["owner"]}" company organization official profile')
                                parent = company_identity(owner["owner"], owner_profile)
                            if parent:
                                identity = {**parent, "product": name, "ownership_raw": owner}
                except Exception:
                    pass
            return topic, candidate, rows, identity, error
        rejected = {"competitors": {"identity_unresolved": 0, "no_scoped_evidence": 0}, "partners": {"identity_unresolved": 0, "no_scoped_evidence": 0}}
        with ThreadPoolExecutor(max_workers=SEARCH_WORKERS) as pool:
            for index, (topic, candidate, rows, identity, error) in enumerate(pool.map(confirm, candidates)):
                if error:
                    errors[f"{topic}_verification_{index}"] = error
                for row in rows:
                    if not any(s["topic"] == topic and s["url"] == row["url"] and s["snippet"] == row["snippet"] for s in sources):
                        sources.append({"id": f"S{len(sources)+1}", "topic": topic, **row})
                if identity and identity.get("ownership_raw"):
                    owner = identity["ownership_raw"]
                    source = {"id": f"S{len(sources)+1}", "topic": "identity", **owner["source"]}
                    sources.append(source)
                    identity["ownership_evidence"] = {"source_id": source["id"], "source_url": source["url"], "evidence_quote": owner["quote"]}
                if not identity and topic == "partners":
                    # A named organization in a direct announcement can be shown
                    # as reported, not independently verified.
                    if any(individual_article(s) and (_explicit_pair(company, candidate["name"], s.get("title", ""), topic) or any(_relationship_key(n) == _relationship_key(candidate["name"]) for n in s.get("joint_names", []))) for s in sources if s.get("topic") == topic):
                        identity = {"name": candidate["name"], "website": "", "kind": "named in announcement"}
                scoped_labels = list(dict.fromkeys(labels + sorted(candidate["segments"]) + [seg for seg in SEGMENTS if any(_explicit_pair(company, candidate["name"], s.get("snippet", ""), topic) and segment_match(seg, s.get("snippet", "")) for s in sources if s.get("topic") == topic)]))
                validated = verify_relationship(company, candidate["name"], sources, scoped_labels, topic, identity, identity_metadata.get("website", ""), allow_reported=True)
                if validated:
                    existing = next((r for r in result["verified_relationships"][topic] if _relationship_key(r["name"]) == _relationship_key(validated["name"])), None)
                    if existing:
                        existing["segments"] = sorted(set(existing["segments"] + validated["segments"]))
                        existing["evidence"] = list({(r["source_id"], r["evidence_quote"]): r for r in existing["evidence"] + validated["evidence"]}.values())[:12]
                        if validated.get("product") and not existing.get("product"):
                            existing["product"] = validated["product"]
                            existing["ownership_evidence"] = validated.get("ownership_evidence")
                    else:
                        result["verified_relationships"][topic].append(validated)
                else:
                    rejected[topic]["identity_unresolved" if not identity else "no_scoped_evidence"] += 1
        result["relationship_coverage"] = {topic: {"candidates_checked": sum(t == topic for t, _ in candidates),
                "supported": len(result["verified_relationships"][topic]), "rejection_reasons": rejected[topic]} for topic in ("competitors", "partners")}
        if not result["business_segments"]:
            by_segment = {}
            for row in result["verified_relationships"]["competitors"]:
                for seg in row["segments"]:
                    by_segment.setdefault(seg, {"name": seg, "source_id": row["source_id"], "source_url": row["source_url"], "evidence_quote": row["evidence_quote"]})
            result["business_segments"] = list(by_segment.values())[:5]
        result["verified_numeric"] = verified_numeric_fallback(company, sources, identity_metadata.get("website", ""))
    transient_failure = any("failed" in str(v).lower() or "configured" in str(v).lower() for v in errors.values())
    if sources and not transient_failure and SEARCH_CACHE_TTL > 0 and SEARCH_CACHE_MAX_ENTRIES > 0:
        with _lock:
            while len(_cache) >= SEARCH_CACHE_MAX_ENTRIES:
                _cache.pop(next(iter(_cache)))
            _cache[key] = (time.monotonic(), copy.deepcopy(result))
    return result
