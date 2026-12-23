@echo off
rem Windows. The steps are in build.py.
cd /d "%~dp0"
if not defined PYTHON set "PYTHON=python"
"%PYTHON%" build.py
exit /b %errorlevel%
