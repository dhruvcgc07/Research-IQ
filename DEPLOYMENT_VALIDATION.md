# Deployment package validation

- All 63 backend unit and integration tests passed (60 original V11 tests plus 3 hosted-demo tests).
- Local frontend production build passed.
- Frontend production build with an example hosted VITE_API_URL passed; the compiled bundle includes that URL.
- Flask test client verified allowed-origin CORS preflight with the demo-code header, denial of an unrelated origin's CORS permission, access-code requirement and health endpoint.
- Live Render/Vercel deployment, Gunicorn startup on Render, and provider calls using your credentials have not been performed. Deploy using DEPLOYMENT.md and verify /api/health and a real company query.
