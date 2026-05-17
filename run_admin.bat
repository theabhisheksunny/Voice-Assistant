@echo off
title Voice Assistant - Admin
if not exist "%~dp0venv\Scripts\pythonw.exe" (
    echo [ERROR] Virtual environment not found. Run setup.bat first.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process '%~dp0venv\Scripts\pythonw.exe' -ArgumentList '%~dp0main.py' -Verb RunAs -WorkingDirectory '%~dp0' -WindowStyle Hidden"
exit /b 0
