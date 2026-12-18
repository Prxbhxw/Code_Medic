@echo off
cd /d "%~dp0"
if exist .venv-win\Scripts\python.exe (
  set "CODEMEDIC_PYTHON=.venv-win\Scripts\python.exe"
) else if exist .venv\Scripts\python.exe (
  set "CODEMEDIC_PYTHON=.venv\Scripts\python.exe"
) else (
  python -m venv .venv
  if errorlevel 1 exit /b 1
  set "CODEMEDIC_PYTHON=.venv\Scripts\python.exe"
)
"%CODEMEDIC_PYTHON%" -c "import uvicorn, app.main; from app.services.offline import lint; lint('pass')" >nul 2>&1
if errorlevel 1 (
  "%CODEMEDIC_PYTHON%" -m pip install -r requirements.txt
  if errorlevel 1 exit /b 1
)
if not exist .env copy .env.example .env >nul
"%CODEMEDIC_PYTHON%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
