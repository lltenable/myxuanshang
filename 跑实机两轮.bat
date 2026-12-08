@echo off
chcp 65001 >nul
cd /d "C:\Users\Administrator\Desktop\自动悬赏"
".venv\Scripts\python.exe" -u tracker_run.py --verify-four --seconds 1800 --batches 2
echo.
echo [退出码] %ERRORLEVEL%
timeout /t 30
