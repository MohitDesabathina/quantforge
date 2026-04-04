@echo off
cd /d "%~dp0"
set "QUANTFORGE_SUITE=%1"
.venv\Scripts\python.exe server.py
exit /b %errorlevel%
