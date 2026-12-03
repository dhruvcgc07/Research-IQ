# ResearchIQ v11 — adaptive evidence-driven research

This release separates factual research from optional AI recommendations, calculates same-period revenue growth and net margin, and exposes source-linked observations without AI. The frontend adapts to available evidence, includes company comparison, and supports saving a report through the browser print dialog. Semantic profile-field fallback requires literal evidence, while numeric facts retain the existing independent checks.

Microsoft regression: full-time people counts from issuer filings, explicit founding queries, corporate description instead of an address, first-party joint announcements shared from news into partners, and official segment-driven competitor searches.

Coverage repair: separate leadership, headquarters, products and identity searches; exact-entity knowledge-panel fallback; company logo/website metadata; direct single-source relationships shown with a distinct confidence label when corroboration is unavailable. The competitor fallback still requires a direct scoped competition statement and entity resolution, not a generic list. Segments, recent developments and SEC filing concept selection have more robust retrieval.

This release separates entity and business-area discovery, candidate collection, and evidence validation. Competitors require an identified organization and a shared, explicitly reported business area, corroborated by separate publisher domains or a regulator's excerpt. Partners require organization identity and a direct announcement rather than a press listing, with corroboration or an entity-linked primary source. These are corroborated search excerpts, not independent full-document verification. The app never fills a target count with invented names.

Non-SEC numeric claims need a company-linked primary excerpt or corroborating publisher domains; ambiguous values are omitted. SEC annual revenue gaps are filled only from equivalent XBRL tags with agreeing overlapping periods. The dashboard explicitly marks any remaining gaps. Where supported, SEC filing XBRL contexts provide reported segment revenue for the same annual period, excluding geographical/product axes and conflicting facts. This breakdown can be unavailable or incomplete.

Type company names or natural questions (e.g. About Google, Microsft, What is its revenue?). A close company spelling is resolved against public search names and the SEC issuer directory; ambiguous matches are offered as choices. Unsupported data is not invented. The dashboard shows unavailable metrics rather than guessed figures. Follow-up metrics use the last company in the conversation.

Relationship searches are bounded; fewer results are expected when evidence is thin. Candidate slots are allocated across evidenced business areas before remaining candidates are ranked. The dashboard displays the supported list, business areas or relationship classification, dates where available, and supporting excerpts. Charts are omitted when there is only one category. Old relationship lists and unverified numeric snapshots are not reused. The browser prevents additional submissions during processing and Flask rejects simultaneous chat requests for the same session within its server process. The strategy footer identifies AI-generated recommendations once.

Keep your working .env. The default configured model is Gemini 3.1 Flash-Lite; verify the configured model names are available to your API project. Temporary failures receive bounded retries with exponential backoff, then configured alternate Gemini models are tried. Quota or missing-model errors skip to the next configured model. Authentication errors are not retried. Set LLM_MODEL_RETRIES (0–2) and GEMINI_FALLBACK_MODELS to customize behavior. The app does not automatically switch to a paid provider.

Google and Google LLC resolve to Alphabet for SEC financials and headcount. Parent consolidated values are explicitly labeled; they are not Google-only results. Headcount is taken from the latest supported annual or quarterly XBRL fact or an explicit statement in the official filing. Search snippets and AI output cannot override those values. Without a verified Alphabet headcount the Google result shows N/A. No funding rounds are invented.

Source-backed fields are retained in a SQLite snapshot for seven days (RESEARCH_SNAPSHOT_TTL=604800); values retained from earlier requests include observation timestamps. Prior AI strategies are retained only for the same session. The frontend keeps its session ID across reloads in the same tab and resets it on Clear Conversation.

Existing Flask routes, React response fields, and dark theme are preserved.

This combined release includes the updated visual dashboard. Use the included frontend and backend together. Keep your working .env, including GEMINI_MODEL=gemini-3.1-flash-lite if that is the model you tested successfully. The partner and competitor maps display named relationships without fabricated percentages or scores. If funding rounds are not reported, the dashboard displays net income history instead, with an explicit label.

## Windows / PowerShell setup

