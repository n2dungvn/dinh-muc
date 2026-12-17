@echo off
cd /d "%~dp0"
python scripts\phone_mobile.py
if errorlevel 1 pause
