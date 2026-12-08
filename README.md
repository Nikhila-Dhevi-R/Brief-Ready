# BriefReady — AI-Powered Project Requirement Analyst

BriefReady transforms vague or incomplete client project requests into structured, editable project briefs without inventing requirements or presenting assumptions as confirmed facts.

**Workflow:** `Analyse → Clarify → Validate → Generate`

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

## Running Locally

BriefReady asks users to sign in or create an account when they analyse a request.
For local development, accounts are stored in `backend/briefready_auth.sqlite3`;
passwords are salted and hashed, and login sessions use an HTTP-only cookie.
The signup name is also the username; users may sign in with that name or their
email address. Names and email addresses must be unique. Drafts remain in browser
local storage and are shared by people using the same browser profile. This local
authentication setup is not a production deployment configuration; production
needs HTTPS, secure cookies, rate limiting, and account recovery.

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
