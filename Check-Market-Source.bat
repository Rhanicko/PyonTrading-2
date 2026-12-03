@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing. Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scripts\source-doctor.py %*
echo.
echo Help: docs\SOURCE_TROUBLESHOOTING.md
pause
