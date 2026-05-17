@echo off
title Voice Assistant - Setup
echo.
echo  ╔══════════════════════════════════════╗
echo  ║   Voice Assistant - One-Time Setup   ║
echo  ╚══════════════════════════════════════╝
echo.
python --version >nul 2>&1 || (echo [ERROR] Python not found. & pause & exit /b 1)
echo [1/4] Creating virtual environment...
python -m venv venv & call venv\Scripts\activate.bat
echo [2/4] Installing dependencies...
pip install -r requirements.txt
echo [3/4] Installing PyAudio...
pip install pyaudio 2>nul || (pip install pipwin & pipwin install pyaudio)
echo [4/4] Generating icon...
python src\assets\create_icon.py
echo.
echo  Setup complete! Run: run_admin.bat
pause
