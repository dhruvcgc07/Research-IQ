# ResearchIQ V11 — Free hosting guide

This package preserves the V11 research engine, source validation, charts, comparison, PDF layout and local interface. It adds configurable HTTPS backend connectivity and hosted-demo controls.

## 1. Upload to GitHub

Extract the ZIP to a new folder. Create a GitHub repository (for example, ResearchIQ). Upload the entire extracted source tree, including frontend and backend. Never upload your private .env, API keys, database, virtual environment or node_modules. The included .gitignore protects the usual local secret and generated files; inspect your staged files before pushing.

## 2. Render backend

Open https://dashboard.render.com/ and select New > Web Service. Connect the GitHub repository.

| Field | Value |
| --- | --- |
| Name | researchiq-api (or another available name) |
| Runtime | Python |
| Branch | main (or your actual branch) |
| Root Directory | backend |
| Build Command | pip install -r requirements.txt |
| Start Command | gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 600 app:app |
| Instance Type | Free |
| Health Check Path | /api/health |

Under Environment Variables, add:

| Key | Value |
| --- | --- |
| PYTHON_VERSION | 3.12.16 |
| SERPER_API_KEY | your existing Serper key |
| GEMINI_API_KEY | your existing Gemini key |
| SEC_USER_AGENT | ResearchIQ followed by your real contact email |
| GEMINI_MODEL | your working model from local .env |
| GEMINI_FALLBACK_MODELS | your working fallback list, if applicable |
| DEPLOYMENT_MODE | 1 |
| DEMO_ACCESS_CODE | a strong randomly generated code (keep private) |
| DEMO_REQUEST_LIMIT | 8 |
| CORS_ORIGINS | https://your-actual-vercel-domain.vercel.app (update after step 3) |

Copy only appropriate values from your existing backend .env into Render's environment settings. Do not set PORT or upload the .env. If you prefer, the included render.yaml can be used as a Render Blueprint instead of creating a manual service; fill its prompted secrets and then set your working model variables.

Click Create Web Service. Once deployed, open its actual URL followed by /api/health. Expect a healthy JSON response.

## 3. Vercel frontend

Open https://vercel.com/new and import the same repository.

| Field | Value |
| --- | --- |
| Framework Preset | Vite |
| Root Directory | frontend |
| Node.js Version | 22.x |
| Install Command | npm ci |
| Build Command | npm run build |
| Output Directory | dist |
| Environment Variable | VITE_API_URL=https://your-actual-render-domain.onrender.com |

Use the actual backend origin (no /api suffix). Do not put secret provider keys or your access code into Vercel environment variables. Click Deploy. Copy the resulting production frontend URL.

## 4. Connect and verify

Return to Render > Environment and update CORS_ORIGINS to the exact Vercel origin without a trailing slash. Save and wait for redeployment. When the frontend is opened, submit Research Google. Enter your shared demo access code when prompted. Compare Google and Microsoft, and export a report.

If you want a fully public demo without a code, remove DEMO_ACCESS_CODE and explicitly set ALLOW_PUBLIC_DEMO=1 on Render. Keep DEPLOYMENT_MODE=1 and the low request limit. A public site can exhaust your provider quota; the access-code option is recommended.

## Hosted demo limits

- The access code is a shared demo gate, not individual user authentication. Do not enter private information.
- Hosted mode permits health checks and the two routes used by the UI. Other API endpoints are available locally but disabled on the demo.
- The backend accepts one expensive research or planning request at a time; the default is eight accepted submissions per rolling 24 hours per process, including unsuccessful requests. A research submission can perform many provider calls. The limiter resets when the server process restarts and is not a guaranteed billing cap. Keep provider-side spending and quotas capped as well. Use only free-tier models and search allowances if you want no provider charges.
- Render free service can sleep after inactivity and SQLite data can disappear on restarts or redeploys. This deployment is for a student portfolio/demo, not a production service.
- Direct HTTPS requests from the browser to Render avoid routing long jobs through Vercel functions. Provider latency and availability still vary.
- CORS is not authentication. Only allow your real frontend origin; do not use a wildcard.

## Local development

Continue using START_HERE.md. The default frontend points at localhost:5000 and demo mode is off unless enabled in the backend environment.

## Official hosting documentation

- https://render.com/docs/deploy-flask
- https://render.com/docs/free
- https://vercel.com/docs/frameworks/frontend/vite
