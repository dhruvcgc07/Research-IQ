"""Calculated, evidence-linked insights that do not require an AI provider."""
from math import isfinite


def _number(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and isfinite(value)


def build_insights(company):
    if not company or not company.get("name"):
        return company
    revenue = [r for r in company.get("revenue_trend", []) if _number(r.get("revenue"))]
    income = [r for r in company.get("net_income_trend", []) if _number(r.get("net_income"))]
    revenue.sort(key=lambda r: r.get("period_end") or r.get("year", ""))
    income.sort(key=lambda r: r.get("period_end") or r.get("year", ""))
    metrics = {}
    observations = []
    if revenue:
        latest = revenue[-1]
        if len(revenue) > 1:
            previous = revenue[-2]
            try:
                adjacent = int(latest["year"]) - int(previous["year"]) == 1
            except (KeyError, ValueError, TypeError):
                adjacent = False
            if adjacent and previous["revenue"] > 0 and latest.get("currency") == previous.get("currency") and latest.get("currency") not in (None, "dollar_unspecified"):
                growth = round((latest["revenue"] / previous["revenue"] - 1) * 100, 2)
                metrics["revenue_growth"] = {"value": growth, "period": latest.get("period_end") or latest["year"], "source_url": latest.get("source_url")}
                observations.append({"label":"Revenue trend", "text":f"Annual revenue {'increased' if growth >= 0 else 'decreased'} {abs(growth):.2f}% over the prior reported fiscal year.", "source_url":latest.get("source_url")})
        matched = next((r for r in reversed(income) if latest.get("period_end") and r.get("period_end") == latest["period_end"] and r.get("period_start") == latest.get("period_start") and r.get("currency") == latest.get("currency") and r.get("currency") not in (None, "dollar_unspecified") and r.get("source_id") == latest.get("source_id")), None)
        if matched and latest["revenue"] > 0:
            margin = round(matched["net_income"] / latest["revenue"] * 100, 2)
            metrics["net_margin"] = {"value":margin,"period":latest["period_end"],"source_url":matched.get("source_url")}
            observations.append({"label":"Profitability", "text":f"Reported net income represents {margin:.2f}% of revenue for the same fiscal period.", "source_url":matched.get("source_url")})
    segments = company.get("business_segments", [])
    if segments:
        observations.append({"label":"Business areas", "text":"Retrieved evidence identifies " + ", ".join(r["name"] for r in segments if r.get("name")) + ".", "source_url":segments[0].get("source_url")})
    if company.get("recent_developments"):
        r = company["recent_developments"][0]
        observations.append({"label":"Development to review","text":r.get("title",""),"source_url":r.get("source_url")})
    peers = company.get("competitor_details") or []
    if peers:
        observations.append({"label":"Competitive positioning", "text":f"Research identified {len(peers)} reported competitors. Review shared business areas before assessing differentiation; this is not a market-share ranking.", "source_url":peers[0].get("source_url")})
    partners = company.get("partner_details") or []
    if partners:
        observations.append({"label":"Collaboration opportunities", "text":f"Research identified {len(partners)} reported collaborations. Review their scope and dates to assess potential account-planning opportunities.", "source_url":partners[0].get("source_url")})
    company["calculated_metrics"] = metrics
    company["evidence_insights"] = observations
    company["analysis_kind"] = "ai_recommendations" if any(company.get(k) not in (None, "", "N/A") for k in ("gtm_strategy","sales_strategy")) else "evidence_summary"
    return company
