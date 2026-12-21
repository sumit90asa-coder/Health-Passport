@echo off
setlocal
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Python venv not found at backend\.venv. Create it and install requirements first.
  pause
  exit /b 1
)

if not exist "..\.env" (
  echo [WARN] .env not found at repo root. Copy .env.example to .env and fill in your credentials.
)

if "%DATABASE_URL%"=="" (
  set "DATABASE_URL=postgresql+psycopg://health_passport:health_passport@localhost:5432/health_passport"
)

echo Checking PostgreSQL / backend dependencies...
.venv\Scripts\python.exe -c "import fastapi, uvicorn, sqlalchemy, psycopg, sarvamai" || (
  echo [ERROR] Missing Python dependencies. Run: .venv\Scripts\pip install -r requirements.txt
  pause
  exit /b 1
)

echo Starting Health Passport FastAPI server on http://0.0.0.0:8000 ...
.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
