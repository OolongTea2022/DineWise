@echo off
REM ==============================================================
REM  DineWise - set up and start everything on Windows.
REM  Double-click this file, or run  start-dev.bat  in a terminal.
REM  Safe to run again: it only installs what is missing.
REM  Needs: Python 3.11+, Node.js 18+, Docker Desktop (running).
REM ==============================================================
setlocal
set ROOT=%~dp0
set LOGS=%ROOT%.dev-logs
if not exist "%LOGS%" mkdir "%LOGS%"
set LOG=%LOGS%\setup.log
echo DineWise setup started %date% %time% > "%LOG%"

echo.
echo [1/6] Python packages (backend\.venv) ...
cd /d "%ROOT%backend"
if not exist .venv (
  python -m venv .venv >> "%LOG%" 2>&1 || goto :fail
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements-dev.txt >> "%LOG%" 2>&1 || goto :fail
if not exist .env copy .env.example .env >> "%LOG%" 2>&1

echo [2/6] Database (Docker Postgres) ...
docker compose up -d >> "%LOG%" 2>&1 || echo     Docker did not start. If your database is already running, this is OK.

echo [3/6] Tables (alembic upgrade head) ...
alembic upgrade head >> "%LOG%" 2>&1 || goto :fail

echo [4/6] Restaurants and demo data ...
python -m app.scripts.seed >> "%LOG%" 2>&1 || goto :fail

echo [5/6] Frontend packages (npm install) ...
cd /d "%ROOT%frontend"
if not exist node_modules (
  call npm install >> "%LOG%" 2>&1 || goto :fail
)

echo [6/6] Starting the servers in two new windows ...
start "DineWise API (port 8000)" cmd /k "cd /d %ROOT%backend && .venv\Scripts\activate.bat && uvicorn app.main:app --reload --port 8000 --log-config logging.dev.json"
start "DineWise Web (port 5173)" cmd /k "cd /d %ROOT%frontend && npm run dev"
timeout /t 5 /nobreak > nul
start "" http://localhost:5173

echo.
echo Done! The website is at http://localhost:5173
echo The API docs are at   http://localhost:8000/docs
echo Demo login: demo@dinewise.app / dinewise123
echo To stop: close the two server windows.
echo.
pause
exit /b 0

:fail
echo.
echo Something failed. Open this file to see why:
echo   %LOG%
echo.
pause
exit /b 1
