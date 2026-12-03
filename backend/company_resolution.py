"""Conservative entity correction using public search and SEC issuer names."""
import re
from difflib import SequenceMatcher
from search import google_search
from sec_data import _get_json, resolve_issuer, _name_key, SEC_USER_AGENT, PARENT_ALIASES


def _close(a, b):
    a, b = _name_key(a), _name_key(b)
    if min(len(a), len(b)) < 4:
        return False
    if a == b:
        return True
    if len(a) == len(b):
        diffs = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(diffs) == 2 and diffs[1] == diffs[0] + 1 and a[diffs[0]] == b[diffs[1]] and a[diffs[1]] == b[diffs[0]]:
            return True
    return SequenceMatcher(None, a, b).ratio() >= .86


def resolve_company(query):
    """Only correct to a source-returned close name; ask on multiple matches."""
    query = " ".join(query.split()).strip(" .?!")
    if query.casefold() in PARENT_ALIASES:
        return {"name": "Google"}
    candidates = {}
    if SEC_USER_AGENT and "@" in SEC_USER_AGENT:
        try:
            tickers = _get_json("https://www.sec.gov/files/company_tickers.json")
            exact = resolve_issuer(query, tickers)
            if exact:
                shorter = re.sub(r"\s+company$", "", query, flags=re.I)
                if shorter != query and resolve_issuer(shorter, tickers) == exact:
                    return {"name": shorter, "corrected_from": query}
                if query.casefold() == str(exact.get("ticker", "")).casefold():
                    return {"name": exact["title"], "corrected_from": query}
                return {"name": query}
            for row in tickers.values():
                title = str(row.get("title", ""))
                if _close(query, title):
                    candidates[_name_key(title)] = title
        except Exception:
            pass
    try:
        result = google_search(f"{query} company")
        graph = result.get("knowledgeGraph") or {}
        names = [graph.get("title", ""), result.get("didYouMean", "")]
        for row in result.get("organic", [])[:5]:
            names.append(re.split(r"\s+[-–—|:]\s+|\s+Wikipedia$", str(row.get("title", "")), maxsplit=1)[0])
        for name in names:
            if not isinstance(name, str):
                continue
            name = re.sub(r"\s+company$", "", name.strip(), flags=re.I)
            if len(name) <= 100 and _close(query, name):
                candidates[_name_key(name)] = name
    except Exception:
        pass
    if _name_key(query) in candidates:
        shorter = re.sub(r"\s+company$", "", query, flags=re.I)
        if shorter != query and _name_key(shorter) == _name_key(candidates[_name_key(query)]):
            return {"name": shorter, "corrected_from": query}
        return {"name": query}
    if len(candidates) == 1:
        name = next(iter(candidates.values()))
        return {"name": name, "corrected_from": query}
    if len(candidates) > 1:
        return {"choices": list(candidates.values())[:5]}
    return {"name": query}
