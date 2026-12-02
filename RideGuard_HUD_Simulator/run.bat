@echo off
setlocal
cd /d "%~dp0"
if exist "..\firmware\.venv\Scripts\python.exe" (
    "..\firmware\.venv\Scripts\python.exe" desktop\main.py
) else (
    python desktop\main.py
)
endlocal
