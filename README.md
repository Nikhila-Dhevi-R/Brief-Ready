# BriefReady — AI-Powered Project Requirement Analyst

BriefReady transforms vague or incomplete client project requests into structured, editable project briefs without inventing requirements or presenting assumptions as confirmed facts.

**Workflow:** `Analyse → Clarify → Validate → Generate`

## Live Deployment

- **Frontend:** [BriefReady on Vercel](https://brief-ready-sandy.vercel.app/)
- **Backend API:** [BriefReady API on Render](https://briefready-api-nikhila-dhevi-r.onrender.com/)
- **Health check:** [API status](https://briefready-api-nikhila-dhevi-r.onrender.com/api/health)
- **API documentation:** [Swagger UI](https://briefready-api-nikhila-dhevi-r.onrender.com/docs)

## Product & Engineering Highlights

- **Evidence-grounded analysis:** Classifies project details as `Confirmed`, `Unclear`, or `Missing`, preserving source quotes and validating AI output against the original request.
- **Adaptive clarification:** Generates follow-up questions from the specific project context and user responses instead of relying on a fixed questionnaire.
- **Structured project briefs:** Produces a cohesive, heading-based prompt from confirmed details, ready to copy into a development workflow.
- **Requirement-level tracking:** Provides a checklist that records each project requirement and the user’s response.
- **Full-stack account flow:** Implements signup and login with salted password hashes and HTTP-only session cookies.
- **Modular architecture:** Separates the React interface from FastAPI routes, schemas, and analysis services.
- **Responsive interface:** Delivers an accessible project workflow across desktop, tablet, and mobile layouts.

## Tech Stack
- **Frontend:** React.js + Tailwind CSS (Vite)
- **Backend:** Python + FastAPI + Pydantic
- **AI:** Google Gemini API (`generateContent` JSON mode via `httpx`)
- **Local Persistence:** Browser Local Storage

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

## Running locally

Install Git, Python 3.13, and Node.js 20 or newer. An API key for Gemini or OpenAI is needed for AI features.

```bash
git clone https://github.com/Nikhila-Dhevi-R/Brief-Ready.git
cd Brief-Ready
```

### Backend on Windows (PowerShell)

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

### Backend on macOS or Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Open .env in an editor.
```

Set `GEMINI_API_KEY` and/or `OPENAI_API_KEY` in `backend/.env`. For local development, leave `DATABASE_URL` empty and set:

```dotenv
APP_ENV=development
AUTH_COOKIE_SECURE=false
AUTH_COOKIE_SAMESITE=lax
```

The example file uses production cookie settings; the local settings above allow sign-in over HTTP. Keep your `.env` and API keys private.

Start the backend in the same terminal:

```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open [API health](http://127.0.0.1:8000/api/health) or [API documentation](http://127.0.0.1:8000/docs) to verify the backend.

### Frontend

Open a second terminal in the project directory:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Keep both terminals running. Vite forwards `/api` requests to port 8000; if either port is occupied, stop the other service or update the Vite proxy to match the backend port. Default CORS settings allow the frontend on port 5173.

Create an account in the local app to analyse a request. Local accounts and project data use `backend/briefready_auth.sqlite3`; browser drafts remain in the current browser profile. Local accounts are separate from the deployed app.

### Tests and build

From `backend`, with the virtual environment activated:

```bash
python -m pytest -q
```

From `frontend`:

```bash
npm run build
```

Run frontend tests in Bash:

```bash
node --test src/utils/*.test.js src/components/*.test.js
```

Or in PowerShell:

```powershell
node --test (Get-ChildItem src/utils/*.test.js, src/components/*.test.js | ForEach-Object FullName)
```

## Database migrations

The backend includes an additive, versioned migration runner. It does not drop existing users or projects.

```bash
cd backend
python3 migrate.py
```

Migrations run automatically when the backend opens SQLite or PostgreSQL. Set `DATABASE_URL` to Neon PostgreSQL for production and leave it empty for local SQLite.

## Production deployment

- **Database:** Set `DATABASE_URL` to the Neon PostgreSQL connection string. The application creates the existing `users` and `sessions` tables and uses PostgreSQL-compatible queries. Leave `DATABASE_URL` empty locally for SQLite at `backend/briefready_auth.sqlite3`.
- **Backend (Render):** Use `render.yaml`, set the Gemini/OpenAI key, `DATABASE_URL`, and exact frontend `CORS_ORIGINS`.
- **Frontend (Vercel):** Set `VITE_API_BASE_URL` to the Render backend URL. `vercel.json` preserves the Vite SPA routes.
- **Cross-origin cookies:** Production settings should use `AUTH_COOKIE_SECURE=true` and `AUTH_COOKIE_SAMESITE=none`; CORS must allow the Vercel origin and credentials.

## Vercel and Render environment variables

Render backend variables:
- `DATABASE_URL`
- `GEMINI_API_KEY` and/or `OPENAI_API_KEY`
- `CORS_ORIGINS` with the exact Vercel origin
- `AUTH_COOKIE_SECURE=true`
- `AUTH_COOKIE_SAMESITE=none`

Vercel frontend variables:
- `VITE_API_BASE_URL` set to the Render backend URL, or leave it empty behind an API proxy

Never commit API keys or database URLs.
