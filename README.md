# BriefReady — AI-Powered Project Requirement Analyst

BriefReady transforms vague or incomplete client project requests into structured, editable project briefs without inventing requirements or presenting assumptions as confirmed facts.

**Workflow:** `Analyse → Clarify → Validate → Generate`

## Tech Stack
- **Frontend:** React.js with JavaScript (Vite) and Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic, and Uvicorn
- **Database:** Neon PostgreSQL in production; SQLite for local account and session data
- **AI:** Google Gemini API (`generateContent` JSON mode via `httpx`); Render is configured for `gemini-3.5-flash-lite`
- **Authentication:** Backend-managed signup and login with salted password hashes and HTTP-only session cookies
- **Draft storage:** Browser Local Storage; drafts stay in the current browser
- **Hosting:** Vercel Hobby for the frontend and Render Free for the backend, with Neon Free PostgreSQL

## Project Structure
```text
BriefReady/
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── routes/
│   │   │   ├── health.py
│   │   │   ├── analyze.py
│   │   │   ├── clarifications.py
│   │   │   └── brief.py
│   │   ├── schemas/
│   │   │   ├── health.py
│   │   │   ├── requirements.py
│   │   │   ├── clarifications.py
│   │   │   └── brief.py
│   │   └── services/
│   │       ├── gemini_client.py
│   │       ├── requirement_extractor.py
│   │       ├── evidence_validator.py
│   │       ├── clarification_service.py
│   │       └── brief_generator.py
│   └── tests/
│       ├── test_health.py
│       ├── test_phase2_analysis.py
│       └── test_phase4_5_6_workflow.py
└── frontend/
    ├── package.json
    ├── vite.config.js
    ├── tailwind.config.js
    └── src/
        ├── App.jsx
        ├── services/api.js
        ├── utils/storage.js
        └── components/
            ├── Header.jsx
            ├── ModeSelector.jsx
            ├── RequestInput.jsx
            ├── AnalysisDashboard.jsx
            ├── ClarificationAssistant.jsx
            ├── BriefWorkspace.jsx
            └── SavedDraftsPanel.jsx
```

## Live Deployment

