@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
 echo Python launcher not found. Install Python 3.11+ and enable PATH.
 pause
 exit /b 1
)
if not exist .venv\Scripts\python.exe (
 py -m venv .venv
 if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install --upgrade pip
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
if not exist .env copy .env.example .env >nul
echo.
echo Starting CodeMedic AI at http://127.0.0.1:8000
start "" "http://127.0.0.1:8000"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
exit /b 0
:fail
echo Setup failed. Check internet connection, Python installation, and the error above.
pause
exit /b 1
