@echo off
setlocal
cd /d "%~dp0"
python "scripts\phone.py"
if errorlevel 1 pause
