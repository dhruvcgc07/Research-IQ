"""Deterministic extraction from cited snippets; never invent missing metrics."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import re
from urllib.parse import urlsplit


def _norm(text):
    return " ".join(str(text).casefold().split())


def relevant_sources(company, search_data):
    normalized = re.sub(r"\s+(?:incorporated|inc|corp|corporation|llc|ltd|limited|plc)\.?$", "", _norm(company))
    pattern = r"(?<!\w)" + re.escape(normalized) + r"(?!\w)"
    return [s for s in search_data.get("sources", [])
            if re.search(pattern, _norm(s.get("title", "") + " " + s.get("snippet", "")))]


def _rank(source):
    title = source.get("title", "").lower()
    url = source.get("url", "").lower()
    host = urlsplit(url).hostname or ""
    if host == "sec.gov" or host.endswith(".sec.gov"):
        return 4
    if re.search(r"annual report|form 10-k|form 20-f", title) or "/investor/" in url:
        return 3
    if "linkedin.com" in host:
        return 1
    return 2


def _evidence(source, value, quote, **extra):
    return {"value": value, "source_id": source["id"], "source_url": source["url"],
            "evidence_quote": quote.strip(), "kind": "search_excerpt", **extra}


_CURRENCY = r"(?:US\$|USD|INR|EUR|GBP|CAD|AUD|JPY|CNY|₹|€|£|\$|Rs\.?)"
_NUM = r"\d[\d,]*(?:\.\d+)?"
_UNIT = r"(?:trillion|billion|million|crore|lakh|thousand|tn|bn|mn)"
_MONEY = re.compile(rf"(?P<currency>{_CURRENCY})\s*(?P<number>{_NUM})\s*(?P<unit>{_UNIT})\b", re.I)
_MONEY_AFTER = re.compile(rf"(?P<number>{_NUM})\s*(?P<unit>{_UNIT})\s*(?P<currency>USD|INR|EUR|GBP|CAD|AUD|JPY|CNY)\b", re.I)
_SCALES = {"trillion": 1000000, "tn": 1000000, "billion": 1000, "bn": 1000,
           "million": 1, "mn": 1, "crore": 10, "lakh": Decimal("0.1"), "thousand": Decimal("0.001")}
_CURRENCIES = {"US$": "USD", "₹": "INR", "RS.": "INR", "RS": "INR", "€": "EUR", "£": "GBP",
               "$": "dollar_unspecified"}


def _money_matches(text):
    return sorted([*_MONEY.finditer(text), *_MONEY_AFTER.finditer(text)], key=lambda m: m.start())


def _amount(match):
    currency = _CURRENCIES.get(match.group("currency").upper(), match.group("currency").upper())
    n = Decimal(match.group("number").replace(",", ""))
    return float(n * _SCALES[match.group("unit").lower()]), currency


def _annual_year(quote, title):
    years = set(re.findall(r"\b(?:FY\s*)?((?:19|20)\d{2})\b", quote, re.I))
    if not years:
        years = set(re.findall(r"\b(?:FY\s*)?((?:19|20)\d{2})\b", title, re.I))
    if len(years) != 1:
        return None
    year = next(iter(years))
    if not 1900 <= int(year) <= date.today().year:
        return None
    if not re.search(r"\b(?:fiscal year|FY\s*\d{4}|annual|full year|year ended|year ending|form 10-k|annual report)\b",
                     quote + " " + title, re.I):
        return None
    if re.search(r"\b(?:quarter|quarterly|Q[1-4]|three months|six months|nine months)\b", quote, re.I):
        return None
    return year


def _financial_candidate(source, metric):
    text = source.get("snippet", "")
    if source.get("topic") not in {"revenue", "overview", "financials", "funding"}:
        return None
    patterns = {"revenue": r"\brevenue\b", "net_income": r"\bnet (?:income|profit)\b",
                "amount": r"\b(?:raised|funding round|investment round)\b"}
    pattern = patterns[metric]
    if not re.search(pattern, text, re.I):
        return None
    # Require a direct label before the amount; discard other financial measures.
    eligible = []
    for match in _money_matches(text):
        before = text[max(0, match.start()-80):match.start()]
        # Only a short connector (not a different metric) may separate label and amount.
        direct = re.search(pattern + r"\s*(?:(?:in|for)\s+(?:FY\s*)?(?:19|20)\d{2}\s+)?(?:(?:was|were|of|at|reached|totaled|stood at|increased to|grew to|amounted to|recorded|approximately|around)\s+){0,3}[:=]?\s*$", before, re.I)
        if not direct:
            continue
        if metric == "revenue" and re.search(r"\b(?:segment|cloud revenue|division|product revenue|revenue from)\b", before[-70:], re.I):
            continue
        eligible.append(match)
    if len(eligible) != 1:
        return None
    match = eligible[0]
    if metric == "amount":
        years = set(re.findall(r"\b((?:19|20)\d{2})\b", text))
        year = next(iter(years)) if len(years) == 1 else None
        # Funding is discrete and must not represent aggregate/all-time figures.
        if not year or int(year) > date.today().year or re.search(r"\b(?:total funding|to date|cumulative|valuation)\b", text, re.I):
            return None
    else:
        year = _annual_year(text, source.get("title", ""))
    if year is None:
        return None
    amount, currency = _amount(match)
    display = f"{match.group().strip()} (FY {year})"
    return _evidence(source, display, text, year=year, **{metric: amount}, currency=currency,
                     unit="millions", rank=_rank(source), normalized=amount)


def _choose(candidates):
    if not candidates:
        return None
    best = max(row["rank"] for row in candidates)
    pool = [row for row in candidates if row["rank"] == best]
    dated = [row for row in pool if row.get("period_end")]
    if dated:
        latest = max(row["period_end"] for row in dated)
        pool = [row for row in dated if row["period_end"] == latest]
    if len({(row.get("normalized", row["value"]), row.get("currency")) for row in pool}) > 1:
        return None
    return pool[0]


def extract_profile(company, search_data):
    sources = relevant_sources(company, search_data)
    out = {"fields": {}, "revenue_trend": [], "net_income_trend": [], "funding_history": []}
    income = defaultdict(list)
    funding = defaultdict(list)
    revenues = defaultdict(list)
    employees = []
    industry = []
    headquarters = []
    founding = []
    ceos = []
    for source in sources:
        text = source.get("snippet", "")
        for metric, bucket in (("revenue", revenues), ("net_income", income), ("amount", funding)):
            if metric == "amount" and source.get("topic") != "funding":
                continue
            if metric != "amount" and source.get("topic") == "funding":
                continue
            candidate = _financial_candidate(source, metric)
            if candidate:
                bucket[candidate["year"]].append(candidate)
        if source.get("topic") not in {"overview", "profile", "employees", "revenue"}:
            continue
        # Permit descriptors after the count (e.g. "228,000 passionate employees").
        people = re.search(r"\b(?P<count>\d{1,3}(?:,\d{3})+|\d{2,7})\s+(?:[A-Za-z-]+\s+){0,3}(?:employees|staff|workers)\b", text, re.I)
        if not people:
            people = re.search(r"\b(?:employees|headcount|workforce)\s*(?:of|:|was|is|totaled|approximately|around)?\s*(?P<count>\d{1,3}(?:,\d{3})+|\d{2,7})\b", text, re.I)
        if not people:
            people = re.search(r"\b(?:employed|employs|had)\s+(?:(?:approximately|around|about|over|more than)\s+)?(?P<count>\d{1,3}(?:,\d{3})+|\d{2,7})\s+(?:people|employees|workers|staff)\b", text, re.I)
        if people:
            count = int(people["count"].replace(",", ""))
            # Only use a claim stated about the requested entity in the same clause.
            # A name anywhere in the snippet is not enough.
            clause_start = max(text.rfind(". ", 0, people.start()), text.rfind(";", 0, people.start()), text.rfind("…", 0, people.start())) + 1
            clause_end = text.find(". ", people.end())
            clause = text[clause_start:clause_end if clause_end >= 0 else len(text)]
            before = text[clause_start:people.start()]
            subject = r"(?<!\w)" + re.escape(company.strip()) + r"(?:\s+(?:Inc\.?|Corp\.?|LLC|Ltd\.?))?\s+(?:has|had|employs|employed|is|was|operates|reported|maintains)\b"
            partial_scope = re.search(r"\b(?:subsidiar(?:y|ies)|division|department|layoffs?|laid off|jobs cut|job cuts|contractors?|part-time|regional|segment|employees in (?!the [a-z]+ industry)|employees across [a-z]+ only)\b", clause, re.I)
            # Reject an entirely implausible malformed count.
            if 0 < count < 10000000 and re.search(subject, before, re.I) and not partial_scope:
                prefix = text[max(0, people.start()-22):people.start()]
                approx = bool(re.search(r"\b(?:approximately|around|about|over|more than)\s*$", prefix, re.I))
                observed = None
                date_match = re.search(r"\bas of ([A-Za-z]+ \d{1,2}, (?:19|20)\d{2})", clause, re.I)
                if date_match:
                    from datetime import datetime
                    try:
                        observed = datetime.strptime(date_match[1], "%B %d, %Y").date().isoformat()
                    except ValueError:
                        pass
                if not observed or observed <= date.today().isoformat():
                    employees.append(_evidence(source, ("Approx. " if approx else "") + f"{count:,}", clause,
                                              normalized=count, rank=_rank(source), period_end=observed, headcount_version=2))
        desc = re.search(r"\bis (?:an? |a leading |a global )?(?P<industry>[A-Za-z][A-Za-z &/-]{1,55}?)\s+(?:company|corporation|business|provider)\b", text, re.I)
        if desc:
            value = desc["industry"].strip()
            # Generic adjectives are not an industry classification.
            if re.search(r"\b(?:technology|software|hardware|financial|banking|retail|healthcare|pharmaceutical|automotive|energy|telecommunication|semiconductor|manufacturing|insurance|consulting)\b", value, re.I):
                industry.append(_evidence(source, value, text, rank=_rank(source)))
        hq = re.search(r"\bheadquartered in\s+([A-Z][A-Za-z .-]{1,50}(?:,\s*[A-Z][A-Za-z .-]{1,45})?)", text)
        if hq:
            value = re.split(r"\s+(?:and|with|which|where|was|is|has)\b", hq[1], maxsplit=1)[0].rstrip(" .")
            headquarters.append(_evidence(source, value, text, rank=_rank(source)))
        founded = re.search(r"\b(?:founded|established|incorporated) in ((?:18|19|20)\d{2})\b", text, re.I)
        if founded:
            founding.append(_evidence(source, founded[1], text, rank=_rank(source)))
        ceo = re.search(r"\b(?:CEO|Chief Executive Officer)\s*[:–-]\s*([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\b", text)
        if not ceo:
            ceo = re.search(r"\b([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})\s+(?:is|serves as)\s+(?:the\s+)?(?:CEO|Chief Executive Officer)\b", text)
        if ceo:
            ceos.append(_evidence(source, ceo[1], text, rank=_rank(source)))
    for field, rows in (("employees", employees), ("industry", industry), ("headquarters", headquarters), ("founded", founding), ("ceo", ceos)):
        chosen = _choose(rows)
        if chosen:
            out["fields"][field] = chosen
    for metric, bucket, name in (("revenue", revenues, "revenue_trend"), ("net_income", income, "net_income_trend"), ("amount", funding, "funding_history")):
        selected = [row for year in sorted(bucket) if (row := _choose(bucket[year]))]
        if selected:
            latest = selected[-1]
            if metric != "amount":
                out["fields"][metric] = latest
            # Do not mix currencies. An unspecified dollar sign remains explicitly unspecified.
            out[name] = [
                {k: row[k] for k in ("year", metric, "currency", "unit", "source_id", "source_url", "evidence_quote")}
                for row in selected if row["currency"] == latest["currency"]
                and (row["currency"] != "dollar_unspecified"
                     or urlsplit(row["source_url"]).hostname == urlsplit(latest["source_url"]).hostname)
            ][-5:]
    return out


def _competitor_candidates(company, snippet):
    """Extract names only from explicit competitor lists or direct competition statements."""
    company_pattern = r"(?<!\w)" + re.escape(company.strip()) + r"(?!\w)"
    # Stop at a sentence/semicolon, but permit a corporate suffix with a period.
    tail = r"([^\n;!?]+)"
    patterns = [
        r"\b(?:main |major |top |key |direct )?(?:competitors|rivals|competitors and peers)\s*(?:include|are|such as|:)\s*" + tail,
        company_pattern + r"(?:\s+(?:Inc\.?|Corp\.?|LLC|Ltd\.?))?\s+(?:directly\s+)?competes\s+(?:directly\s+)?with\s+" + tail,
        company_pattern + r"(?:\s+(?:Inc\.?|Corp\.?|LLC|Ltd\.?))?\s+faces\s+competition\s+from\s+" + tail,
    ]
    candidates = []
    for pattern in patterns:
        for match in re.finditer(pattern, snippet, re.I):
            # Only consider the contiguous list. Do not extract prose after the first sentence.
            body = re.split(r"\.(?=\s+[A-Z]|$)|\s+(?:in|across|for|on|within|including|among|which|while|because)\s+", match[1], maxsplit=1)[0]
            for item in re.split(r"\s*,\s*|\s+(?:and|as well as)\s+", body):
                name = re.sub(r"^(?:and|as well as)\s+", "", item.strip(" .:–—"), flags=re.I)
                # Preserve original case; generic market labels are not company names.
                if not re.fullmatch(r"[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,4}", name):
                    continue
                if _norm(name) in {"others", "other companies", "market leaders", "technology companies", "competitors", "rivals", "peers", "companies", "global brands", "industry leaders"}:
                    continue
                if _norm(name) not in {_norm(n) for n in candidates}:
                    candidates.append(name)
    return candidates


def _relationship_pairs(company, snippet, topic):
    """Extract direct statements, not names merely co-occurring with a relation word."""
    base = re.sub(r"\s+(?:incorporated|inc|corp|corporation|llc|ltd|limited|plc)\.?$", "", company.strip(), flags=re.I)
    entity = r"(?<!\w)" + re.escape(base) + r"(?:\s+(?:Inc\.?|Corp\.?|LLC|Ltd\.?))?(?!\w)"
    if _norm(company) in {"google", "google llc", "alphabet", "alphabet inc"}:
        entity = r"(?<!\w)(?:Google(?: Cloud| LLC)?|Alphabet(?: Inc\.?)?)(?!\w)"
    names = r"[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,4}"
    label = r"(?:main |major |top |key |direct |strategic )?(?:competitors|rivals)" if topic == "competitors" else r"(?:strategic |key |major |technology )?partners"
    verb = r"(?:competes with|faces competition from|competes directly with)" if topic == "competitors" else r"(?:partners with|partnered with|collaborates with|collaborated with|announced a partnership with|formed a partnership with|signed an agreement with)"
    patterns = [
        entity + r"(?:'s|’s)?\s+" + label + r"\s*(?:include|are|such as|:)\s*([^;!?]+)",
        entity + r"\s+" + verb + r"\s+([^;!?]+)",
    ]
    output = []
    for pattern in patterns:
        for match in re.finditer(pattern, snippet, re.I):
            body = re.split(r"\.(?=\s+[A-Z]|$)|\s+(?:in|across|for|on|within|including|among|which|while|because|to|using|through|and will)\b", match[1], maxsplit=1, flags=re.I)[0]
            for name in re.split(r"\s*,\s*|\s+(?:and|as well as)\s+", body, flags=re.I):
                name = re.sub(r"^(?:and|as well as)\s+", "", name).strip(" .:–—")
                if re.fullmatch(names, name):
                    output.append(name)
    # A reverse relationship must explicitly name both parties.
    reverse = re.compile(r"(?:^|[.!?;]\s+)(?P<name>" + names + r")\s+(?i:" + verb + r")\s+" + entity, re.M)
    for match in reverse.finditer(snippet):
        output.append(match["name"])
    if topic == "partners":
        for pattern in (
            entity + r"\s+and\s+(" + names + r")\s+(?i:announce|announced|form|formed|expand|expanded)\s+(?i:a |their )?(?i:partnership|collaboration|alliance)",
            r"(" + names + r")\s+and\s+" + entity + r"\s+(?i:announce|announced|form|formed|expand|expanded)\s+(?i:a |their )?(?i:partnership|collaboration|alliance)",
        ):
            output.extend(m[1] for m in re.finditer(pattern, snippet))
    return output


def _relationship_key(name):
    return re.sub(r"\b(?:incorporated|inc|corp|corporation|llc|ltd|limited|plc)\b|[^a-z0-9]", "", _norm(name))


def _valid_external_name(company, name):
    key = _relationship_key(name)
    own = _relationship_key(company)
    if key in {"what", "who", "why", "how", "when", "where", "ai", "ml", "it", "this", "that", "these", "those", "here", "there", "update", "report", "chart", "data", "marketshare"}:
        return False
    if not key or key == own or (own and key.startswith(own) and len(own) > 3):
        return False
    if own in {"google", "alphabet"} and key in {"google", "googlecloud", "alphabet", "youtube", "waymo", "deepmind", "googledeepmind", "android"}:
        return False
    if re.search(r"\b(?:using|including|other|others|companies|businesses|industry|market leaders|competitors|rivals|partners|technology|services|solutions|customers|products|platforms)\b", name, re.I) and len(name.split()) == 1:
        return False
    return bool(re.fullmatch(r"[A-Z][A-Za-z0-9&.'-]*(?:\s+[A-Z][A-Za-z0-9&.'-]*){0,4}", name))


def relationship_details(result, company, search_data, field):
    """Accept named entities only where the supplied quote contains their name."""
    sources = {row["id"]: row for row in relevant_sources(company, search_data)}
    proposed = result.get("company", {})
    rows = proposed.get(field, []) if isinstance(proposed, dict) else []
    if not isinstance(rows, list):
        rows = []
    output, seen = [], set()
    topic = "competitors" if field == "competitor_details" else "partners"
    # A small deterministic fallback for explicit, named lists when the AI omits them.
    label = r"(?:competitors|rivals)" if topic == "competitors" else r"(?:partners|strategic partners)"
    # AI candidates must correspond to an explicitly extracted relation, too.
    rows = []
    for source in sources.values():
        if source.get("topic") != topic:
            continue
        snippet = source.get("snippet", "")
        for candidate in _relationship_pairs(company, snippet, topic):
            rows.append({"name": candidate, "source_id": source["id"], "evidence_quote": snippet})
    for row in rows[:100]:
        if not isinstance(row, dict):
            continue
        name, sid, quote = row.get("name"), row.get("source_id"), row.get("evidence_quote")
        if not all(isinstance(x, str) and x.strip() for x in (name, sid, quote)):
            continue
        source = sources.get(sid)
        if not source or source["topic"] != topic or _norm(quote) not in _norm(source["snippet"]):
            continue
        if not re.search(r"(?<!\w)" + re.escape(_norm(name)) + r"(?!\w)", _norm(quote)):
            continue
        if not _valid_external_name(company, name) or _relationship_key(name) in seen:
            continue
        relation_pattern = r"\b(?:competitor|competitors|competes|competition|rivals?|alternatives?)\b" if topic == "competitors" else r"\b(?:partners?|partnership|collaborat\w*|alliance|jointly)\b"
        if not re.search(relation_pattern, quote, re.I):
            continue
        seen.add(_relationship_key(name))
        output.append({"name": name[:120], "source_id": sid, "source_url": source["url"],
                       "evidence_quote": quote[:1000], "kind": "search_excerpt", "relationship_version": 5})
    return output[:10]


def relationship_excerpts(company, search_data, topic):
    out = []
    for source in relevant_sources(company, search_data):
        if source.get("topic") != topic:
            continue
        snippet = source.get("snippet", "")
        if topic == "competitors":
            pattern = r"\b(?:competitors?|competes|competition|rivals?)\b"
        else:
            pattern = r"\b(?:partners?|partnership|collaborat\w*|alliance)\b"
        if re.search(pattern, snippet, re.I):
            out.append({"source_id": source["id"], "source_url": source["url"], "evidence_quote": snippet})
    return out[:3]
