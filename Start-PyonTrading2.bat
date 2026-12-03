@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Setup has not completed. Run setup.bat first. & exit /b 1)
.venv\Scripts\python.exe scripts\launch.py %*
if errorlevel 1 (pause & exit /b 1)