- **Frontend:** [BriefReady on Vercel](https://brief-ready-sandy.vercel.app/)
- **Backend API:** [BriefReady API on Render](https://briefready-api-nikhila-dhevi-r.onrender.com/)
- **Health check:** [API status](https://briefready-api-nikhila-dhevi-r.onrender.com/api/health)
- **API documentation:** [Swagger UI](https://briefready-api-nikhila-dhevi-r.onrender.com/docs)

## API Endpoints
- `GET /api/health` — Backend readiness, Gemini key status (boolean only), and MVP limits
- `POST /api/analyze` — Extract and evidence-validate `Confirmed`, `Unclear`, and `Missing` requirements
- `POST /api/clarifications/generate` — Generate up to 4 prioritised questions per round (max 3 rounds)
- `POST /api/clarifications/apply` — Revalidate and store user answers separately from original quotes
- `POST /api/brief/generate` — Generate a validated 10-section brief and deliverables checklist

## MVP Limits
- 5 analyses per user per day (tracked in Browser Local Storage; limit config ready server-side)
- 5,000 characters maximum per client request
- Maximum 3 clarification rounds per project
- Unlimited local editing, copying, and draft storage

## Running Locally

BriefReady asks users to sign in or create an account when they analyse a request.
Passwords are salted and hashed; login sessions use an HTTP-only cookie. The
signup name is also the username, and users can sign in with that name or their
email address. Names and email addresses are unique without regard to case.
Drafts remain in the current browser's local storage and are not synced between
devices or accounts.

Local development uses `backend/briefready_auth.sqlite3`. Production requires a
PostgreSQL `DATABASE_URL`; the API refuses to start in production without it,
because Render's free filesystem does not persist SQLite data. Production
session cookies are Secure, HttpOnly, and SameSite=Lax. In production, the
browser calls the API through Vercel's same-origin `/api` rewrite.

### 1. Backend (FastAPI)
```bash
cd backend
cp .env.example .env
# Edit backend/.env and add your real GEMINI_API_KEY
pip3 install -r requirements.txt
python3 -m uvicorn app.main:app --reload --port 8000
```
- Health check: `http://127.0.0.1:8000/api/health`
- Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Frontend (React + Tailwind)
```bash
cd frontend
npm install
npm run dev
```
- Open `http://localhost:5173` in your browser.

### 3. Run Automated Tests
```bash
cd backend
python3 -m pytest -v
```

## Free Demo Deployment (Vercel + Render + Neon)

The repository includes a Render Blueprint and Vercel configuration. They are
set up for a personal or student demo using the providers' free tiers. They do
not create a paid service, persistent Render disk, or Render database.

### Before you start

- Create a **Neon Free** PostgreSQL project. Choose a region close to the Render
  service, and copy its pooled connection string with SSL enabled. Keep the URL
  private.
- Create a free Gemini API key in [Google AI Studio](https://aistudio.google.com/app/apikey).
  Keep the key private. The configured model is `gemini-3.5-flash-lite`.
- Do not put either value in GitHub or in a `VITE_*` variable. The API key and
  database URL belong only in Render's backend environment.

### 1. Deploy the backend on Render

1. Open [Render Blueprints](https://dashboard.render.com/blueprints) and create
   a Blueprint from `Nikhila-Dhevi-R/Brief-Ready`.
2. Render reads the repository's `render.yaml`. It sets the root directory to
   `backend`, selects the **Free** web-service plan, pins Python 3.13.18, runs
   the FastAPI server on Render's `$PORT`, and checks `/api/health`.
3. When prompted, enter the Neon connection string for `DATABASE_URL` and the
   Google AI Studio key for `GEMINI_API_KEY`. The Blueprint intentionally keeps
   both values out of the repository. Leave the service on **Free**.
4. Wait for the first deploy to finish, then open
   `https://briefready-api-nikhila-dhevi-r.onrender.com/api/health`. If Render
   assigns a different service URL, update the destination in
   `frontend/vercel.json` to match before deploying the frontend.

### 2. Deploy the frontend on Vercel

1. Import the same GitHub repository into [Vercel](https://vercel.com/new).
2. Set **Root Directory** to `frontend`.
3. Keep the project on the **Hobby** plan. The checked-in `frontend/vercel.json`
   sets the Vite build command, `dist` output directory, SPA fallback, and
   same-origin `/api/*` proxy to Render. No Vercel environment variables are
   needed.
4. Leave `VITE_API_BASE_URL` unset in production. This keeps login cookies on
   the Vercel site while Vercel forwards API traffic to Render.

### 3. Check the deployed flow

- Open the Vercel URL and check that the API status indicator reaches the
  backend.
- Sign up with a fresh account, sign out, and sign back in. Production accounts
  live in Neon; local SQLite accounts are not migrated.
- Analyse a sample request and try a clarification. Do not use confidential
  client information with the free Gemini API tier.
- Refresh the page and confirm the account remains signed in. Saved project
  drafts still live in that browser's local storage.

### Free-tier limits and data handling

- **Vercel Hobby** is restricted to personal, non-commercial use. Vercel pauses
  Hobby projects when included usage limits are exceeded. Do not use this plan
  for a startup, paid project, or other deployment intended for financial gain.
  In that case, a free Vercel deployment would violate the plan terms:
  [Hobby plan](https://vercel.com/docs/plans/hobby),
  [fair-use rules](https://vercel.com/docs/limits/fair-use-guidelines).
- **Render Free** sleeps after 15 minutes without traffic and can take about a
  minute to wake. It uses temporary local storage and can restart at any time.
  Its free Postgres databases expire after 30 days, so this setup deliberately
  uses Neon instead. Render's free-instance hours and build/bandwidth quotas
  can limit or pause service. Render can charge usage-based overages when a
  payment method is attached, so keep a payment method off for a strict $0
  deployment:
  [Render free services](https://render.com/docs/free).
- **Neon Free** currently includes 100 compute-unit hours per project per
  month, 1 GB storage per project, and 5 GB egress. When a free quota is reached,
  the database may become unavailable until usage resets or the limit changes.
  Check the current [Neon FAQ](https://neon.com/faqs).
- **Gemini API Free** has model-specific rate limits and Google may use content
  from the free tier to improve its products. Avoid personal, confidential, or
  client-sensitive information:
  [Gemini API pricing and data use](https://ai.google.dev/gemini-api/docs/pricing).
- Provider limits and terms can change. Keep every service on its free plan and
  do not attach a payment method, enable billing, or select an upgrade if you
  need the deployment to remain free. Treat this as a demo, not a production
  service with uptime guarantees, password recovery, or server-side abuse
  controls.
