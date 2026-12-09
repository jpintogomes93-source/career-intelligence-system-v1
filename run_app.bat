@echo off
rem Opens the Career Intelligence app in the browser (http://localhost:8501).
rem Keep this window open while you use the app; close it to stop the app.
cd /d "%~dp0"
start "" http://localhost:8501
".venv\Scripts\python.exe" -m streamlit run app\streamlit_app.py --server.headless true --browser.gatherUsageStats false
pause
