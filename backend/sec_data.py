"""Optional SEC EDGAR public filings data, independent of the LLM."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import logging
import re
import threading
import time
from decimal import Decimal
from html.parser import HTMLParser

import requests
from config import SEC_USER_AGENT, SEC_TIMEOUT

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_last_request = 0.0
_cache = {}
_TTL = 3600
_ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
_EMPLOYEE_FORMS = _ANNUAL_FORMS | {"10-Q", "10-Q/A"}
PARENT_ALIASES = {"google": "Alphabet", "google llc": "Alphabet"}


class _FilingText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "ix:hidden"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "ix:hidden"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def filing_employee_count(html, issuer, period_end):
    """Accept only an explicit issuer-wide headcount with the filing's report date."""
    from datetime import datetime
    parser = _FilingText()
    parser.feed(html)
    text = " ".join(" ".join(parser.parts).split())
    name = re.escape(issuer.split(",")[0].strip())
    short = re.escape(re.sub(r"\s+(?:INC|CORP|CORPORATION|LTD)\.?$", "", issuer, flags=re.I).strip())
    subject = rf"(?:we|{name}|{short}(?:\s+Inc\.?)?|the company)"
    date_pattern = r"\bAs of\s+([A-Za-z]+\s+\d{1,2},\s+\d{4}),?\s+"
    number = r"(\d{1,3}(?:,\d{3})+|\d{1,7})"
    patterns = [
        date_pattern + rf"{subject}\s+(?:had|employed|employs)\s+(?:a total of\s+)?(?:approximately\s+)?{number}\s+(?:(?:full[- ]time\s+)?employees|people\s+on\s+a\s+full[- ]time\s+basis)\s*(?=[.,;]|$)",
        date_pattern + rf"(?:our|the company's)\s+(?:total\s+)?(?:employee\s+headcount|workforce|number of employees|total employees)(?:\s+(?:worldwide|globally))?\s+(?:was|totaled|stood at|is)\s+(?:approximately\s+)?{number}\s*(?=[.,;]|$)",
    ]
    counts = set()
    for match in (m for pattern in patterns for m in re.finditer(pattern, text, re.I)):
        try:
            day = datetime.strptime(match[1], "%B %d, %Y").date().isoformat()
            count = int(match[2].replace(",", ""))
        except ValueError:
            continue
        if day == period_end and 0 < count < 10000000:
            counts.add(count)
    return next(iter(counts)) if len(counts) == 1 else None


def _filing_headcount(metadata, issuer, current):
    """Check newer filings even when the employee XBRL tag is missing or stale."""
    recent = metadata.get("filings", {}).get("recent", {})
    rows = zip(*(recent.get(k, []) for k in ("form", "reportDate", "accessionNumber", "primaryDocument")))
    # Filter before truncation: a large issuer may publish many 8-K and
    # ownership filings between its annual reports.
    eligible = [r for r in rows if r[0] in _EMPLOYEE_FORMS and r[1] and r[1] <= date.today().isoformat()]
    annual = [r for r in eligible if r[0] in _ANNUAL_FORMS]
    quarterly = [r for r in eligible if r[0] in {"10-Q", "10-Q/A"}]
    annual.sort(key=lambda r: r[1], reverse=True)
    quarterly.sort(key=lambda r: r[1], reverse=True)
    # Always reserve a slot for the most recent annual report. Quarterly
    # filings frequently omit headcount, even when their dates are newer.
    chosen = sorted(quarterly[:2] + annual[:2], key=lambda r: r[1], reverse=True)
    attempts = 0
    for form, period, accession, document in chosen:
        if form not in _EMPLOYEE_FORMS or not period or period > date.today().isoformat():
            continue
        if current and period <= current["period_end"]:
            break
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or not re.fullmatch(r"[\w.-]+\.html?", document, re.I):
            continue
        if attempts >= 4:
            break
        attempts += 1
        url = f"https://www.sec.gov/Archives/edgar/data/{int(issuer['cik_str'])}/{accession.replace('-', '')}/{document}"
        try:
            response = requests.get(url, headers={"User-Agent": SEC_USER_AGENT}, timeout=(min(3, SEC_TIMEOUT), SEC_TIMEOUT))
            response.raise_for_status()
            count = filing_employee_count(response.text, issuer["title"], period)
            if count:
                parser = _FilingText()
                parser.feed(response.text)
                full_text = " ".join(" ".join(parser.parts).split())
                approximate = bool(re.search(r"\bapproximately\s+" + re.escape(f"{count:,}") + r"\b", full_text, re.I))
                return {"count": count, "period_end": period, "accession": accession, "source_url": url, "approximate": approximate}
        except Exception as exc:
            logger.warning("SEC filing headcount unavailable: %s", type(exc).__name__)
    return current


