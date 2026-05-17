@echo off
title Voice Assistant - Debug
if not exist "%~dp0venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Run setup.bat first.
    pause
    exit /b 1
)
call "%~dp0venv\Scripts\activate.bat"
set BABY_DEBUG=1
python "%~dp0main.py"
pause
