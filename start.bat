@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys; sys.exit(sys.version_info < (3, 11))"
if errorlevel 1 (echo Python 3.11 or newer is required. & pause & exit /b 1)
pushd web
if not exist "node_modules\.bin\vite.cmd" (
  call npm ci
  if errorlevel 1 (popd & pause & exit /b 1)
)
call npm run build
if errorlevel 1 (popd & pause & exit /b 1)
popd
"%PY%" server.py --port 8123 --open
pause