def _headcount_from_annual_source(url, issuer, annual_row):
    """Use the annual report URL already resolved for segment data as a fallback."""
    if not url or not annual_row or not re.fullmatch(r"https://www\.sec\.gov/Archives/edgar/data/\d+/\d+/[\w.-]+\.html?", url):
        return None
    try:
        response = requests.get(url, headers={"User-Agent": SEC_USER_AGENT}, timeout=(min(3, SEC_TIMEOUT), SEC_TIMEOUT))
        response.raise_for_status()
        count = filing_employee_count(response.text, issuer["title"], annual_row["period_end"])
        if count:
            parser = _FilingText()
            parser.feed(response.text)
            text = " ".join(" ".join(parser.parts).split())
            return {"count": count, "period_end": annual_row["period_end"], "accession": annual_row.get("accession", ""),
                    "source_url": url, "approximate": bool(re.search(r"\bapproximately\s+" + re.escape(f"{count:,}") + r"\b", text, re.I))}
    except Exception as exc:
        logger.warning("SEC annual headcount fallback unavailable: %s", type(exc).__name__)
    return None


class _SegmentXBRL(HTMLParser):
    """Read only inline XBRL contexts, units and numeric revenue facts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.contexts, self.units, self.facts = {}, {}, []
        self.context = self.unit = self.fact = self.capture = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        local = tag.split(":")[-1]
        if local == "context":
            self.context = {"id": a.get("id"), "dimensions": []}
        elif self.context is not None and local in {"startdate", "enddate", "explicitmember", "typedmember"}:
            self.capture = [local, a.get("dimension", ""), ""]
        elif local == "unit":
            self.unit = {"id": a.get("id"), "measures": []}
        elif self.unit is not None and local == "measure":
            self.capture = [local, "", ""]
        elif tag == "ix:nonfraction":
            self.fact = {"attrs": a, "text": ""}

    def handle_data(self, data):
        if self.capture is not None:
            self.capture[2] += data
        if self.fact is not None:
            self.fact["text"] += data

    def handle_endtag(self, tag):
        local = tag.split(":")[-1]
        if self.capture and local == self.capture[0]:
            kind, dim, text = self.capture
            text = text.strip()
            if self.context is not None:
                if kind in {"explicitmember", "typedmember"}:
                    self.context["dimensions"].append((dim.split(":")[-1], text.split(":")[-1] if kind == "explicitmember" else ""))
                else:
                    self.context[kind] = text
            elif self.unit is not None and kind == "measure":
                self.unit["measures"].append(text)
            self.capture = None
        if local == "context" and self.context is not None:
            self.contexts[self.context["id"]] = self.context
            self.context = None
        elif local == "unit" and self.unit is not None:
            self.units[self.unit["id"]] = self.unit["measures"]
            self.unit = None
        elif tag == "ix:nonfraction" and self.fact is not None:
            self.facts.append(self.fact)
            self.fact = None


def segment_revenue_from_filing(html, annual_row, url):
    """Reported business-segment revenue only; reject geographic/product/multi-axis contexts."""
    parser = _SegmentXBRL()
    parser.feed(html)
    values = {}
    valid_tags = {annual_row["tag"], "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "Revenue", "SalesRevenueNet", "SegmentRevenue", "SegmentRevenueFromExternalCustomers"}
    for fact in parser.facts:
        a = fact["attrs"]
        tag = a.get("name", "").split(":")[-1]
        if tag not in valid_tags or a.get("nil") == "true" or a.get("xsi:nil") == "true":
            continue
        context = parser.contexts.get(a.get("contextref"), {})
        dims = context.get("dimensions", [])
        if len(dims) != 1 or dims[0][0] not in {"StatementBusinessSegmentsAxis", "ReportableSegmentsAxis", "BusinessSegmentsAxis"} or not dims[0][1]:
            continue
        if context.get("startdate") != annual_row["period_start"] or context.get("enddate") != annual_row["period_end"]:
            continue
        if parser.units.get(a.get("unitref")) not in (["iso4217:USD"], ["USD"]):
            continue
        member = dims[0][1]
        if not re.search(r"Member$", member) or re.search(r"Total|Consolidated|Elimination|Unallocated", member, re.I):
            continue
        try:
            raw = fact["text"].replace(",", "").strip()
            if not re.fullmatch(r"\d+(?:\.\d+)?", raw) or a.get("sign") == "-":
                continue
            scale = int(a.get("scale", "0"))
            if not -9 <= scale <= 12:
                continue
            value = Decimal(raw) * Decimal(10) ** scale / Decimal(1000000)
            if not value.is_finite() or value < 0:
                continue
        except (ValueError, ArithmeticError):
            continue
        values.setdefault(tag, {}).setdefault(member, set()).add(value)
    # A segment table can use a different standard revenue concept than the
    # consolidated income statement. Never mix concepts within a table.
    groups = [(tag, members) for tag, members in values.items() if sum(len(v) == 1 for v in members.values()) >= 2]
    if not groups:
        return []
    total = annual_row.get("revenue")
    def group_rank(item):
        tag, members = item
        amounts = [next(iter(nums)) for nums in members.values() if len(nums) == 1]
        difference = abs(float(sum(amounts)) - total) / total if isinstance(total, (int, float)) and total > 0 else 0
        return (difference <= .03, -difference, len(amounts), tag == annual_row["tag"])
    _, values = max(groups, key=group_rank)
    rows = []
    for member, nums in values.items():
        if len(nums) != 1:
            continue
        label = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", member.removesuffix("Member"))
        rows.append({"name": label, "revenue": float(next(iter(nums))), "currency": "USD", "unit": "millions",
                     "period_end": annual_row["period_end"], "source_id": "SEC_SEGMENTS", "source_url": url})
    # A single segment is not a useful breakdown; avoid implying completeness.
    return sorted(rows, key=lambda r: -r["revenue"])[:12] if len(rows) >= 2 else []


def _filing_segment_revenue(metadata, issuer, annual_row):
    if not annual_row:
        return [], None
    recent = metadata.get("filings", {}).get("recent", {})
    rows = zip(*(recent.get(k, []) for k in ("form", "reportDate", "accessionNumber", "primaryDocument")))
    for form, period, accession, document in rows:
        if form not in _ANNUAL_FORMS or period != annual_row["period_end"]:
            continue
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or not re.fullmatch(r"[\w.-]+\.html?", document, re.I):
            continue
        url = f"https://www.sec.gov/Archives/edgar/data/{int(issuer['cik_str'])}/{accession.replace('-', '')}/{document}"
        try:
            response = requests.get(url, headers={"User-Agent": SEC_USER_AGENT}, timeout=(min(3, SEC_TIMEOUT), SEC_TIMEOUT))
            response.raise_for_status()
            breakdown = segment_revenue_from_filing(response.text, annual_row, url)
            return breakdown, url
        except Exception as exc:
            logger.warning("SEC segment revenue unavailable: %s", type(exc).__name__)
            break
    return [], None


def _get_json(url):
    # Only fixed SEC endpoints constructed within this module are requested.
    global _last_request
    with _lock:
        now = time.monotonic()
        if url in _cache and now - _cache[url][0] < _TTL:
            return _cache[url][1]
        pause = max(0, 0.2 - (now - _last_request))
        if pause:
            time.sleep(pause)
        _last_request = time.monotonic()
    response = requests.get(url, headers={"User-Agent": SEC_USER_AGENT, "Accept": "application/json"},
                            timeout=(min(3, SEC_TIMEOUT), SEC_TIMEOUT))
    response.raise_for_status()
    data = response.json()
    with _lock:
        if len(_cache) >= 64:
            _cache.pop(next(iter(_cache)))
        _cache[url] = (time.monotonic(), data)
    return data


def _name_key(name):
    words = re.findall(r"[a-z0-9]+", name.casefold())
    while words and words[-1] in {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "ag", "sa"}:
        words.pop()
    return "".join(words)


def resolve_issuer(company, tickers):
    """Exact ticker or normalized legal-name match; no speculative fuzzy match."""
    rows = tickers.values() if isinstance(tickers, dict) else tickers
    company_key = _name_key(company)
    matches = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title", ""))
        ticker = str(row.get("ticker", ""))
        if company_key and (company_key == _name_key(title) or company.casefold() == ticker.casefold()):
            cik = row.get("cik_str")
            if str(cik).isdigit():
                matches[str(cik)] = row
    return next(iter(matches.values())) if len(matches) == 1 else None


def _annual_periods(concept, unit="USD", limit=5):
    """Full fiscal-year duration; dedupe restatements by end date and latest filing."""
    result = {}
    for row in concept.get("units", {}).get(unit, []):
        if row.get("form") not in _ANNUAL_FORMS or not isinstance(row.get("val"), (int, float)) or isinstance(row["val"], bool):
            continue
        try:
            start = date.fromisoformat(row["start"])
            end = date.fromisoformat(row["end"])
            filed = date.fromisoformat(row["filed"])
            value = Decimal(str(row["val"]))
            if not value.is_finite() or not 330 <= (end-start).days <= 400 or end > date.today() or filed < end:
                continue
        except (ValueError, KeyError, TypeError, ArithmeticError):
            continue
        # A fiscal year can end near New Year; use the actual ending date's year.
        key = end.isoformat()
        prior = result.get(key)
        if prior is None or row["filed"] > prior["filed"]:
            result[key] = row
        elif row["filed"] == prior["filed"] and row["val"] != prior["val"]:
            # Prefer neither conflicting value from the same filing.
            result[key] = {**row, "conflict": True}
    # Avoid multiple annual periods within the same calendar year (fiscal-year changes).
    years = {}
    for end, row in sorted(result.items()):
        if not row.get("conflict"):
            years.setdefault(end[:4], []).append(row)
    ordered = [items[0] for _, items in sorted(years.items()) if len(items) == 1]
    return ordered[-limit:] if limit else ordered


def parse_financials(companyfacts, issuer, submissions=None):
    """Select one consistent revenue tag, then use separate reported net income."""
    facts = companyfacts.get("facts", {})
    gaap = facts.get("us-gaap", {})
    ifrs = facts.get("ifrs-full", {})
    cik = str(issuer["cik_str"]).zfill(10)
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    tags = [
        ("us-gaap", gaap, "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("us-gaap", gaap, "Revenues"),
        ("us-gaap", gaap, "SalesRevenueNet"),
        ("ifrs-full", ifrs, "Revenue"),
    ]
    choices = []
    for namespace, concepts, tag in tags:
        for currency in ("USD",):
            rows = _annual_periods(concepts.get(tag, {}), currency, limit=None)
            rows = [r for r in rows if r["val"] >= 0]
            if rows:
                choices.append((namespace, tag, rows))
    # Primary criterion: newest reported period; then coverage; tag order breaks ties.
    selected = max(choices, key=lambda x: (x[2][-1]["end"], sum(int(r["end"][:4]) >= int(x[2][-1]["end"][:4])-4 for r in x[2]))) if choices else None
    def series(rows, field, tag):
        return [{
            "year": r["end"][:4], field: float(Decimal(str(r["val"])) / Decimal(1000000)),
            "currency": "USD", "unit": "millions", "period_start": r["start"], "period_end": r["end"],
            "filed": r["filed"], "form": r["form"], "accession": r.get("accn", ""),
            "tag": tag, "source_id": "SEC_FIN", "source_url": url,
        } for r in rows]
    revenue = []
    if selected:
        # Tag migrations can leave holes in a single XBRL concept. Backfill only
        # equivalent standardized tags whose overlapping exact periods agree.
        primary = {r["end"]: (r, selected[1]) for r in selected[2]}
        anchor = {r["end"]: r for r in selected[2]}
        alternatives = {}
        for namespace, tag, rows in choices:
            if tag == selected[1] or namespace != selected[0]:
                continue
            other = {r["end"]: r for r in rows}
            common = set(anchor) & set(other)
            if not common or any(anchor[d]["val"] != other[d]["val"] or anchor[d]["start"] != other[d]["start"] for d in common):
                continue
            for d, row in other.items():
                if d not in primary and not any(k[:4] == d[:4] for k in primary):
                    alternatives.setdefault(d[:4], []).append((row, tag))
        for year, options in alternatives.items():
            if len({(r["start"], r["end"], r["val"]) for r, _ in options}) == 1:
                row, tag = max(options, key=lambda x: x[0]["filed"])
                primary[row["end"]] = (row, tag)
        end_year = int(selected[2][-1]["end"][:4])
        revenue = [series([row], "revenue", tag)[0] for d, (row, tag) in sorted(primary.items())
                   if end_year - 4 <= int(d[:4]) <= end_year]
    net_rows = _annual_periods(gaap.get("NetIncomeLoss", {}))
    net_tag = "NetIncomeLoss"
    if not net_rows:
        net_rows = _annual_periods(ifrs.get("ProfitLoss", {}))
        net_tag = "ProfitLoss"
    net = series(net_rows, "net_income", net_tag)
    if net:
        end_year = int(net[-1]["year"])
        net = [r for r in net if int(r["year"]) >= end_year - 4]
    # Employee count is a point-in-time XBRL fact, not a duration metric.
    employee_rows = []
    for namespace in ("dei", "us-gaap", "ifrs-full"):
        concepts = facts.get(namespace, {})
        for tag in ("EntityNumberOfEmployees", "NumberOfEmployees", "NumberOfEmployeesAtEndOfPeriod"):
            for unit in ("pure", "employees"):
                for r in concepts.get(tag, {}).get("units", {}).get(unit, []):
                    if (r.get("form") in _EMPLOYEE_FORMS and isinstance(r.get("val"), int)
                            and not isinstance(r["val"], bool) and 0 < r["val"] < 10000000
                            and "start" not in r and r.get("end") and r.get("filed")):
                        try:
                            if date.fromisoformat(r["end"]) <= date.today() and date.fromisoformat(r["filed"]) >= date.fromisoformat(r["end"]):
                                employee_rows.append(r)
                        except (TypeError, ValueError):
                            pass
    employee_rows.sort(key=lambda r: (r["end"], r["filed"]), reverse=True)
    employee = employee_rows[0] if employee_rows else None
    if employee and any(r["end"] == employee["end"] and r["filed"] == employee["filed"] and r["val"] != employee["val"] for r in employee_rows):
        employee = None
    meta = submissions or {}
    address = meta.get("addresses", {}).get("business", {})
    headquarters = ", ".join(str(address.get(k, "")) for k in ("city", "stateOrCountryDescription") if address.get(k))
    return {
        "issuer": issuer["title"], "ticker": issuer.get("ticker"), "cik": cik,
        "revenue_trend": revenue, "net_income_trend": net,
        "industry": meta.get("sicDescription") or None,
        "business_address_city": headquarters or None,
        "employees": {"count": employee["val"], "period_end": employee["end"], "accession": employee.get("accn", "")} if employee else None,
        "sources": [
            {"id": "SEC_FIN", "title": f"{issuer['title']} SEC Company Facts", "url": url,
             "topic": "official_financials", "snippet": "Company-wide reported XBRL financial facts from SEC filings."},
            {"id": "SEC_PROFILE", "title": f"{issuer['title']} SEC submissions",
             "url": f"https://data.sec.gov/submissions/CIK{cik}.json", "topic": "official_profile",
             "snippet": "SEC filer metadata."}
        ],
    }


def get_sec_financials(company):
    if not SEC_USER_AGENT or "@" not in SEC_USER_AGENT or "your_email" in SEC_USER_AGENT.lower():
        return {"status": "not_configured"}
    try:
        # Explicit alias only: Google is a subsidiary, not a separate listed issuer.
        parent = PARENT_ALIASES.get(company.strip().casefold())
        issuer = resolve_issuer(parent or company, _get_json("https://www.sec.gov/files/company_tickers.json"))
        if not issuer:
            return {"status": "no_exact_issuer_match"}
        cik = str(issuer["cik_str"]).zfill(10)
        with ThreadPoolExecutor(max_workers=2) as pool:
            facts = pool.submit(_get_json, f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
            profile = pool.submit(_get_json, f"https://data.sec.gov/submissions/CIK{cik}.json")
            try:
                metadata = profile.result()
            except Exception:
                metadata = {}
            financials = parse_financials(facts.result(), issuer, metadata)
        with ThreadPoolExecutor(max_workers=2) as pool:
            headcount = pool.submit(_filing_headcount, metadata, issuer, financials["employees"])
            segment = pool.submit(_filing_segment_revenue, metadata, issuer, financials["revenue_trend"][-1] if financials["revenue_trend"] else None)
            financials["employees"] = headcount.result()
            financials["segment_revenue"], segment_url = segment.result()
        annual_row = financials["revenue_trend"][-1] if financials["revenue_trend"] else None
        if not financials["employees"] or (annual_row and financials["employees"]["period_end"] < annual_row["period_end"]):
            fallback = _headcount_from_annual_source(segment_url, issuer, annual_row)
            if fallback:
                financials["employees"] = fallback
        if financials["segment_revenue"]:
            financials["sources"].append({"id": "SEC_SEGMENTS", "title": f"{issuer['title']} official business segment revenue",
                "url": segment_url, "topic": "official_financials", "snippet": "Explicit business-segment XBRL revenue facts; other dimensions and conflicting rows excluded."})
        employee = financials["employees"]
        if employee and employee.get("source_url"):
            financials["sources"].append({"id": "SEC_EMP", "title": f"{issuer['title']} official headcount filing",
                "url": employee["source_url"], "topic": "official_profile",
                "snippet": f"Reported {employee['count']:,} employees as of {employee['period_end']}."})
        return {"status": "ok", "financial_scope": "parent_company_consolidated" if parent else "issuer_consolidated", **financials}
    except Exception as exc:
        logger.warning("SEC financial data unavailable: %s", type(exc).__name__)
        return {"status": "unavailable"}
