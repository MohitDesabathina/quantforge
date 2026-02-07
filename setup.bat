@echo off
cd /d "%~dp0"
set "QUANTFORGE_SUITE=%1"
if not defined PYTHON set "PYTHON=python"
"%PYTHON%" -IB setup.py %*
exit /b %errorlevel%
