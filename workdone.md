# Work Done — L&Q AI (Learn & Question)

This document summarizes all development, enhancements, optimizations, and verification performed on the **L&Q AI (Learn & Question)** platform (originally proposed as CodeTutor AI in the Project Approval Document).

---

## 1. Rebranding & Modern UI Theme Overhaul

Rebranded the entire application to **L&Q AI (Learn & Question)** with a modern dark-mode design system:

- **Brand Identity & Copy**:
  - Updated titles, headers, chat labels, landing copy, and AI system prompts (`backend/app/prompts.py`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/__init__.py`).
  - Updated frontend pages and shell (`frontend/index.html`, `frontend/src/App.jsx`, `frontend/src/components/Layout.jsx`, `frontend/src/pages/Landing.jsx`, `frontend/src/pages/Login.jsx`, `frontend/src/pages/Register.jsx`, `frontend/src/pages/Workspace.jsx`).
  - Updated `README.md` and `start.bat`.
- **Visual Design System (`frontend/tailwind.config.js`, `frontend/src/index.css`)**:
  - Replaced the previous serif/green palette with **Plus Jakarta Sans** + **IBM Plex Mono** typography.
  - Applied an obsidian midnight background (`#080c14`) with a deep indigo radial gradient (`#1e1b4b`), glassmorphic cards (`#0d1322`), electric sky/cyan/indigo gradient buttons, and custom dark scrollbars.

---

## 2. Local & Online Ollama LLM Selection

Added flexible support for switching between **Local Ollama** (private, offline) and **Online Ollama** (Ollama Cloud at `https://ollama.com` or custom HTTPS Ollama endpoints):

- **Backend Configuration & Persistence**:
  - Added `ollama_mode`, `online_ollama_base_url`, `online_ollama_model`, and `online_ollama_api_key` to `Settings` in `backend/app/config.py` and documented them in `backend/.env.example`.
  - Updated `seed()` and added `_load_persisted_settings()` in `backend/app/main.py` so `SystemSetting` values persist across backend restarts.
  - Updated `GET /api/admin/settings` and `PUT /api/admin/settings` in `backend/app/routers/admin.py` to manage both local and online Ollama settings without leaking saved API keys.
- **Provider & API Routing**:
  - Extended `OllamaProvider` in `backend/app/ai_provider.py` to support `mode="local"` and `mode="online"`, `Authorization: Bearer <api_key>` headers, automatic local model discovery, and per-request HTTPS overrides in `get_provider()`.
  - Added optional `ai_mode`, `online_base_url`, `online_model`, and `online_api_key` fields to `TutorBaseIn` (`backend/app/schemas.py`) and wired them through `backend/app/routers/tutor.py`, `backend/app/routers/dashboard.py`, and `backend/app/services.py`.
  - Expanded `GET /api/health` to report both `local` and `online` statuses and added `POST /api/health/check-online` in `backend/app/main.py` to test online connectivity.
- **Frontend Mode Switcher & Settings**:
  - Created `frontend/src/aiConfig.js` to store and sync AI provider preferences via `localStorage` and window events (`lqai:aiconfig`).
  - Added a **Local Ollama / Online Ollama** toggle and settings trigger in `frontend/src/pages/Workspace.jsx`.
  - Upgraded the navbar AI status pill and **Ollama LLM Settings** modal in `frontend/src/components/Layout.jsx` with a mode switcher, online URL/model/API key inputs, and a **Test Online Connection** button.
  - Updated the **Model** tab in `frontend/src/pages/Admin.jsx` for configuring default Local and Online Ollama settings.

---

## 3. Code Analysis & AI Performance Fixes

Resolved bottlenecks that caused code analysis and tutoring requests to take too long:

- **Static Analysis Optimization (`backend/app/analysis.py`)**:
  - Removed the `npx --yes eslint ...` fallback in `_analyze_javascript()`, which previously spawned `npx` with a 20-second timeout when `eslint` was not installed. Replaced it with a cached `_find_eslint_bin()` lookup (3-second stdin check only when `eslint` is installed) and immediate in-memory `_js_bracket_check()` + `_js_heuristics()`.
  - Cached `_find_ruff_bin()` with `@lru_cache` and switched `_run_ruff()` to pass code via `stdin` (`--no-cache`, 3-second timeout) instead of creating/deleting temporary files.
- **Faster AI Inference & Health Probes (`backend/app/ai_provider.py`, `backend/app/prompts.py`)**:
  - Consolidated redundant `/api/tags` HTTP calls into a single `OllamaProvider.probe()` method (`1.2s` local / `4.0s` online timeout).
  - Added `"keep_alive": "10m"` for local Ollama so the model remains loaded in memory, plus bounded `"num_ctx": 4096` and `"num_predict": 750` options.
  - Tuned `explain_prompt()` to request concise explanations for up to 15 key lines, avoiding excessive token generation on longer scripts.
  - Updated `OllamaProvider.generate_json()` to pass `prompt` into `fallback_for()` on mid-request errors so rule-based line readings and concepts are preserved.
- **Responsive Workspace UX (`frontend/src/pages/Workspace.jsx`)**:
  - Removed the redundant sequential snapshot save before tutor calls (the backend saves the snapshot inside `run_tutor()`).
  - Executed `/api/tutor/analyze` in parallel with the tutor AI request so rule-based syntax and lint findings render immediately while the LLM generates its response.
  - Added a **⚡ Check** button for instant static pre-checks, a live elapsed timer (`Analyzing… (Xs)`), and model/latency indicators.

---

## 4. Static Analyzer Expansion & 15-Sample AI Evaluation

- **Python AST & JS Heuristic Checks (`backend/app/analysis.py`, `backend/app/ai_provider.py`)**:
  - Added AST checks in `_python_ast_checks()` for swallowed exceptions (`except ...: pass`), `len()` subscript indexing (`items[len(items)]`), function call argument count mismatches, unmodified `while` loop variables, recursive functions missing base-case conditionals, string-to-variable `+` concatenation, boundary-excluding `>` / `<` conditions, and slice upper-bound mismatches (`first_three`).
  - Added deep chained property access detection (`obj.prop.subprop` without `?.`) in `_js_heuristics()`.
  - Expanded `_guess_concepts()` to map all 14 concept slugs cleanly.
- **Evaluation Benchmark (`backend/eval_samples.py`, `docs/TEST_CASES.md`)**:
  - Created `backend/eval_samples.py` and evaluated all **15** sample programs in `backend/samples/`, achieving **15/15 (100.0%)** accurate bug detection and concept tagging.
  - Updated `docs/TEST_CASES.md` with the completed evaluation table.

---

## 5. Interactive Workspace, Dashboard, History & API Docs

- **Workspace Enhancements (`frontend/src/pages/Workspace.jsx`)**:
  - Connected rule-based findings and line-by-line explanations directly to the Monaco Editor using `deltaDecorations` (`highlightLine()`), revealing and highlighting clicked lines.
  - Added a 1-click **Apply Fix to Editor** button on Hint 3 solutions and an inline feedback comment box.
- **Learning Analytics (`frontend/src/pages/Dashboard.jsx`)**:
  - Added per-concept **Practice** buttons to generate targeted exercises for specific weak concepts, copy-to-clipboard buttons for starter code, and active AI mode forwarding (`ai_mode`).
- **History View (`frontend/src/pages/History.jsx`)**:
  - Replaced raw JSON dumps with structured cards per request type (`explain`, `error`, `debug`, `chat`) with an optional **View Raw JSON** toggle.
- **Postman Collection (`docs/postman_collection.json`)**:
  - Expanded into a full multi-module collection covering Health, Auth, Workspace/Sessions, Tutor (`analyze`, `explain`, `error`, `debug` levels 1–3, `chat`, `feedback`, `history`), Learning Analytics, and Administration endpoints.

---

## 6. Windows Launcher & Version Control

- **One-Click Windows Launcher (`start.bat`)**:
  - Created `start.bat` to auto-create `backend\.env` from `.env.example`, verify/set up `backend\.venv` and `frontend\node_modules`, start `ollama serve` in the background if installed, launch the FastAPI backend (`:8000`) and Vite frontend (`:5173`), and open the browser automatically.
- **Git Setup (`.gitignore`)**:
  - Initialized the Git repository and updated `.gitignore` to ignore root and backend `*.db` SQLite databases, `.env`, `.venv`, `node_modules/`, and `dist/`.

---

## 7. Verification Summary

- **Automated Backend Tests (`backend\.venv\Scripts\pytest backend\tests -v`)**: **12/12 passed** (`test_ai_provider.py`, `test_analysis.py`, `test_auth_api.py`).
- **Sample Benchmark (`backend\.venv\Scripts\python backend\eval_samples.py`)**: **15/15 passed (100.0%)**.
- **Frontend Production Build (`npm --prefix frontend run build`)**: Built cleanly via Vite into `frontend/dist/`.
