"""Retain source-backed public research across transient incomplete requests."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib

SCALARS = ("employees", "industry", "tagline", "headquarters", "founded", "ceo")
RELATIONS = ("competitor_details", "partner_details", "competitor_evidence", "partner_evidence")
FINANCIAL = ("revenue", "net_income", "revenue_trend", "net_income_trend", "revenue_growth",
             "financial_source", "financial_scope", "legal_name", "ticker", "cik", "segment_revenue")
STRATEGIES = ("gtm_strategy", "sales_strategy")


def present(value):
    return value is not None and value != "" and value != "N/A" and value != [] and value != {}


def merge_snapshot(fresh, prior, now=None, allow_strategy=False):
    """Keep fresh values first; copy citations and original observation dates for fallbacks."""
    now = now or datetime.now(timezone.utc).isoformat()
    result = deepcopy(fresh)
    prior = deepcopy(prior or {})
    old_sources = {}
    # Source IDs S1 etc. are local to each search; namespace retained sources.
    remap = {}
    for source in prior.get("sources", []):
        sid = source.get("id")
        url = source.get("url")
        if sid and url:
            new = "CACHE_" + hashlib.sha256((url + source.get("snippet", "")).encode()).hexdigest()[:16]
            remap[sid] = new
            old_sources[new] = {**source, "id": new}

    def rekey(value):
        if isinstance(value, dict):
            return {k: remap.get(v, v) if k == "source_id" and isinstance(v, str) else rekey(v) for k, v in value.items()}
        if isinstance(value, list):
            return [rekey(v) for v in value]
        return value

    prior = rekey(prior)
    evidence = result.setdefault("fact_evidence", {})
    old_evidence = prior.get("fact_evidence", {})
    old_dates = prior.get("field_observed_at", {})
    dates = {k: now for k, v in result.items() if present(v)}
    retained = {}
    if not result:
        result["name"] = prior.get("name")
    for key in SCALARS + RELATIONS + ("funding_history",):
        if key in RELATIONS:
            # Retain only new-version, supported relationships, never legacy
            # guesses. Preserve original citations and show the retention flag.
            if key in {"competitor_details", "partner_details"} and prior.get("adaptive_version") == 8:
                fresh_rows = result.get(key, []) or []
                names = {str(r.get("name","")).casefold() for r in fresh_rows}
                kept = [dict(r, retained=True) for r in prior.get(key, []) if r.get("quality_version") == 8 and r.get("confidence") in {"primary_source", "corroborated_excerpts"} and r.get("source_url") and str(r.get("name","")).casefold() not in names]
                if kept:
                    result[key] = (fresh_rows + kept)[:12]
                    retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
            continue
        if key in {"headquarters", "founded", "ceo"} and old_evidence.get(key, {}).get("profile_version") != 6 and old_evidence.get(key, {}).get("kind") != "official_filer_metadata":
            continue
        if key == "funding_history" and prior.get("research_version") != 6:
            continue
        if key == "employees":
            old_employee = old_evidence.get(key, {})
            # Invalidate headcounts created by the old, permissive extraction logic.
            if old_employee.get("headcount_version") != 2 or old_employee.get("kind") != "official_filing":
                continue
            fresh_employee = evidence.get(key, {})
            if present(result.get(key)) and fresh_employee.get("kind") == "official_filing" and fresh_employee.get("period_end", "") >= old_employee.get("period_end", ""):
                continue
            if present(prior.get(key)) and old_employee.get("source_url") and (
                not result.get("employee_scope") or result.get("employee_scope") == prior.get("employee_scope")
            ):
                result[key] = prior[key]
                evidence[key] = old_employee
                result["employee_scope"] = prior.get("employee_scope", "requested_company")
                retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
            continue
        if not present(result.get(key)) and present(prior.get(key)):
            if key in SCALARS and not old_evidence.get(key, {}).get("source_url"):
                continue
            if key not in SCALARS and not any(x.get("source_url") for x in prior[key] if isinstance(x, dict)):
                continue
            result[key] = prior[key]
            if key in old_evidence:
                evidence[key] = old_evidence[key]
            if key == "employees" and prior.get("employee_scope"):
                result["employee_scope"] = prior["employee_scope"]
            retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
    # Stable profile metadata can survive temporary search gaps too.
    # Carry its original source IDs and observation timestamps, never fabricate it.
    for key in ("company_overview", "business_segments"):
        value = prior.get(key)
        records = value if isinstance(value, list) else [value]
        if not present(result.get(key)) and records and all(isinstance(row, dict) and row.get("source_url") and row.get("source_id") for row in records):
            result[key] = value
            retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
    if not present(result.get("company_website")) and present(prior.get("company_website")):
        result["company_website"] = prior["company_website"]
        retained["company_website"] = old_dates.get("company_website", prior.get("snapshot_at", now))
        if not present(result.get("company_logo")) and present(prior.get("company_logo")):
            result["company_logo"] = prior["company_logo"]
            retained["company_logo"] = old_dates.get("company_logo", prior.get("snapshot_at", now))
    # Keep financial metrics as a consistent group; never mix subsidiary and parent figures.
    # If fresh official data exists it takes priority over previously stored search snippets.
    prior_financial_ok = prior.get("financial_source") == "sec_edgar" or prior.get("research_version") == 6
    if prior_financial_ok and (not result.get("revenue_trend") or
        (prior.get("financial_source") == "sec_edgar" and result.get("financial_source") != "sec_edgar")) and prior.get("revenue_trend"):
        if not result.get("financial_scope") or result.get("financial_scope") == prior.get("financial_scope"):
            for key in FINANCIAL:
                if present(prior.get(key)):
                    result[key] = prior[key]
                    retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
            for key in ("revenue", "net_income"):
                if key in old_evidence:
                    evidence[key] = old_evidence[key]
    elif prior_financial_ok and not result.get("net_income_trend") and prior.get("net_income_trend") and result.get("financial_scope") == prior.get("financial_scope") and result.get("financial_source") == prior.get("financial_source"):
        for key in ("net_income", "net_income_trend"):
            if present(prior.get(key)):
                result[key] = prior[key]
                retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
        if "net_income" in old_evidence:
            evidence["net_income"] = old_evidence["net_income"]
    if allow_strategy:
        for key in STRATEGIES:
            if not present(result.get(key)) and present(prior.get(key)):
                result[key] = prior[key]
                retained[key] = old_dates.get(key, prior.get("snapshot_at", now))
    if retained:
        import json
        needed = set()
        for field in retained:
            encoded = json.dumps(result.get(field))
            fact_encoded = json.dumps(evidence.get(field))
            needed.update(sid for sid in old_sources if sid in encoded or sid in fact_encoded)
        result["sources"] = list(result.get("sources", [])) + [old_sources[sid] for sid in needed]
        result["sources"] = list({s["id"]: s for s in result["sources"] if s.get("id")}.values())
    if present(prior.get("data_quality")) and not present(result.get("data_quality")):
        result["data_quality"] = prior["data_quality"]
    result["coverage"] = {
        "profile_fields": sum(present(result.get(k)) for k in SCALARS),
        "revenue_years": len(result.get("revenue_trend", [])),
        "net_income_years": len(result.get("net_income_trend", [])),
        "funding_years": len(result.get("funding_history", [])),
        "competitor_names": len(result.get("competitor_details", [])),
        "partner_names": len(result.get("partner_details", [])),
        "sources": len(result.get("sources", [])),
    }
    dates.update(retained)
    result["field_observed_at"] = dates
    result["retained_fields"] = retained
    result["snapshot_at"] = now
    return result
