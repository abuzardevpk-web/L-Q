# L&Q AI (Learn & Question)

An AI-powered web platform for learning to code, debug, and understand programs. Students learn and question code with line-by-line explanations, plain-language error decoding, 3-tier graduated hint debugging, code-aware conversational chat, and concept-tagged learning analytics. Submitted code is treated as text and is **never executed** on the server.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | React, Tailwind CSS, Monaco Editor, Recharts |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Database | SQLite (development) / PostgreSQL |
| Analysis | Python `ast`, Ruff, ESLint heuristics |
| AI | Ollama via an `AIProvider` interface, with a heuristic fallback |
| Security | JWT, bcrypt, rate limiting |

## Quick start

### One-Click Startup (Windows)

Double-click `start.bat` in the project root, or run:

```bat
start.bat
```

This checks environments, launches both the FastAPI backend and Vite frontend in dedicated terminal windows, displays demo credentials, and automatically opens the platform in your browser at `http://localhost:5173`.

---

### Manual Startup

#### 1. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

Demo accounts (created on first start):

- Student: `student@codetutor.ai` / `Student123`
- Admin: `admin@codetutor.ai` / `Admin1234`

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (Vite proxies `/api` to the backend).

### 3. Optional local model (Ollama)

Install [Ollama](https://ollama.com), then:

```bash
ollama pull qwen2.5-coder:1.5b
ollama serve
```

If Ollama is not running, the tutor still responds using rule-based analysis so the demo does not fail.

PostgreSQL: set `DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/codetutor` in `backend/.env`.

## Features mapped to the approval document

1. Responsive workspace with Monaco editor (Python and JavaScript)
2. Explain code at beginner / intermediate / advanced
3. Explain compiler and runtime errors
4. Hint-based debugger (nudge → specific hint → full solution)
5. Code-aware chat saved per session
6. Concept-tagged mistakes and progress dashboard
7. Practice exercises for weak topics
8. JWT auth, student vs admin roles, admin panel
9. Local Ollama provider; no per-request API cost

## Tests

```bash
cd backend
pytest
```

Sample buggy programs live in `backend/samples/` for AI evaluation.

## Project layout

```
backend/app/          FastAPI app, models, analysis, AI provider
backend/tests/        pytest
frontend/src/pages    Workspace, dashboard, history, admin
```