Back up your old backend folder, especially .env and accounts.db. Extract this ZIP. Copy the old .env and database into the new backend folder if wanted. Do not commit credentials.

    cd backend
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt

Only copy the example if you do not already have a .env:

    Copy-Item .env.example .env

Set your own values:

    GEMINI_API_KEY=your_actual_key
    SERPER_API_KEY=your_actual_key
    GEMINI_MODEL=gemini-3.1-flash-lite
    LLM_PROVIDER=auto
    SEC_USER_AGENT=ResearchIQ your_real_email@example.com

SEC_USER_AGENT is required for official headcounts; replace the illustrative address with your own contact email. SEC EDGAR public company data does not require a new API key. Without this setting official headcounts cannot be retrieved. Existing unverified cached employee figures from older releases are not retained on a new research request.

auto prefers a configured Gemini key, falling back to Perplexity when no Gemini key is configured. For explicit Perplexity use set LLM_PROVIDER=perplexity and PERPLEXITY_API_KEY. No paid provider is automatically invoked after Gemini failures. Provider availability and quota depend on your account.

    python app.py

Health check: http://127.0.0.1:5000/api/health

Start the existing frontend normally on port 5173. If Vite uses a different port, add its origin to the comma-separated CORS_ORIGINS setting.

## Accuracy behavior

- Search snippets retain URLs, titles, category, and exact text. Deterministic extraction recovers employees, annual revenue, net income, funding, and selected profile facts even when the AI omits its fact evidence.
- When SEC EDGAR is configured and the issuer is matched exactly by name or ticker, XBRL data supplies the most recent available full-year reported revenue and net income (up to five years, USD millions). Fiscal period end dates, accession numbers, source URLs, and original tags are included. A restatement uses the latest reporting filing of the same period. No quarterly data is mixed into annual charts. Coverage varies by issuer and XBRL tags.
- If official filing data is unavailable, the checked search fallback keeps the original reported currency and converts scale to millions. A bare dollar symbol is explicitly marked currency unconfirmed and is not corroborated across publishers. Currencies are not mixed within one chart. The backend does not independently verify full pages for snippet-based claims, and important figures should be checked against original financial reports.
- Unknown scalar metrics remain N/A; missing chart data is an empty array. Partner pie shares and competitor matrix scores stay empty because measured shares and scoring methodology are not available. Named, source-supported entities are returned in competitor_details and partner_details, with fallback excerpts in the chat and structured data.
- The response adds headquarters, founded, ceo, net_income, net_income_trend, revenue_growth, financial_source, financial_provider_status, and a coverage summary. Existing frontend fields remain unchanged. The extra profile fields and qualitative competitor/partner information are displayed through the existing chat.
- Strategies are explicitly labeled AI recommendations. Research outputs contain sources, data_quality, and provider_errors (additive metadata). Source links appear in the existing chat message.
- Generate Best Plan chooses among server-stored, evidence-screened companies. Re-research older account records before comparing.

## Performance

Seven core search categories precede seven optional categories, with up to two targeted official-host profile queries, evidence-derived sector searches, selected partner/headcount searches and bounded candidate checks. Up to five requests run in parallel. SEC employee evidence avoids a redundant headcount follow-up. Set RESEARCH_COMPETITOR_LIMIT (default 8) and RESEARCH_PARTNER_LIMIT (default 6) to adjust candidate budgets, not guaranteed results. Successful responses are cached for 15 minutes by default; transient request failures are not cached. Refresh bypasses the web research cache; SEC JSON calls run alongside searches and retain their separate one-hour cache. Configure SEARCH_TIMEOUT, SEARCH_WORKERS, SEARCH_CACHE_TTL, SEARCH_CACHE_MAX_ENTRIES, LLM_TIMEOUT and SEC_TIMEOUT in .env. SQLite snapshots retain source-backed metrics across restarts.

## Tests

    python -m unittest discover -v

The tests use mock search responses and do not call external APIs. Real provider calls require your API keys.

For live deployment use a production WSGI server, HTTPS, appropriate CORS origins, and authenticated user/session ownership and rate limits. The default local server binds to 127.0.0.1 with debug off.
