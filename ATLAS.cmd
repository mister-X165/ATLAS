@echo off
cd /d "%~dp0"
curl.exe -sf http://127.0.0.1:1234/v1/models >nul || lms server start --bind 127.0.0.1 --port 1234
curl.exe -sf http://127.0.0.1:8765/ >nul || start "ATLAS" /min ".venv\Scripts\python.exe" main.py
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8765/
