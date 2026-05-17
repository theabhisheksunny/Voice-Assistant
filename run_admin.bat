@echo off
powershell -Command "Start-Process '%~dp0venv\Scripts\pythonw.exe' -ArgumentList '%~dp0main.py' -Verb RunAs -WorkingDirectory '%~dp0'"
