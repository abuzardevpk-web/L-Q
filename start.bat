@echo off
title L&Q AI Launcher (Learn & Question)
color 0B

echo ========================================================
echo                 L&Q AI Platform Launcher
echo              (Learn and Question Programs)
echo ========================================================
echo.

cd /d "%~dp0"

:: 1. Ensure backend environment configuration exists
if not exist "backend\.env" (
    echo [*] Creating backend\.env from .env.example...
    copy "backend\.env.example" "backend\.env" >nul
)

:: 2. Check if backend virtual environment exists
if not exist "backend\.venv" (
    echo [*] Setting up Python virtual environment in backend\.venv...
    python -m venv backend\.venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment. Ensure Python is installed.
        pause
        exit /b 1
    )
    echo [*] Installing backend dependencies...
    call backend\.venv\Scripts\activate
    pip install -r backend\requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install backend requirements.
        pause
        exit /b 1
    )
)

:: 3. Check if frontend node_modules exists
if not exist "frontend\node_modules" (
    echo [*] Installing frontend npm packages...
    cd /d "%~dp0frontend"
    call npm install
    cd /d "%~dp0"
    if errorlevel 1 (
        echo [ERROR] Failed to install npm packages. Ensure Node.js is installed.
        pause
        exit /b 1
    )
)

echo.
echo [*] Starting Backend Service (FastAPI on http://127.0.0.1:8000)...
start "L&Q AI - Backend" cmd /k "cd /d "%~dp0backend" && call .venv\Scripts\activate && uvicorn app.main:app --reload --port 8000"

echo [*] Starting Frontend Service (Vite on http://localhost:5173)...
start "L&Q AI - Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo ========================================================
echo              L&Q AI is up and running!
echo ========================================================
echo.
echo  - Frontend IDE:          http://localhost:5173
echo  - Backend API:           http://127.0.0.1:8000
echo  - Interactive Swagger:   http://127.0.0.1:8000/docs
echo.
echo  Demo Credentials:
echo   - Student:  student@codetutor.ai  /  Student123
echo   - Admin:    admin@codetutor.ai    /  Admin1234
echo.
echo  AI Agent Note:
echo   - L&Q AI uses Online LLM APIs (Ollama Cloud, OpenAI,
echo     Groq, OpenRouter, Gemini, Anthropic).
echo   - Any user can add & select their own API Agent in the UI!
echo.
echo ========================================================
echo Waiting for servers to initialize...
timeout /t 3 >nul

echo Opening browser...
start http://localhost:5173

echo.
echo Press any key to close this launcher window (servers keep running)...
pause >nul
