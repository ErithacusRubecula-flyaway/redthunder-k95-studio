@echo off
title K95 Studio - RedThunder K95 RGB Controller
cd /d "C:\Users\felix\Documents\antigravity\charming-hypatia\k95-studio"
echo Starte K95 Studio auf http://127.0.0.1:8765 ...
start "" http://127.0.0.1:8765
".venv\Scripts\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8765
pause
