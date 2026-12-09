@echo off
rem Weekly pipeline of the Career Intelligence System: A1 (find jobs) -> A3 (analyse) -> A5 (shortlist).
rem Double-click this file to run it. It takes about 15-20 minutes.
rem Optional: run_weekly.bat --a3-limit 5   (analyse fewer jobs, to save the Claude Pro usage limit)

cd /d "%~dp0"
chcp 65001 > nul
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" -m agents.orchestrator.run_weekly %*
echo.
echo The shortlist report is in the folder data\reports
pause
