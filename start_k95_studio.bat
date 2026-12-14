@echo off
title K95 Studio - RedThunder K95 RGB Controller
cd /d "%~dp0"
echo Starting K95 Studio on http://127.0.0.1:8765 ...
start "" http://127.0.0.1:8765
".venv\Scripts\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8765
pause
