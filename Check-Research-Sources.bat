@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Local Python environment is missing. Run the project setup first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "scripts\source-doctor.py" --references-only
set "PYON_CHECK_EXIT=%ERRORLEVEL%"
echo.
echo Exit 0: caches available. Exit 2: optional attention needed. Exit 1: service/check unavailable.
pause
exit /b %PYON_CHECK_EXIT%
