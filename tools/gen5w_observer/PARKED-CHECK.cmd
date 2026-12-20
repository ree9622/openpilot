@echo off
setlocal
cd /d "%~dp0"
python -B -X utf8 parked_check.py
set "result=%errorlevel%"
pause
exit /b %result%
