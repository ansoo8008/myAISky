@echo off
rem myAISky backend launcher - run from anywhere; always starts from the project root.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [myAISky] .venv not found. Create it first:
    echo     py -m venv .venv
    echo     .venv\Scripts\pip install -r requirements.txt
    exit /b 1
)

echo [myAISky] Backend: http://localhost:8000  (Ctrl+C to stop)
".venv\Scripts\python.exe" -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
