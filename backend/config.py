import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
PERPLEXITY_API_KEY = os.environ.get("PERPLEXITY_API_KEY")
SERPER_API_KEY = os.environ.get("SERPER_API_KEY")
DB_PATH = os.environ.get("ACCOUNTS_DB", "accounts.db")
PORT = int(os.environ.get("PORT", 5000))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_FALLBACK_MODELS = [s.strip() for s in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash,gemini-3.1-flash-lite").split(",") if s.strip()]
RESEARCH_SNAPSHOT_TTL = int(os.getenv("RESEARCH_SNAPSHOT_TTL", "604800"))
PERPLEXITY_MODEL = os.getenv("PERPLEXITY_MODEL", "sonar")
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto").lower()
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "45"))
LLM_MODEL_RETRIES = max(0, min(2, int(os.getenv("LLM_MODEL_RETRIES", "1"))))
SEARCH_TIMEOUT = float(os.getenv("SEARCH_TIMEOUT", "8"))
SEARCH_CACHE_TTL = int(os.getenv("SEARCH_CACHE_TTL", "900"))
SEARCH_CACHE_MAX_ENTRIES = int(os.getenv("SEARCH_CACHE_MAX_ENTRIES", "128"))
SEARCH_WORKERS = max(1, min(5, int(os.getenv("SEARCH_WORKERS", "5"))))
RESEARCH_COMPETITOR_LIMIT = max(1, min(12, int(os.getenv("RESEARCH_COMPETITOR_LIMIT", "8"))))
RESEARCH_PARTNER_LIMIT = max(1, min(12, int(os.getenv("RESEARCH_PARTNER_LIMIT", "6"))))
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "").strip()
SEC_TIMEOUT = float(os.getenv("SEC_TIMEOUT", "10"))
