@echo off
rem Renews the read-only Gmail authorisation (it expires after 7 days, see D-010).
cd /d "%~dp0"
".venv\Scripts\python.exe" -m agents.a1_job_finder.sources.gmail --authorize
pause
