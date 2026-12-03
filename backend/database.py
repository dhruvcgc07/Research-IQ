import sqlite3
import json
from datetime import datetime, timezone, timedelta
from flask import g, current_app
from config import DB_PATH, RESEARCH_SNAPSHOT_TTL
from research_snapshot import merge_snapshot, STRATEGIES, present

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

def init_db(app):
    with app.app_context():
        db = get_db()
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY,
                company_name TEXT,
                payload TEXT,
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        db.commit()
        db.execute("""CREATE TABLE IF NOT EXISTS research_snapshots (
            company_key TEXT NOT NULL, scope TEXT NOT NULL, payload TEXT NOT NULL,
            saved_at TEXT NOT NULL, PRIMARY KEY(company_key, scope))""")
        db.commit()

def close_connection(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()

def save_account(id, company_name, payload):
    db = get_db()
    now = datetime.utcnow().isoformat()
    payload_json = json.dumps(payload)
    db.execute(
        """
        INSERT INTO accounts (id, company_name, payload, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET company_name=excluded.company_name, payload=excluded.payload, updated_at=excluded.updated_at
        """,
        (id, company_name, payload_json, now, now),
    )
    db.commit()

def load_account(id):
    db = get_db()
    cur = db.execute("SELECT * FROM accounts WHERE id = ?", (id,))
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "company_name": row["company_name"],
        "payload": json.loads(row["payload"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _snapshot_key(company):
    return " ".join(company.casefold().split())


def get_snapshot(company, scope="public"):
    row = get_db().execute("SELECT payload, saved_at FROM research_snapshots WHERE company_key=? AND scope=?",
                           (_snapshot_key(company), scope)).fetchone()
    if not row:
        if scope != "public" or RESEARCH_SNAPSHOT_TTL <= 0:
            return {}
        # Bootstrap from recent evidence-backed accounts from the preceding release.
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=RESEARCH_SNAPSHOT_TTL)).replace(tzinfo=None).isoformat()
        rows = get_db().execute("SELECT payload,updated_at FROM accounts WHERE lower(company_name)=? AND updated_at>=? ORDER BY updated_at DESC LIMIT 10",
                                (_snapshot_key(company), cutoff)).fetchall()
        prior = {}
        for old in reversed(rows):
            try:
                payload = json.loads(old["payload"])
                if payload.get("data_quality") not in ("official_filings_and_search_excerpts", "search_snippet_supported_not_independently_verified"):
                    continue
                timestamp = datetime.fromisoformat(old["updated_at"]).replace(tzinfo=timezone.utc).isoformat()
                payload = {k: v for k, v in payload.items() if k not in STRATEGIES and k != "id"}
                prior = merge_snapshot(payload, prior, now=timestamp, allow_strategy=False)
            except (ValueError, TypeError, KeyError):
                continue
        return prior
    try:
        if datetime.now(timezone.utc) - datetime.fromisoformat(row["saved_at"]) > timedelta(seconds=RESEARCH_SNAPSHOT_TTL):
            return {}
        data = json.loads(row["payload"])
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=RESEARCH_SNAPSHOT_TTL)
        # Expiry is measured from original observation, not the latest cache reuse.
        for k, observed in data.get("field_observed_at", {}).items():
            if datetime.fromisoformat(observed) < cutoff:
                data.pop(k, None)
                data.get("fact_evidence", {}).pop(k, None)
        return data
    except (ValueError, TypeError):
        return {}


def store_snapshot(company, scope, data):
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()
    db.execute("""INSERT INTO research_snapshots(company_key,scope,payload,saved_at) VALUES(?,?,?,?)
        ON CONFLICT(company_key,scope) DO UPDATE SET payload=excluded.payload,saved_at=excluded.saved_at""",
        (_snapshot_key(company), scope, json.dumps(data), now))
    db.commit()


def retain_research(company, fresh, session_id):
    """Public evidence may be reused across sessions; personalized strategies never are."""
    if RESEARCH_SNAPSHOT_TTL <= 0:
        return fresh
    public = get_snapshot(company)
    private = get_snapshot(company, "session:" + session_id)
    if not fresh and not public:
        return fresh
    for field in STRATEGIES:
        if present(private.get(field)) and field in private.get("field_observed_at", {}):
            public[field] = private[field]
            public.setdefault("field_observed_at", {})[field] = private["field_observed_at"][field]
    result = merge_snapshot(fresh or {"name": company}, public, allow_strategy=True)
    public_payload = json.loads(json.dumps({k: v for k, v in result.items() if k not in STRATEGIES}))
    for field in STRATEGIES:
        public_payload.get("field_observed_at", {}).pop(field, None)
    store_snapshot(company, "public", public_payload)
    store_snapshot(company, "session:" + session_id, {
        **{k: result[k] for k in STRATEGIES if present(result.get(k))},
        "field_observed_at": {k: result["field_observed_at"][k] for k in STRATEGIES if k in result["field_observed_at"]},
        "snapshot_at": result["snapshot_at"],
    })
    return result
