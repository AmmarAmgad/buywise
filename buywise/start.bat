@echo off
rem Starts BuyWise. The first run also installs what it needs.
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  echo Creating the Python environment...
  py -3.11 -m venv .venv || goto failed
)
.venv\Scripts\python -c "import chromadb, fastapi, uvicorn, dotenv, google.genai" 2>nul
if errorlevel 1 (
  echo Installing Python packages...
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto failed
)

if not exist frontend\node_modules (
  echo Installing interface packages...
  call npm ci --prefix frontend || goto failed
)
echo Building the interface...
call npm run build --silent --prefix frontend || goto failed

set PYTHONPATH=backend
.venv\Scripts\python -m app.serve %* || goto failed
exit /b 0

:failed
echo.
echo BuyWise did not start. The message above says why.
if "%~1"=="" pause
exit /b 1
