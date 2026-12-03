"""Evidence-first discovery and corroboration. No generated entities or market shares."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

from profile_data import _norm, _relationship_key, _valid_external_name, _relationship_pairs

# Industry vocabulary, not a company-specific list. Only evidenced matches are selected.
SEGMENTS = {
    "Search engines": r"\b(?:search engines?|web search|online search|internet search|search services|search market|search products?|search and)\b|\bsearch(?=\s*[,;])",
    "Digital advertising": r"\b(?:digital advertising|online advertising|advertising platforms?|advertising|digital ads|digital ad spending|digital ad revenues?|online ads|ad technology)\b",
    "Cloud computing": r"\b(?:cloud computing|cloud infrastructure|cloud services|cloud platforms?|cloud storage|cloud solutions|cloud providers?|public cloud|cloud market|cloud business|intelligent cloud)\b|\bcloud(?=\s*[,;])",
    "Artificial intelligence": r"\b(?:artificial intelligence|generative AI|large language models?|AI models?|AI platforms?|AI assistants?|AI market|AI services)\b",
    "Video and streaming": r"\b(?:video platforms?|video streaming|streaming services|online video|video sharing)\b",
    "Consumer devices": r"\b(?:smartphones?|mobile devices|consumer electronics|personal computers|personal computing|tablets|wearables)\b",
    "Enterprise software": r"\b(?:enterprise software|business software|productivity software|productivity and business processes|ERP software|CRM software|software applications|productivity platforms?)\b",
    "Gaming": r"\b(?:video games?|gaming consoles?|cloud gaming|gaming platforms?|gaming services)\b",
    "Operating systems": r"\b(?:operating systems?|desktop operating systems?|mobile operating systems?)\b",
    "Semiconductors": r"\b(?:semiconductors?|microchips?|processors?|integrated circuits|graphics processing units)\b",
    "Retail and e-commerce": r"\b(?:e-commerce|online retail|retail stores?|retailing|marketplace platforms?)\b",
    "Automotive": r"\b(?:automotive|automobiles?|electric vehicles?|passenger vehicles?|car manufacturing)\b",
    "Banking": r"\b(?:banking|commercial banks?|retail banking|investment banking|lending services)\b",
    "Payments": r"\b(?:payment processing|digital payments|payment networks?|payment services)\b",
    "Insurance": r"\b(?:insurance|reinsurance|underwriting)\b",
    "Pharmaceuticals": r"\b(?:pharmaceuticals?|drug development|medicines?|biopharmaceuticals?)\b",
    "Healthcare": r"\b(?:healthcare services|medical devices|hospitals?|healthcare providers?)\b",
    "Food and beverages": r"\b(?:food and beverages?|food products|beverage products|dairy products|food processing)\b",
    "Energy": r"\b(?:oil and gas|renewable energy|electricity generation|energy production|power generation|energy storage|solar panels?|solar energy|energy generation and storage|home batteries)\b",
    "Telecommunications": r"\b(?:telecommunications?|mobile networks?|wireless services|broadband)\b",
    "Logistics": r"\b(?:logistics|freight|shipping services|parcel delivery|supply chain services)\b",
    "Consulting and IT services": r"\b(?:consulting services|IT services|technology consulting|business consulting|professional services)\b",
    "Industrial manufacturing": r"\b(?:industrial equipment|industrial machinery|manufacturing equipment|industrial automation)\b",
    "Travel and hospitality": r"\b(?:airlines?|hospitality|hotel operations|travel booking)\b",
    "Financial asset management": r"\b(?:asset management|wealth management|investment management)\b",
    "Cybersecurity": r"\b(?:cybersecurity|network security|endpoint protection|information security)\b",
    "Real estate": r"\b(?:real estate|property development|commercial properties)\b",
    "Social networking": r"\b(?:social media platforms?|social networking|social networks?)\b",
}

_GOV_DOMAINS = ("sec.gov", "gov.uk", "europa.eu", "ftc.gov", "justice.gov", "competitionbureau.gc.ca")
_LEGAL = r"(?:\s+(?:Inc\.?|Corp\.?|Corporation|LLC|Ltd\.?|Limited|PLC))?"


def name_pattern(name):
    base = re.sub(r"\s+(?:incorporated|inc|corp|corporation|llc|ltd|limited|plc)\.?$", "", name.strip(), flags=re.I)
    return r"(?<!\w)" + re.escape(base) + _LEGAL + r"(?!\w)"


def mention(name, text):
    return bool(re.search(name_pattern(name), text, re.I))


def segment_match(label, text):
    if re.search(SEGMENTS[label], text, re.I):
        return True
    return (label == "Cloud computing" and bool(re.search(r"\bcloud\b", text, re.I))) or (label == "Search engines" and bool(re.search(r"\bsearch\b", text, re.I)))


def market_participants(company, text):
    """Read named participants in an explicitly scoped market comparison."""
    if not mention(company, text) or not any(segment_match(seg, text) for seg in SEGMENTS):
        return []
    if not (re.search(r"\b(?:market share|market leaders?|major cloud providers?|leading cloud providers?|top cloud providers?|largest cloud providers?|ad spending|advertising revenue|ad revenues?|digital ad spending|dominate(?:s|d)? the market|lead(?:s)? in the market|followed by|share of the market)\b", text, re.I)
            or re.search(r"\b(?:account(?:ed|s)? for|represent(?:ed|s)?)\s+\d+(?:\.\d+)?\s*%\s+of\s+(?:enterprise |global |worldwide |total )?(?:spending|revenue|sales|the market)", text, re.I)):
        return []
    # Exclude source attribution and generic competitor directories.
    if re.search(r"\b(?:main|top|major) competitors (?:include|are)\b", text, re.I) and not re.search(r"\b(?:market share|market leaders?|ad spending|advertising revenue|cloud providers?)\b", text, re.I):
        return []
    body = re.split(r"\b(?:according to|said|reported by|source:)\b", text, maxsplit=1, flags=re.I)[0]
    # Headlines frequently start with a call-to-action, not an organization
    # (e.g. "Discover the top ..."). Never turn these verbs into candidates.
    body = re.sub(r"^\s*(?:Discover|Explore|Learn|Find|See|Read|Compare|Understand|Check|Get|View|Watch)\s+(?=(?:the|how|what|why|which|top|more|our|all)\b)", "", body, flags=re.I)
    names = re.findall(r"\b[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,3}", body)
    ignore = {"among", "the", "in", "while", "although", "however", "q1", "q2", "q3", "q4", "other", "worldwide", "global", "market", "cloud", "search", "digital", "based", "leading", "top"}
    names = [re.sub(r"['’]s$", "", n.strip(" ."), flags=re.I) for n in names]
    return [n for n in names if _relationship_key(n) not in ignore and _valid_external_name(company, n)]


def category_alternatives(company, src):
    """A product/market alternatives directory explicitly identifies the shared market."""
    title, snippet = src.get("title", ""), src.get("snippet", "")
    if not mention(company, title) or not re.search(r"\balternatives\b", title, re.I):
        return []
    scopes = [s for s in SEGMENTS if segment_match(s, title)]
    if not scopes:
        return []
    # Match a delimited alternative vendor list, not arbitrary prose.
    match = re.search(r"\b(?:Top|Best)\s+.+?\balternatives\b\s*[·•:]\s*(.+)", snippet, re.I)
    if not match:
        return []
    names = [re.sub(r"\s*\([^)]*\)$", "", n).strip(" .") for n in re.split(r"\s*[·•;]\s*", match[1])]
    return [(n, scopes) for n in names if _valid_external_name(company, n)]


def clauses(text):
    # Never use another result on a press-listing page as evidence for this claim.
    return [x.strip() for x in re.split(r"\s*…\s*|\s*\.{3,}\s*|(?<=[!?;])\s+|(?<=[a-z0-9]\.)\s+(?=[A-Z])", text) if x.strip()]


def host(url):
    try:
        return (urlsplit(url).hostname or "").casefold().removeprefix("www.")
    except ValueError:
        return ""


def domain(url):
    h = host(url).split(".")
    if len(h) >= 3 and ".".join(h[-2:]) in {"co.uk", "com.au", "co.in", "com.br", "co.jp", "gov.uk", "com.sg", "co.za"}:
        return ".".join(h[-3:])
    return ".".join(h[-2:])


def is_authority(url):
    h = host(url)
    return any(h == d or h.endswith("." + d) for d in _GOV_DOMAINS)


def individual_article(source):
    path = urlsplit(source.get("url", "")).path.rstrip("/").lower()
    # Generic navigation, directory, category and search pages are discovery only.
    return bool(path and path not in {"/news", "/press", "/press-releases", "/newsroom", "/customer", "/blog", "/partners", "/search"} and not re.search(r"/(?:category|tag|search|archive)(?:/|$)", path) and not re.search(r"\b(?:latest news and announcements|latest updates and announcements|news and press releases)\b", source.get("title",""), re.I))


def joint_announcement_names(company, title):
    """Extract co-announcing entities from a first-party headline."""
    # Brand-qualified divisions are common in joint announcements. Keep the
    # actual named counterparty and allow the researched company's service name.
    entity = "(?i:" + name_pattern(company) + r"(?:\s+(?:Cloud(?: Platform)?|Services|Technology|Technologies|Enterprise|Group))?)"
    org = r"[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,4}"
    verb = r"(?i:announce|announced|announces|launch|launches|launched|introduce|introduced|introduces|unveil|unveiled|unveils)"
    patterns = (rf"^{entity}\s+and\s+({org})\s+{verb}\b", rf"^({org})\s+and\s+{entity}\s+{verb}\b")
    return [m[1] for p in patterns for m in re.finditer(p, title) if _valid_external_name(company, m[1])]


def source_ref(source, quote):
    return {"source_id": source["id"], "source_url": source["url"], "evidence_quote": quote[:1000]}


def discover_segments(company, sources):
    found = defaultdict(list)
    for src in sources:
        if src.get("topic") not in {"overview", "segments", "strategy", "profile", "products"}:
            continue
        for clause in clauses(src.get("snippet", "")):
            # Require the company's own activities, not an article mentioning a competitor.
            subject = re.search(name_pattern(company) + r"(?:'s|’s)?\s+(?:is|operates|develops|offers|provides|sells|manufactures|specializes|focuses|business|products|services|has|includes)", clause, re.I)
            # Product/segment reports often place the company in the document
            # title, then enumerate its offerings without repeating the name.
            if not subject and not (src.get("topic") in {"segments", "products"} and mention(company, src.get("title", "")) and re.search(r"\b(?:products?|services?|segments?|offerings?|business|platforms?|includes?|revenue)\b", src.get("title", "") + " " + clause, re.I)):
                continue
            if re.search(r"\b(?:competitors?|rivals?|competes with|partners with|unlike)\b", clause, re.I):
                continue
            for label, pattern in SEGMENTS.items():
                exact_product = (seg := _norm(clause).strip(" .")) in {"search", "cloud"}
                if re.search(pattern, clause[subject.start():] if subject else clause, re.I) or (exact_product and (label, seg) in {("Search engines", "search"), ("Cloud computing", "cloud")}):
                    found[label].append((src, clause))
    ordered = sorted(found, key=lambda s: (-len({domain(r["url"]) for r, _ in found[s]}), list(SEGMENTS).index(s)))
    return [{"name": label, **source_ref(*found[label][0])} for label in ordered[:5]]


def candidate_pairs(company, sources, segments, topic):
    """Generate names from retrieved language, never from a fixed competitor list."""
    by_name = {}
    for src in sources:
        if src.get("topic") != topic:
            continue
        for text in [src.get("title", ""), *clauses(src.get("snippet", ""))]:
            # Title and snippet must be treated as separate excerpts.
            names = _relationship_pairs(company, text, topic)
            if topic == "partners" and src.get("joint_names"):
                names.extend(src["joint_names"])
            # Capture direct joint-subject competition and modern press-release phrasing.
            org = r"[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,4}"
            entity = "(?i:" + name_pattern(company) + ")"
            if topic == "competitors":
                names.extend(market_participants(company, text))
                names.extend(n for n, _ in category_alternatives(company, src))
                for pattern in (rf"{entity}\s+and\s+({org})\s+(?i:compete|are competitors|are rivals)", rf"({org})\s+and\s+{entity}\s+(?i:compete|are competitors|are rivals)"):
                    names.extend(m[1] for m in re.finditer(pattern, text))
                named_list = re.search(rf"(?i:(?:top |main |major )?competitors (?:of|to|for))\s+{entity}\s*(?i:(?:include|are|:))\s*(.+)", text)
                if named_list:
                    body = re.split(r"\s+(?:in|across|for|which|including)\b|[;!?]", named_list[1], maxsplit=1, flags=re.I)[0]
                    names.extend(s.strip(" .") for s in re.split(r",\s*|\s+and\s+", body))
            else:
                verb = r"(?i:forms?|formed|announces?|announced|expands?|expanded|launches?|launched)\s+(?i:a |an |their )?(?i:new |strategic )?(?i:partnership|collaboration|alliance)\s+(?i:with)"
                for pattern in (rf"({org})\s+{verb}\s+{entity}", rf"{entity}\s+{verb}\s+({org})"):
                    names.extend(m[1] for m in re.finditer(pattern, text))
            for name in names:
                name = re.sub(r"\s+(?:Announces?|Announced|Expands?|Expanded|Launches?|Launched|Forms?|Formed)$", "", name, flags=re.I).strip()
                if not _valid_external_name(company, name):
                    continue
                key = _relationship_key(name)
                item = by_name.setdefault(key, {"name": name, "segments": set(), "domains": set(), "sources": [], "primary_joint": False, "market_comparison": False})
                if topic == "competitors" and (any(_relationship_key(n) == key for n in market_participants(company, text)) or any(_relationship_key(n) == key for n, _ in category_alternatives(company, src))):
                    item["market_comparison"] = True
                if src.get("joint_names") and any(_relationship_key(n) == key for n in src["joint_names"]):
                    item["primary_joint"] = True
                for segment in segments:
                    if re.search(SEGMENTS[segment], text, re.I):
                        item["segments"].add(segment)
                for alt_name, scopes in category_alternatives(company, src) if topic == "competitors" else []:
                    if _relationship_key(alt_name) == key:
                        item["segments"].update(scopes)
                item["domains"].add(domain(src["url"]))
                item["sources"].append(src)
    # Prefer sector-derived and independently repeated names, over generic lists.
    return sorted(by_name.values(), key=lambda r: (-r["primary_joint"], -r["market_comparison"], -bool(r["segments"]), -len(r["domains"]), -len(r["sources"])))


def _explicit_pair(company, candidate, text, topic):
    if not mention(company, text) or not mention(candidate, text):
        return False
    if re.search(r"\b(?:not (?:a|an|direct|considered)|no longer|unrelated|rumou?red|potential partnership|may partner)\b", text, re.I):
        return False
    if any(_relationship_key(n) == _relationship_key(candidate) for n in _relationship_pairs(company, text, topic)):
        return True
    a, b = name_pattern(company), name_pattern(candidate)
    if _relationship_key(company) in {"google", "alphabet"}:
        a = r"(?<!\w)(?:Google(?: Cloud| LLC)?|Alphabet(?: Inc\.?)?)(?!\w)"
    verb = r"(?:compete|are competitors|are rivals|are competing)" if topic == "competitors" else r"(?:announc\w*|form\w*|expand\w*)\s+(?:a |an |their )?(?:strategic )?(?:partnership|collaboration|alliance)"
    if re.search(rf"(?:{a}\s+and\s+{b}|{b}\s+and\s+{a})\s+{verb}\b", text, re.I):
        return True
    if topic == "partners":
        press_verb = r"(?:forms?|formed|announces?|announced|expands?|expanded|launches?|launched)\s+(?:a |an |their )?(?:new |strategic |expanded |extended )?(?:partnership|collaboration|alliance)\s+with"
        return bool(re.search(rf"(?:{a}\s+{press_verb}\s+{b}|{b}\s+{press_verb}\s+{a})", text, re.I))
    # Explicit same-market positioning can establish overlap without the word competitor.
    if re.search(r"\b(?:market share|market leaders|leading (?:cloud|technology|search|advertising) providers|top (?:cloud|search|advertising) providers|largest providers)\b", text, re.I) and re.search(rf"(?:{a}\s*(?:,|and)\s*{b}|{b}\s*(?:,|and)\s*{a})", text, re.I):
        return True
    if any(_relationship_key(n) == _relationship_key(candidate) for n in market_participants(company, text)):
        return True
    return False


def product_owner_candidate(product, raw, rows):
    """Return a candidate parent only when the product ownership is explicitly reported."""
    kg = raw.get("knowledgeGraph") or {}
    if not re.search(r"\b(?:product|service|platform|application|software|brand|search engine|mobile app|video game)\b", str(kg.get("type", "")), re.I):
        return None
    if re.search(r"\b(?:company|corporation|organization|provider|firm)\b", str(kg.get("type", "")), re.I):
        return None
    label = str(kg.get("title", ""))
    if not mention(product, label):
        return None
    for src in rows:
        for text in clauses(src.get("snippet", "")):
            if not mention(product, text):
                continue
            match = re.search(r"\b(?:developed|owned|operated|provided|offered) by\s+([A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,3})", text)
            if match:
                owner = match[1].strip(" .")
                if _relationship_key(owner) != _relationship_key(product):
                    return {"owner": owner, "product": product, "source": src, "quote": text}
    return None


def company_identity(name, result):
    """A matching knowledge-graph entity is evidence of the legal/organizational identity."""
    kg = result.get("knowledgeGraph") or {}
    label = str(kg.get("title", ""))
    kind = str(kg.get("type", "")) + " " + str(kg.get("description", ""))
    if not label or _relationship_key(label) != _relationship_key(name):
        return None
    entity_type = str(kg.get("type", ""))
    if re.search(r"\b(?:product|service|platform|software|application|brand|search engine|mobile app|video game)\b", entity_type, re.I) and not re.search(r"\b(?:company|corporation|organization|provider|firm)\b", entity_type, re.I):
        return None
    if re.search(r"\b(?:company|corporation|organization|organisation|agency|institution|firm|bank|manufacturer|provider|business|university|laboratory)\b", kind, re.I):
        return {"name": label, "website": str(kg.get("website", "")), "kind": str(kg.get("type", "")), "image": str(kg.get("imageUrl", ""))}
    return None


def identity_from_excerpts(name, sources):
    matches = []
    for source in sources:
        for text in clauses(source.get("snippet", "")):
            if re.search(name_pattern(name) + r"\s+is\s+(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,5}(?:company|corporation|organization|organisation|firm|bank|manufacturer|agency|laboratory)\b", text, re.I) and not re.search(r"\b(?:product|service|platform|developed by|owned by)\b", text, re.I):
                matches.append(source)
                break
    if len({domain(s["url"]) for s in matches}) >= 2:
        return {"name": name, "website": "", "kind": "corroborated organization profile"}
    return None


def verified_numeric_fallback(company, sources, company_site=""):
    """Non-SEC metrics require a linked primary source or corroborating public domains."""
    from profile_data import extract_profile, _financial_candidate
    buckets = defaultdict(list)
    official_domain = domain(company_site)
    for src in sources:
        topic = src.get("topic")
        if topic not in {"overview", "profile", "employees", "revenue", "funding"}:
            continue
        text = src.get("snippet", "")
        first_party = bool(official_domain and domain(src["url"]) == official_domain and mention(company, src.get("title", "") + " " + text))
        # An issuer-identifying annual report title establishes context; a random
        # third-party page title alone does not.
        for clause in clauses(text):
            if not (first_party or mention(company, clause)):
                continue
            if not re.search(r"\b(?:revenue|net income|net profit|employees|workforce|headcount|raised|funding)\b", clause, re.I):
                continue
            scoped = {**src, "snippet": clause}
            employee = extract_profile(company, {"sources": [scoped]})["fields"].get("employees")
            if employee:
                buckets[("employees", employee.get("period_end") or "undated")].append((employee, first_party))
            for metric in ("revenue", "net_income", "amount"):
                if (metric == "amount") != (topic == "funding"):
                    continue
                row = _financial_candidate(scoped, metric)
                if row:
                    buckets[(metric, row["year"])].append((row, first_party))
    selected = defaultdict(list)
    for (metric, period), items in buckets.items():
        groups = defaultdict(list)
        for row, primary in items:
            key = (row.get("normalized", row["value"]), row.get("currency"))
            groups[key].append((row, primary))
        eligible = []
        for key, group in groups.items():
            domains = {domain(r["source_url"]) for r, _ in group}
            primary = any(p for _, p in group)
            # Never combine ambiguous dollar denominations across publishers.
            if primary or (len(domains) >= 2 and key[1] != "dollar_unspecified"):
                eligible.append(group)
        if len(eligible) != 1:
            continue
        group = eligible[0]
        # A conflict from another eligible/primary claim is not silently ignored.
        if any(p for other in groups.values() if other is not group for _, p in other):
            continue
        row = sorted(group, key=lambda item: not item[1])[0][0]
        row = {**row, "verification": "primary_source_excerpt" if any(p for _, p in group) else "corroborated_excerpts",
               "supporting_sources": [{k: r[k] for k in ("source_id", "source_url", "evidence_quote")} for r, _ in group[:4]]}
        selected[metric].append(row)
    output = {"fields": {}, "revenue_trend": [], "net_income_trend": [], "funding_history": []}
    for metric, rows in selected.items():
        if metric == "employees":
            rows.sort(key=lambda r: r.get("period_end") or "")
            output["fields"][metric] = rows[-1]
            continue
        rows.sort(key=lambda r: r["year"])
        latest = rows[-1]
        if metric != "amount":
            output["fields"][metric] = latest
        label = {"revenue": "revenue_trend", "net_income": "net_income_trend", "amount": "funding_history"}[metric]
        output[label] = [{k: r[k] for k in ("year", metric, "currency", "unit", "source_id", "source_url", "evidence_quote", "verification", "supporting_sources")}
                         for r in rows if r["currency"] == latest["currency"] and (r["currency"] != "dollar_unspecified" or domain(r["source_url"]) == domain(latest["source_url"]))][-5:]
    return output


def profile_intelligence(company, sources, company_site=""):
    overview = []
    developments = []
    facts = defaultdict(list)
    entity = "(?i:" + name_pattern(company) + ")"
    for src in sources:
        if src.get("topic") in {"overview", "segments", "profile", "leadership", "headquarters", "products", "founding", "identity_profile"}:
            for clause in clauses(src.get("snippet", "")):
                # Field names and the actual company must be bound in the same clause.
                if re.search(r"\b(?:former CEO|former chief executive|previous CEO|previous chief executive|ex-CEO)\b", clause, re.I):
                    continue
                hq = re.search(entity + r"\s+(?i:(?:is |was )?headquartered in)\s+([A-Z][\w .'-]{1,45}(?:,\s*[A-Z][\w .'-]{1,35})?)", clause)
                founded = re.search(entity + r"\s+(?:was |is )?(?:founded|established) in\s+((?:18|19|20)\d{2})", clause, re.I)
                if not founded:
                    founded = re.search(r"\b(?:founded|established) in\s+((?:18|19|20)\d{2})\s*,?\s+" + entity, clause, re.I)
                if not founded:
                    founded = re.search(entity + r"\s+(?:is|was)\s+(?:an?\s+)?(?:[\w-]+\s+){0,7}(?:company|corporation|firm|business)\s+(?:that was\s+)?founded\s+(?:in|on)\s+(?:[A-Za-z]+\s+\d{1,2},?\s+)?((?:18|19|20)\d{2})", clause, re.I)
                if not founded and mention(company, src.get("title", "")) and mention(company, clause):
                    founded = re.match(r"(?:Founded|Established)\s+(?:in|on)\s+(?:[A-Za-z]+\s+\d{1,2},?\s+)?((?:18|19|20)\d{2})\b", clause, re.I)
                if not founded:
                    founded = re.search(r"\b((?:18|19|20)\d{2})\s+[-–:|]?\s*" + entity + r"\s+(?:was )?founded\b", clause, re.I)
                if not founded and src.get("topic") == "founding" and mention(company, src.get("title", "")):
                    founded = re.search(r"\b(?:founded|established)\s*[:–-]\s*((?:18|19|20)\d{2})", clause, re.I)
                    if not founded:
                        founded = re.search(entity + r"\s+founded\s*[|–:-]\s*(?:[A-Za-z]+\s+\d{1,2},?\s+)?((?:18|19|20)\d{2})\b", src.get("title", ""), re.I)
                ceo = re.search(entity + r"(?:'s|’s)\s+(?:CEO|Chief Executive Officer)\s+(?:is\s+)?[:–-]?\s*([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})", clause)
                if not ceo:
                    ceo = re.search(r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\s+(?:is|serves as)\s+(?:the\s+)?(?:CEO|Chief Executive Officer)\s+of\s+" + entity, clause)
                if not ceo and src.get("topic") == "leadership" and mention(company, src.get("title", "")):
                    ceo = re.search(r"(?i:\b(?:CEO|Chief Executive Officer)\s*[:–-]\s*)([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})", clause)
                    if not ceo and re.search(r"(?i:(?:CEO|Chief Executive Officer)\s+of\s+)" + entity, clause):
                        ceo = re.match(r"([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\s*[-–|:]", src.get("title", ""))
                if not hq and src.get("topic") == "headquarters" and mention(company, src.get("title", "")):
                    hq = re.search(r"(?i:\b(?:headquarters|headquartered in|based in)\s*[:–-]?\s*)([A-Z][\w .'-]{1,45}(?:,\s*[A-Z][\w .'-]{1,35})?)", clause)
                if hq:
                    value = re.split(r"\s+(?:and|with|which|where|was|is|has)\b", hq[1], maxsplit=1)[0].rstrip(" .")
                    facts["headquarters"].append({"value": value, **source_ref(src, clause)})
                if founded:
                    facts["founded"].append({"value": founded[1], **source_ref(src, clause)})
                if ceo:
                    facts["ceo"].append({"value": ceo[1], **source_ref(src, clause)})
                if re.search(name_pattern(company) + r"\s+(?:is|operates|provides|develops|manufactures|offers|specializes|creates|builds|makes|designs|sells)\b", clause, re.I) and len(clause) >= 35 and not re.search(r"\b(?:competitors?|rivals?|partners with|headquarters|headquartered|corporate address|located at|office address|postal address|phone number|equal opportunity|affirmative action|employer|careers|job openings|hiring)\b", clause, re.I) and not re.search(r"\b(?:and|or|with|for|the|to|of)\s*\.?$", clause, re.I):
                    # Keep a complete sentence when available; explicitly mark
                    # an excerpt that ends at the search provider's cutoff.
                    trimmed = clause[:500].rstrip()
                    complete = len(clause) <= 500 and bool(re.search(r"[.!?]$", trimmed)) and not trimmed.endswith("...")
                    overview.append({"text": trimmed if complete else trimmed.rstrip(" .…") + "…", "complete_sentence": complete, **source_ref(src, clause)})
        if src.get("topic") == "developments" and individual_article(src):
            text = src.get("title", "")
            if (mention(company, text) or mention(company, src.get("snippet", ""))) and (src.get("date") or re.search(r"\b(?:announces?|announced|launches?|launched|expands?|expanded|acquires?|acquired|reports?|reported|introduces?|introduced|opens?|opened|invests?|invested|unveils?|releases?|updates?|new|rolls out)\b", text, re.I)):
                developments.append({"title": text[:200], "reported_date": src.get("date") or None, **source_ref(src, src.get("snippet", ""))})
    seen = set()
    developments = [r for r in developments if not (r["title"].casefold() in seen or seen.add(r["title"].casefold()))]
    selected = {}
    official_domain = domain(company_site)
    for key, rows in facts.items():
        primary = [r for r in rows if official_domain and domain(r["source_url"]) == official_domain]
        if primary:
            rows = primary
        shortest = min(rows, key=lambda r: len(r["value"]))
        base = _norm(shortest["value"]).rstrip(" .")
        if all(_norm(r["value"]).rstrip(" .") == base or (key == "headquarters" and _norm(r["value"]).startswith(base + ",")) for r in rows):
            selected[key] = shortest
    # Do not complete a cut-off search excerpt by guessing its missing words.
    overview = [r for r in overview if r["complete_sentence"]]
    overview.sort(key=lambda r: (-bool(any(segment_match(seg, r["text"]) for seg in SEGMENTS)), not (official_domain and domain(r["source_url"]) == official_domain), -sum(segment_match(seg, r["text"]) for seg in SEGMENTS)))
    return {"company_overview": overview[0] if overview else None, "recent_developments": developments[:4], "profile_fields": selected}


def _partner_type(text):
    if re.search(r"\b(?:government|military|air force|public sector|federal|agency)\b", text, re.I):
        return "Government collaboration"
    if re.search(r"\b(?:is a customer|became a customer|as a customer|deploys|adopts|selects|chooses)\b", text, re.I):
        return "Enterprise customer"
    if re.search(r"\b(?:strategic partnership|strategic alliance)\b", text, re.I):
        return "Strategic partner"
    if re.search(r"\b(?:technology|cloud|software|AI|integration)\b", text, re.I):
        return "Technology collaboration"
    return "Reported collaboration"


def verify_relationship(company, candidate, sources, segments, topic, identity=None, company_site="", allow_reported=False):
    """Accept a direct, scoped relationship backed by independent domains or primary evidence.

    Sources remain search excerpts; this is corroboration, not full-page verification.
    """
    if not _valid_external_name(company, candidate) or not identity or not _valid_external_name(company, identity["name"]):
        return None
    if topic == "competitors" and not segments:
        return None
    accepted = defaultdict(list)
    for src in sources:
        if src.get("topic") != topic:
            continue
        if topic == "partners" and not individual_article(src):
            continue
        if topic == "competitors":
            for name, scopes in category_alternatives(company, src):
                if _relationship_key(name) == _relationship_key(candidate):
                    for seg in scopes:
                        if seg in segments:
                            accepted[seg].append((src, src.get("snippet", "")))
        for text in [src.get("title", ""), *clauses(src.get("snippet", ""))]:
            direct_joint = topic == "partners" and text == src.get("title", "") and any(_relationship_key(n) == _relationship_key(candidate) for n in src.get("joint_names", []))
            if not direct_joint and not _explicit_pair(company, candidate, text, topic):
                continue
            if topic == "competitors":
                for seg in segments:
                    if segment_match(seg, text):
                        accepted[seg].append((src, text))
            else:
                accepted["partnership"].append((src, text))
    supported = []
    for segment, rows in accepted.items():
        independent = {domain(s["url"]) for s, _ in rows if domain(s["url"])}
        official_hosts = {domain(company_site), domain(identity.get("website", ""))} - {""}
        primary = any(is_authority(s["url"]) or (topic == "partners" and domain(s["url"]) in official_hosts) for s, _ in rows)
        corroborated = len(independent) >= 2 and len({_norm(q) for _, q in rows}) >= 2
        direct_single = allow_reported and (topic == "partners" or any(re.search(r"\b(?:competes with|compete in|competes in|are competitors|are rivals|faces competition from)\b", q, re.I) or any(_relationship_key(n) == _relationship_key(candidate) for n in market_participants(company, q)) or any(_relationship_key(n) == _relationship_key(candidate) for n, _ in category_alternatives(company, s)) for s, q in rows))
        if corroborated or primary or direct_single:
            supported.append((segment, rows, primary, corroborated))
    if not supported:
        return None
    best = sorted(supported, key=lambda x: (-x[2], -len({domain(s["url"]) for s, _ in x[1]})))[0]
    rows = best[1]
    rows.sort(key=lambda r: (not is_authority(r[0]["url"]), not individual_article(r[0]), -len(r[1])))
    src, quote = rows[0]
    refs, seen = [], set()
    for _, support_rows, _, _ in supported:
        for ss, qq in support_rows:
            token = (ss["id"], qq)
            if token not in seen:
                refs.append(source_ref(ss, qq))
                seen.add(token)
    return {"name": identity["name"], **source_ref(src, quote), "evidence": refs[:8],
            "segments": [s for s, _, _, _ in supported if s != "partnership"],
            "relationship_type": _partner_type(quote) if topic == "partners" else "Business-segment competitor",
            "reported_date": src.get("date") or None,
            "confidence": "primary_source" if best[2] else "corroborated_excerpts" if best[3] else "reported_single_source",
            "relationship_version": 6, "quality_version": 8, "kind": "search_excerpt",
            **({"product": identity["product"], "ownership_evidence": identity["ownership_evidence"]} if identity.get("product") and identity.get("ownership_evidence") else {})}
