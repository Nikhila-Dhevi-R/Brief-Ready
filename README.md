# BriefReady — AI-Powered Project Requirement Analyst

BriefReady is a full-stack, AI-assisted requirements analysis platform that turns unstructured client requests into clear, actionable project briefs. It preserves traceability to the original request and separates confirmed requirements from ambiguity and open decisions, helping teams clarify scope before development begins.

Designed for freelancers, students, and small development teams, BriefReady combines Gemini-powered analysis with evidence validation and human review. Its guided workflow produces a copy-ready project prompt and an itemized checklist that keeps requirements and client responses visible.

**Workflow:** `Analyse → Clarify → Validate → Generate`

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
