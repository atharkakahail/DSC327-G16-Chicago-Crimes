@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3.14 -m streamlit run dashboard/app.py
    if errorlevel 1 py -3.11 -m streamlit run dashboard/app.py
) else (
    python -m streamlit run dashboard/app.py
)
