@echo off
title Voice Assistant
call venv\Scripts\activate.bat
set BABY_DEBUG=1
python main.py
pause
